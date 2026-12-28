# Technical notes: Actions ATJ2157 "nano clone" players

Measured on two players with the same chip, Actions ATJ2157 (ARM Cortex-M4F). Sections 1 to 9 describe player 1: a
generic MP3/MP4 player with a GD25Q32 4 MiB SPI NOR for the firmware, microSD for media, firmware version string `1.101.56`.
Section 10 describes player 2, a RUIZU X02 with NAND. Other units with the same chip are probably similar, but nothing below
is guaranteed for them. **(unverified)** marks what comes from reading code or documentation and was not confirmed on hardware.

To repeat the measurements, follow [reproduce.md](reproduce.md). Other languages: [Українська](technical-notes.uk.md),
[Русский](technical-notes.ru.md). The charts contain only numbers and addresses, their legends are given as text under each
picture. A script draws them: [docs/charts](charts/make_charts.py). Links to every tool and file: [where-to-get.md](where-to-get.md).

## Timeline

Kyiv time. The section with the details is in the last column.

| When | Player | What was done | Result | Section |
|---|---|---|---|---|
| 7 Oct 2026, 14:49 | 1 | asked the chip in ADFU mode | ATJ2157, not the chip that the label suggested | 1 |
| 15:39 | 1 | boot ROM and RAM read | 64 KiB of ROM disassembled, flash routines found | 2, 3 |
| 16:06 to 16:32 | 1 | flash read raw, then with controller bit `0x1000` | raw data is scrambled; the controller descrambles it | 4 |
| from 16:58 | 1 | write tests | the first one passed by mistake (protected sector); on a free sector the 512-byte trick gave 0 differences | 4, 5 |
| before 17:50 | 1 | search for the hardware ADFU key | centre button + USB. Found before the first firmware write, but after the free-sector tests | 1 |
| 17:50 | 1 | narrow Russian letters, 2 sectors | the player shows normal Russian text | 7 |
| 18:17 | 1 | Ukrainian letters, 4 sectors | full read-back: 0 differences below `0x3E0000` | 7 |
| evening | 1 | video module disassembled and emulated | why ordinary AVI files are refused; converter written | 9 |
| 8 Oct, 00:11 | - | release v0.1.0 published on GitHub. v0.2.0 and v0.3.0 the same day | | [changelog](../CHANGELOG.md) |
| 24 Dec, 04:59 | 2 | RUIZU X02: chip and ROM read | same chip, byte-identical ROM, NAND instead of SPI NOR | 10 |
| 05:04 to 05:30 | 2 | search for the hardware ADFU key | not found, so **no writes to this player** | 10 |
| 05:51 to 06:18 | 1 | scrambler recovered offline from the October dumps | exact model of 32 state bits | 4 |
| 06:00 to 06:02 | 2 | boot records read from NAND | they are not scrambled | 10 |
| 24 Dec, day | - | documentation and code checked against the records | scripts fixed, simulator added | [changelog](../CHANGELOG.md) |
| 24 to 25 Dec | 1, 2 | boot code and font driver from the dumps run in an emulator | the second boot record checks the ADFU key; the font header is understood | 3, 7 |

## 1. Identify the device

| Mode | USB id | What you see |
|---|---|---|
| normal | `10d6:1101` | mass storage, `ACTIONS USB DISK FOB 2.0`; `lsusb` may call it "D-Wave 2GB MP4 Player / AK1025" (an old database entry with the same id, not a chip identification) |
| ADFU service mode | `10d6:10d6` | Actions firmware-upgrade protocol, no filesystem |

The only reliable chip identification is the ADFU `adfu_info` answer: bytes `00 'CADFUD' 30 51`, where
`0x3051` means ATJ2157 (a similar chip, ATJ2127, answers differently). A web search by label predicted the
wrong chip for this unit, so check before you load any code.

To enter ADFU on the tested unit: slider OFF, hold the centre button, plug in USB. Software
`adfu_reboot` (vendor CDB `0xCC`, then `0xCB 0x21`) works from normal mode too. Leaving ADFU: unplug, slider
OFF/ON, hold centre+MENU if needed; a software `reset` from ADFU returned to ADFU. A program that hangs in
service mode can leave the player dead until the battery runs flat, so find the hardware entry key before
you run anything that writes. The key was only tried with working firmware. What checks it and what a damaged flash does:
[section 3](#where-the-adfu-key-is-checked).

## 2. ADFU protocol and memory map

USB Mass Storage bulk-only transport with vendor commands. CDB `0xCD` carries a subcommand:

| Subcommand | Meaning |
|---|---|
| `0x13` WRITERAM | write bytes to chip RAM |
| `0x93` READRAM | read RAM |
| `0x20` SWITCH | start the downloaded server stub (`adfus`) at an address |
| `0x21` EXEC | run code at an address (the entry is called as Thumb: address with bit 0 set) |
| `0x22` RETSIZE / `0x23` READRET | size / bytes of the result block the program returned |
| `0x10`, `0x60` | flash access through the vendor flash driver |

The host tool is [`actions_dump`](https://github.com/ilyakurdyukov/actions_flash) from the actions_flash
project; this repository only contains the payload code that runs on the chip.

Addresses used by the payloads in [`payload/`](../payload):

| Region | Address | Use |
|---|---|---|
| adfus (server stub) | `0x118000` | loaded with SWITCH; do not SWITCH a running adfus again |
| payload code | `0x11E000` | entry returns a pointer to `{address, size}` of the result |
| ARGS | `0x120000` | input words for the payload, up to 7. RESULT overlaps words 4 and 5, so write all of ARGS before every run |
| RESULT | `0x120010` | `{pointer, size}` |
| DATA | `0x120100` .. `0x124100` | output buffer (16 KiB) |
| SRC | `0x121000` | data to be written (overlaps DATA; the write payload only uses the first 56 bytes of DATA) |

`read_mem2` copies through a helper that lands on `0x11E000`, so a payload must be reloaded before every
`read_mem2`. A stale "unexpected status" answer after a failed command is cured by replugging.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/chart_sram.dark.svg">
  <img alt="RAM map of the chip" src="img/chart_sram.light.svg">
</picture><br>
<sub>Blue: the boot code of the player; orange: what this toolkit loads; gray: not used. Numbers: 1 ROM tables and config words; 2 MBREC, the live boot record; 3 BREC, second stage with the SPI driver; 4 <code>adfus.bin</code>, our agent in the chip (1012 bytes); 5 adfus NAND buffer (<code>0x11A000</code>), unused; 6 payload (<code>spiid</code>/<code>spiread</code>/<code>spistat</code>/<code>spiwrite</code>); 7 ARGS and RESULT; 8 DATA, a 16 KiB buffer; 9 SRC, data for <code>spiwrite</code>.</sub>
</p>

Build the payloads with `arm-none-eabi-gcc -march=armv7-m -mthumb` (without the flags the assembler fails with
`invalid constant ... after fixup`, because the default target is ARM, not Thumb-2).

## 3. Boot ROM

The 64 KiB mask ROM sits at address 0 and is not readable with plain `read_mem`; `read_mem2` through adfus
can read it. SRAM is `0x100000`..`0x137FFF` (224 KiB). The vector table starts with SP `0x00101B18` and reset
`0x189`. What the disassembly shows (function addresses are ROM addresses):

- `0x2488` main; `0x1B14` boot from SPI NOR; `0x1AB4` SPI init; `0x383C` pin mux; `0x31AC` read JEDEC id;
  `0x2224` read one 512-byte sector (command `0x0B` + DMA); `0x28D8` watchdog feed.
- Boot candidates: SPI offsets `0, 0x1000, 0x10000` (table at `0x5364`), card offsets `0, 0x80, 0x100, 0x200`
  (table at `0x5370`).
- The loader reads 1024 bytes at each candidate offset, first with the descrambler on
  (`ROM_CFG+0x68 = 1`), then off, and accepts a block whose byte 2 is `0xA5` (or `0x5A`) and whose checksum is right (MBREC).
  A live SRAM image at `0x101000` was byte-identical to the descrambled flash sector 0.
- **(unverified)** A word read from `0xC0020000` selects between NAND, SPI and card branches; the NAND branch
  was only skimmed. The ROM writes `0x004B4559` to `+0x0C` and reads the word back from `+0x18`; bits 2 to 4 seem to mean "USB
  fallback", "early USB" and "skip NAND". It looks like fuse data.
- The NAND id of player 1 reads as zeros, so it has no NAND. Player 2 has the same ROM, byte for byte, and starts from NAND.
- SHA-256 of the 64 KiB: `e0bbf3b2a7e8154430c594dc7440925ed82b2c1b93c08232a5675b8d29a52590`. The payloads call ROM functions at
  these addresses. Check the hash before you run them.

### Where the ADFU key is checked

The start has three steps. The ROM loads the first boot record (MBREC) from the start of the flash. MBREC loads the second one
(BREC, 56 sectors from flash offset `0x200`) to `0x10E900`. BREC starts the firmware.

The ROM does not look at the buttons. BREC does, in the function at `0x10F900` (flash `0x1200`), before it reads the firmware. If USB
gives 5 V (`0xC0010028`, bit 30), it reads bit 1 of `0xC001002C` five times. If the key is held, it prints `welcome adfu!` and jumps to
the USB server in the ROM at `0x114C`. The word `0xADF0ADF0` at RAM address `0x130000` leads to the same place.

To see what a damaged flash does, we ran the real ROM, MBREC and BREC of player 1 in an emulator. **(unverified)** Nothing in this table
was tried on a player. The peripherals are a model, and the comparison with the fuse values (`0x115006`) is assumed to pass, because
the fuses were not read.

| Flash of player 1 | Centre button with USB | What starts |
|---|---|---|
| intact | held | ADFU |
| intact | not held | firmware |
| first boot record erased or one bit changed | not needed | ADFU, started by the ROM |
| second boot record erased or one bit changed | not needed | ADFU, started by the first boot record |
| header of the firmware erased | not needed | ADFU |
| kernel erased | held | ADFU |
| kernel erased | not held | the damaged kernel |
| font sector `0xEE000` erased | held | ADFU |

So a bad font or firmware file should leave the way into ADFU open. A boot record with wrong code and a right checksum would close it.
The scripts of this repository never write boot records.

## 4. SPI flash and the scrambler

SPI controller at `0xC00A0000`: CTL `+0x00`, STAT `+0x04`, TXD `+0x08`, RXD `+0x0C`, LEN `+0x10`. Standard
GD25-family opcodes work: `0x9F` JEDEC id (`C8 40 16`), `0xAB` wake, `0x0B` fast read, `0x05/0x35/0x15` status
registers 1-3, `0x06` write enable, `0x20` 4 KiB erase, `0x02` page program (wraps at 256 bytes), `0x50` volatile
write-enable, `0x01` write status.

The flash content is scrambled by the controller. A raw dump has an entropy of ~7.91 bits per byte and no readable strings.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/chart_entropy.dark.svg">
  <img alt="Entropy of the flash" src="img/chart_entropy.light.svg">
</picture><br>
<sub>Entropy of the flash in 16 KiB blocks. 1 (orange): as stored on the flash, it looks like noise (about 8 bit/B); 2 (blue): after the controller's descrambler.</sub>
</p>

### The scrambler

It works on blocks of 512 bytes and restarts at every block. It does not depend on the address. One block is an affine map over
GF(2): `raw = M * plain + c`. An equivalent circuit, the sparsest one found, is a 32-bit Fibonacci shift register:

- start of every block: `state = 0x172EA07A`;
- for every byte: 8 key bits are parities of fixed register bits (42 taps in total), `raw = plain ^ key`;
- then the register shifts left, the new bit is `parity(state & 0x82608EDB)`, and one bit of data, the parity of plaintext bits
  2..5, is added into register bit 1.

The mask is the CRC-32 polynomial without its lowest bit: `0x82608EDB = 0x104C11DB7 >> 1`. The data enters the register, so one
changed plaintext byte can change every later raw byte of its block: a flip of one of bits 2..5 in the first byte changes 1996 raw
bits, a flip of bits 0, 1, 6 or 7 only itself. [`tools/spi_scrambler.py`](../tools/spi_scrambler.py) implements the model.
It is an equivalent form, not necessarily the physical wiring.

| Claim | Evidence |
|---|---|
| the model reproduces the flash of player 1 | recorded: 8192 of 8192 blocks in all three 4 MiB dumps, in both directions |
| it is linear and has no hidden dependence | recorded: 5505 distinct blocks, rank 4097 of 4097, 0 contradictions; the 19 blocks changed by the font fixes were predicted byte for byte; with shuffled data the fit fails in all 4096 bits |
| constants, tap count, effect of one bit, polynomial of each key bit | repeatable without dumps: `tools/tests/test_spi_scrambler.py` |
| other units use the same constants | **(unverified)**. A block of zeros must start with `91 42 17 dc 0c 9f 1c 09` |

In October we saw that all 1492 sectors of zeros have one and the same raw form, and that the first key word
of a block takes only 8 values. A linear fit with the previous 8 or 16 ciphertext words failed, and we wrongly concluded that
simple linear models do not work. In December the same dumps were fitted again without a window, and the fit was exact. The
window was the mistake: one byte influences the key to the end of its block. The chart shows the rejected October models.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/chart_models.dark.svg">
  <img alt="Scrambler models that did not fit" src="img/chart_models.light.svg">
</picture><br>
<sub>Models of the scrambler that did not fit the data. A bar is the share of conflicts: samples whose key byte differs from the first one seen in the same context. At the right: distinct contexts / samples. The bottom three rows (gray) look good only because with long contexts almost every sample is unique, so a conflict has nowhere to occur: they prove nothing. i = byte index, K = key stream, C = ciphertext.</sub>
</p>

### Reading and writing through the controller

The scripts use the hardware scrambler. It needs no model and no assumptions about other units.

- Read: set CTL bit `0x1000`. The ROM does this from the word `ROM_CFG+0x68` (CTL mask `0xF000`).
- Write: set CTL bit `0x2000`, only while the data bytes of the program command are sent. Bit `0x1000` does nothing on a write.
- The 512-byte trick. The scrambler restarts at every command and treats 512 bytes as one stream, but a program command writes
  at most 256 bytes. So page A (the first 256 bytes) is sent normally, and page B is sent as a 512-byte transfer to the address of
  page B: first the bytes of A, then the bytes of B. The page buffer of the flash wraps and keeps the last 256 bytes, which were
  scrambled in the right state.

Three experiments on free sector `0x3E3000` proved this (recorded):

| Write | Result |
|---|---|
| CTL `0x1000` | the flash got the plaintext: all 4096 raw bytes equal the input |
| CTL `0x2000`, two commands of 256 bytes | first half right, 254 to 256 of the 256 bytes of the second half wrong |
| CTL `0x2000`, second command of 512 bytes | 0 differences, the raw bytes equal the factory raw bytes |

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/chart_stream.dark.svg">
  <img alt="Why the second page is sent as 512 bytes" src="img/chart_stream.light.svg">
</picture><br>
<sub>I: the naive way, two commands of 256 bytes; the scrambler restarts in each, so the second half comes out wrong (254-256 of its 256 bytes differ). II: what we use, the second command sends all 512 bytes, the chip keeps the last 256 (the hatched part is lost) and the scrambler state is right. At the right: how many bytes differ in the second half.</sub>
</p>

## 5. Write protection

On the tested unit `SR1 = 0x08` (BP1) and `SR2 = 0x40` (CMP): everything except the top 128 KiB
(`0x3E0000`..`0x3FFFFF`) is write protected. The top area holds the settings the firmware writes by itself.
A write to a protected sector is silently ignored by the chip: our first test passed by mistake on sector `0x3DD000`,
because the sector was empty and nothing was written; the only sign was a status-poll counter of 0 for the erase.
Always use an independent success signal (read-back, poll counters).

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/chart_protection.dark.svg">
  <img alt="What the write protection covers" src="img/chart_protection.light.svg">
</picture><br>
<sub>Write protection (SR1 = 0x08, SR2 = 0x40). 1: protected, <code>0x000000</code>-<code>0x3DFFFF</code>; 2: free top 128 KiB (<code>0x3E0000</code>-<code>0x3FFFFF</code>), where the firmware keeps its settings.</sub>
</p>

Unprotect volatilely: `0x50` (volatile write enable) then `0x01 <SR1> <SR2>` without `0x06`, so the
non-volatile bits are untouched and a power cycle restores the protection. Verify the registers after the change and
restore them after the write (the payload does both and reports error codes, see `payload/spiwrite.c`).
After ADFU entry `SR1` may read `0x0A` instead of `0x08`: the ROM leaves WEL set. Whether `0x50` still selects the volatile copy of the
registers while WEL is set is not known. So since version 0.5.0 the payload sends `0x04` (write disable) first and reads `SR1` again. If
WEL is still set, it changes nothing and returns error 7. **(unverified)** This version ran only on the simulator. The October version
worked without `0x04`, and the recorded values after every write were the original ones.

A busy flash ignores every command except status reads. So after an erase or a write that takes too long, the payload stops, waits once
more and only then restores the protection. If that fails, bit 2 of the word `faults` is set and the scripts print a warning.

The boot code helps too: on every start BREC compares the registers with SR1 = `0x08` and SR2 = `0x40`. If the protection bits are missing, it writes
them back to the non-volatile copy (read from the code and seen in the emulator, **(unverified)** on a player).

## 6. The LFI firmware image

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/chart_flash_map.dark.svg">
  <img alt="Flash map" src="img/chart_flash_map.light.svg">
</picture><br>
<sub>Flash map, one square per 4 KiB sector. 1 boot records; 2 firmware files (LFI); 3 font file <code>NEW_M.FNT</code>; 4 empty; 5 settings (written by the player itself); 6 sectors written in stage 1 (Russian, 2 sectors); 7 sectors added in stage 2 (Ukrainian).</sub>
</p>

The firmware is a directory of files, called LFI here, starting at flash offset `0x11400` and ending at `0x3D8600`
(81 files, ~3.78 MiB).

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/chart_lfi_sizes.dark.svg">
  <img alt="Largest firmware files" src="img/chart_lfi_sizes.light.svg">
</picture><br>
<sub>The 16 largest of the 81 firmware files (KiB). The font file <code>NEW_M.FNT</code> is highlighted.</sub>
</p>

Format and checksums are documented in the docstring of [`tools/lfi_tool.py`](../tools/lfi_tool.py);
both checksums are plain 16/32-bit sums, so a same-size file can be replaced and the sums recomputed
([`tools/lfi_replace.py`](../tools/lfi_replace.py) prints the 4 KiB sectors that changed).

## 7. Font file NEW_M.FNT

`NEW_M.FNT` (267 776 bytes) has: a 16-byte header (`FNT`, version 5, cell 14x16, record size 33, data offset
`0x2810`, 1024 index entries); an index of 1024 entries of 10 bytes (one per 64 code points: `u16` count of glyphs before
the block, `u64` presence bitmap); 7791 glyph records of 33 bytes sorted by code point; 417 bytes of zeros.
Glyph number = `base + popcount(bitmap bits below the code)`. A record is 32 bytes of 16 rows (`ceil(width/8)` bytes per
row, MSB left) plus a width byte, which is the cursor advance, not the image width.

The meaning of the header comes from the driver of the player itself, `DRV_UI.DRV`. It reads byte 5 (16, width of the picture in bits),
byte 6 (16, height of the picture; a line of text takes height + height/4 = 20 pixels), the record size at `+0x0A` and the data offset at
`+0x0C`. The offset of the index, 16, is fixed in its code. It never reads bytes 7 to 9 (`00 01 01`), so their meaning stays unknown.
It does not read the zeros at the end either: they fill the file up to a multiple of 512 bytes, like all 81 files of the firmware. A
character that is not in the font is drawn as `?`. We ran this code in an emulator for all 7791 glyphs: every picture and every width
was the same as in the model of [`tools/fnt_add_ukr.py`](../tools/fnt_add_ukr.py).

On the tested unit all Cyrillic glyphs had width 14 (the width of a CJK character), which is why text looked spaced
out. The fix replaces the 66 records (U+0401, U+0410..U+044F, U+0451) in place with narrow glyphs from the
`UNICODE.FON` of the AGPTEK A02 (width 5-12, mean 14.00 -> 7.92) and crops four quote glyphs. Since 0.5.0 it also draws the dash, the ellipsis and `№` again, 10 px wide: their original
pictures fill the whole 14 px, so there is nothing to crop. Ukrainian letters (`Є І Ї Ґ є і ї ґ`) were missing: they are added by deleting eight Roman numerals `U+2172..U+2179` and rebuilding the sorted array and
index, so the file size does not change and the LFI does not move. Tools: [`tools/fnt_patch.py`](../tools/fnt_patch.py),
[`tools/fnt_add_ukr.py`](../tools/fnt_add_ukr.py). The donor font is not included (copyright); see [where-to-get.md](where-to-get.md) for where to find it or how to build a free one.

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/chart_glyph_widths.dark.svg">
  <img alt="Russian glyph widths before and after" src="img/chart_glyph_widths.light.svg">
</picture><br>
<sub>Advance width of the 66 Russian glyphs, one box per letter. 1 (gray): original font, all 14 px (the width of a CJK character); 2 (blue): after the fix, 5-12 px.</sub>
</p>

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/chart_width_hist.dark.svg">
  <img alt="Glyph width distribution" src="img/chart_width_hist.light.svg">
</picture><br>
<sub>Width distribution of those 66 glyphs. 1 (gray): before, all 66 are 14 px; 2 (blue): after, 5-12 px (mean 7.92).</sub>
</p>

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="img/chart_letters.dark.svg">
  <img alt="Letters per text line" src="img/chart_letters.light.svg">
</picture><br>
<sub>Russian letters that fit in one text line of the 128-pixel screen. 1 (gray): original font, 9; 2 (blue): after the fix, 19.</sub>
</p>

| Stage | Sectors | Bytes changed in the plaintext image |
|---|---|---|
| Russian letters | `0xEE000`, then `0x11000` (LFI head with the new checksums) | 1290: 1280 in the font, 10 in the checksums |
| Ukrainian letters | `0xEE000`, `0xE9000`, `0xEA000`, then `0x11000` | 2041: 2031 in the font, 10 in the checksums |

The table is about the October version, the one on player 1. Since 0.5.0 the font changes in three more glyphs, the sectors are the same.
The second row counts from the original firmware. The Ukrainian stage changes 118 index entries, because the letters shift the records
between the two groups of code points. After flashing, a full 4 MiB read-back (raw and descrambled) had 0 differences from the target below
`0x3E0000`. Above it the player had rewritten its own settings.

Seen on the screen on 7 October (photos in the [README](../README.md)): 9 characters per line before the fix and up to 19 after it, and the words
"їжак, ґанок, євген, іван, україна" drawn correctly. Only page 1 of 4 of the test text was checked.

Limits: the Ukrainian apostrophe `ʼ` (U+02BC) and the short dash (U+2013) are not in the font. Nobody has seen the 10 px dash, ellipsis and `№`
on a screen yet **(unverified)**. A font built from Unifont passes the same checks, but nobody has tried it on a player either
**(unverified)**.

## 8. How the guarded write works

The steps and commands are in [reproduce.md, experiments 4 and 5](reproduce.md#4-write-to-a-free-sector). The protection is built in
two layers.

- The script (`payload/host/apply_font_fix.sh`) requires the flash to equal your dumps, runs a dry run, asks for `yes` before every
  sector, writes the LFI head `0x11000` last, reads every sector back and stops at the first difference. An `erase_loops` of 0 counts as a failure.
- The payload (`payload/spiwrite.c`) refuses any address outside its list (`0x11000`, `0xE9000`, `0xEA000`, `0xEE000`) unless a magic argument
  is passed, writes exactly one aligned 4 KiB sector, bounds every wait loop and feeds the watchdog. The magic argument never lifts the
  write protection. Only `test_free_sector.sh` passes it, and only for addresses from `0x3E0000` up.
- Rollback writes the original raw bytes with the scrambler off. The raw write was proven on a free sector. Rollback was
  **never run on real sectors**.

## 9. Video

The video module is `MMM_VP.AL` inside the LFI (load address `0x120000`, code from file offset `0x1000`). From its
disassembly and from running its own header parser under emulation ([`tools/mmm_vp_walker_emu.py`](../tools/mmm_vp_walker_emu.py)):

- Only two RIFF form types are accepted: `AVI ` and `AMV `. Anything else logs `video format invalid!`.
- Exactly one video decoder (`mjpeg`), one demuxer (`avi`, which also reads AMV) and one audio plugin (`wave`) are
  registered. No H.264, XviD, DivX or MPEG-4, so changing the codec inside an AVI cannot help.
- For AVI there is a hard layout test: after reading the first 512 bytes, bytes 342..345 must be `AVI1`, otherwise
  the player gives up silently. They are the APP0 identifier of the first JPEG frame, which therefore must start at byte
  336 with an `AVI1` marker. A minimal AVI with a video stream (strf 40 bytes) and an IMA-ADPCM audio stream
  (strf 20 bytes) gives exactly 336: 12 + 12 + 64 + (12+64+48) + (12+64+28) + 12 + 8.
- In our test ffmpeg's default AVI has `JFIF` frames and starts the first frame at byte 9994 (4 KiB `JUNK` blocks, `vprp`,
  `LIST INFO`), so it is rejected. [`tools/make_player_avi.py`](../tools/make_player_avi.py) lets ffmpeg encode MJPEG +
  IMA ADPCM and re-muxes the streams into the exact layout (JFIF re-tagged to AVI1, `idx1` index).
- AMV: ffmpeg's native muxer (`-c:v amv -c:a adpcm_ima_amv -ac 1 -ar 22050 -block_size 1470`, frame height a multiple of
  16, block size = audio rate / fps) produces a header that the firmware parser accepts.
- The picture is scaled to fit the screen with the aspect ratio kept, upscaling capped at 1.7x (from the fit function at `0x1205FC`); the SDK documents a
  128x160 screen (**unverified** for this unit).

**Not verified on a real player:** the hardware JPEG decoder's limits, whether the audio plugin takes IMA-ADPCM as in
WAV or wants the AMV flavour, and how the player treats the zero RIFF/LIST sizes that ffmpeg writes into AMV. The
converter's result is only known to pass the firmware's own header parser (run under emulation) and to be a valid AVI
for ffmpeg. Reports from real players are welcome.

## 10. The second player: RUIZU X02 with NAND

Read on 24 December 2026, read only. Nothing was written to it.

| What | Result |
|---|---|
| Model | RUIZU X02, from the label on the back. Other units sold under this name may have another chip or flash **(unverified)** |
| Chip | `adfu_info`: `00 43 41 44 46 55 44 30 51 ...`, ATJ2157 |
| Boot ROM | byte-identical to player 1 (read twice, same SHA-256) |
| SPI NOR | none: `spiid` reports "absent" on all three pin banks |
| NAND | id `2C 68 04 4A A9`: Micron, 32 Gbit = 4 GiB, pages of 4096 bytes, 256 pages per block. The exact part is unknown |
| First boot record (MBREC) | 1024 bytes, byte 2 = `0x5A`, checksum correct, plaintext |
| Second boot record (BREC) | copies in blocks 3 and 4. The header has two sizes: `brec_sec` = 90 sectors (46080 bytes, checksum correct) and `brec2_sec` = 171 sectors (87552 bytes). Whether the second one is a separate part or the total is unknown **(unverified)**. Only the first 64 KiB were read: plaintext, 0 fingerprints of the scrambler |
| Firmware (LFI) | not read. BREC contains the strings `check lfi start`, `restore mir_lfi`, `decrypt fail!` |
| Hardware ADFU key | not found: 13 connections with different buttons, all ended in normal mode. ADFU was entered only by the software command. The part of BREC that was read has the same 5 V check and the software flag as player 1, but no code that reads a key **(unverified)** |

What follows from this:

- **Do not write to this player.** The software way into ADFU needs working firmware. After a bad write there may be no way back.
- The write tools of this repository do not apply to it anyway: they work only with SPI NOR.
- The SPI scrambler of section 4 is not used for its boot records. Whether the LFI in NAND is encrypted is unknown **(unverified)**.
- To leave ADFU: unplug the cable, move the slider, press the centre button.

## 11. Credits and references

- [actions_flash](https://github.com/ilyakurdyukov/actions_flash) by Ilya Kurdyukov: the `actions_dump` host tool, ADFU
  command set and `fwhelper` (LFI). This work depends on them.
- [Rockbox `atjboottool`](https://github.com/Rockbox/rockbox/tree/master/utils/atj2137/atjboottool) for the ATJ boot
  image conventions.
- [US212A_ATJ2127 SDK sources](https://github.com/malos17713/US212A_ATJ2127) for the `UNICODE.FON` layout (the font format
  of this unit's `NEW_M.FNT` is a sparse variant that we reverse engineered).
