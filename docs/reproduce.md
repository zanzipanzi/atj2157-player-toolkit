# Repeat the experiments, step by step

**English** | [Українська](reproduce.uk.md) | [Русский](reproduce.ru.md)

This page is the lab protocol: what to run, in which order, and what you should see. The explanations are in the
[technical notes](technical-notes.md), the links to every tool are in [where-to-get.md](where-to-get.md).
Read [SAFETY.md](../SAFETY.md) before experiments 4 and 5: they write to the flash.

| # | Experiment | Needs a player | Writes to flash | Done on a real player | Anyone can repeat it without a player |
|---|---|---|---|---|---|
| 0 | [Rehearsal on a simulated player](#0-rehearsal-without-a-player) | no | no | not applicable | yes, runs in CI |
| 1 | [Identify the chip](#1-identify-the-chip) | yes | no | by hand yes, players 1 and 2. With the script **not yet** | on the simulator |
| 2 | [Read the whole flash](#2-read-the-whole-flash) | yes | no | yes, player 1 | on the simulator |
| 3 | [Check the scrambler and build the new font](#3-check-the-scrambler-and-build-the-new-font) | only its dumps | no | yes, on the dumps of player 1 | on synthetic data |
| 4 | [Write to a free sector](#4-write-to-a-free-sector) | yes | yes | yes, player 1 | on the simulator |
| 5 | [Write the new font](#5-write-the-new-font) | yes | yes | yes, player 1. Rollback: never | on the simulator |
| 6 | [Convert a video](#6-convert-a-video) | only to play it | no | **not yet** | yes |

Player 1 is the generic player with SPI NOR (October 2026), player 2 is the RUIZU X02 with NAND (December 2026). Experiments
2 to 5 are possible only on a player with SPI NOR. **Never write to a player without a hardware ADFU key that you
have tried yourself.** That rules out player 2.

The host scripts were rewritten in December 2026 after an audit. The October versions ran on the real player. The new
ones ran only on the simulator **(unverified on hardware)**. The read-only payloads are byte for byte the ones that ran
on the player.

## Preparation

Commands below use two folders. Set them once per terminal:

```
REPO=~/atj2157-player-toolkit        # this repository
WORK=~/actions_flash                 # your actions_flash checkout with actions_dump and adfus.bin, see where-to-get.md
make -C $REPO/payload                # or take the read-only payloads from a release
cp $REPO/payload/*.bin $REPO/payload/host/*.sh $WORK/
```

Run the experiments on Linux from inside `$WORK`. `actions_dump` usually needs `sudo` for USB. Files created that way
belong to root: `sudo chown "$USER" *.bin`.

## 0. Rehearsal without a player

Goal: see the whole path, including the write and the rollback, before you touch hardware. Risk: none.

```
pip install -r $REPO/requirements.txt
python3 $REPO/payload/sim/rehearse.py /tmp/rehearsal
cd /tmp/rehearsal
F68=0 OUT=dump_raw.bin   ./dump_spi.sh       # about half a minute each
F68=1 OUT=dump_plain.bin ./dump_spi.sh
```

To rehearse the check of a new player (experiment 1), start with a simulated player in the normal USB mode. The two full reads take
about a minute:

```
./actions_dump new factory_raw.bin normal
. ./sim.env
./check_player.sh
```

Now do experiments 3, 4 and 5 in this folder, without `sudo`. `donor.FON` is already there. `actions_dump` in this folder is
a simulated player: the real compiled payloads run in a CPU emulator against a model of the SPI controller and of the flash.
The flash image is synthetic and contains no vendor data. `sim_player/commands.log` lists every command that could change
the flash. The automatic version is `python3 -m pytest $REPO/tools/tests -q`.

What it proves: the code does what the notes describe. What it does not prove: that a real chip behaves like the model.

## 1. Identify the chip

Goal: make sure that this is an ATJ2157 with the same boot ROM and with SPI NOR. Risk: low, nothing is written to flash. But a program
that hangs in service mode can leave the player unresponsive until it is restarted or its battery runs out.

### With one command

`check_player.sh` does all the steps below, reads the whole flash twice and ends with a verdict. **(unverified)** The script ran only on
the simulator. The programs and commands that it uses ran on real players.

Connect the player in the normal mode, unmount its disks, connect no other player:

```
sudo ./check_player.sh
```

It asks for `yes` before it loads the first program. For a player like player 1 the report should have these lines, among others:

```
USB id:                   10d6:1101
chip id:                  30 51 (ATJ2157)
boot ROM SHA-256:         e0bbf3b2a7e8154430c594dc7440925ed82b2c1b93c08232a5675b8d29a52590
SPI NOR pin bank:         0
JEDEC id:                 c8 40 16
flash size:               4194304 bytes
zero block fingerprint:   found in 1617 blocks
VERDICT:                  suitable
```

| Verdict | Exit code | When |
|---|---|---|
| suitable | 0 | ATJ2157, the known boot ROM, SPI NOR and two equal reads |
| not suitable | 3 | another chip, another boot ROM or no SPI NOR, as in player 2. The script stops there and loads nothing more |
| not determined | 4 | a lost USB answer, two reads that differ, a flash that reads as one repeated byte, a disk that is mounted or not visible, more than one player or no `yes`. The report gives the reason |

- No fingerprint is a finding, not a fault: this unit has other scrambler constants, or no blocks of zeros. Read the flash with `F68=1` too
  (experiment 2) and compare it with the model (experiment 3).
- The folder `check_DATE_TIME` has `report.txt`, which you can attach to a hardware report, and the images of the ROM and the flash.
  The images are your first backup. **Never publish them.**
- The script does not check the hardware ADFU key. Try it yourself: slider OFF, hold the centre button, plug in USB, `lsusb` must show
  `10d6:10d6`. Until a key works, write nothing to this player.
- To leave ADFU: unplug the cable, move the slider, press the centre button.

### By hand

1. Enter ADFU: slider OFF, hold the centre button, plug in USB. `lsusb` must show `10d6:10d6`.
2. Ask the chip and start the agent:

   ```
   sudo ./actions_dump adfu_info
   sudo ./actions_dump chip 2157 simple_switch 0x118000 adfus.bin
   ```
   Expected: `adfu_info` answers `00 43 41 44 46 55 44 30 51 ...`, that is `CADFUD` and `0x3051`. Run `simple_switch` only
   once per connection.
3. Read the boot ROM and check it. The payloads call ROM functions at fixed addresses, so with another ROM they must not run:

   ```
   sudo ./actions_dump chip 2157 read_mem2 0 0x10000 rom.bin
   sha256sum rom.bin
   # e0bbf3b2a7e8154430c594dc7440925ed82b2c1b93c08232a5675b8d29a52590
   ```
4. Find the flash:

   ```
   sudo ./actions_dump chip 2157 simple_exec 0x11e000 spiid.bin -1
   ```

Recorded result: both players have this ROM. Player 1 answers `C8 40 16` (GD25Q32) on pin bank 0. Player 2 answers `FF` on
all three banks: it has no SPI NOR, and its NAND id is `2C 68 04 4A A9`. If you see the second picture, stop here.

## 2. Read the whole flash

Goal: a backup, and the data for the next steps. Risk: low, read only.

```
sudo F68=0 OUT=dump_raw.bin   ./dump_spi.sh      # bytes as stored on the flash
sudo F68=1 OUT=dump_plain.bin ./dump_spi.sh      # descrambled by the SPI controller
python3 $REPO/tools/lfi_tool.py validate dump_plain.bin
```

Expected: two files of 4194304 bytes. The last command ends with `every checksum OK` (81 files on player 1). Read each
image twice and compare the hashes. Keep the copies in a safe place and **never publish them**.

## 3. Check the scrambler and build the new font

Goal: an offline proof that the scrambler model fits your unit, then a flash image with the new font. Risk: none.

```
python3 $REPO/tools/spi_scrambler.py check dump_raw.bin dump_plain.bin
```

Expected: `match: 4194304 bytes ...`. It was so for all three dumps of player 1. If you have only a raw dump of another
unit, look for the fingerprint of a block of zeros. Any hit means the same scrambler with the same constants:

```
LC_ALL=C grep -obUaP '\x91\x42\x17\xdc\x0c\x9f\x1c\x09' dump_raw.bin | head
```

Build the font ([where to get a donor](where-to-get.md#2-a-donor-font)):

```
python3 $REPO/tools/lfi_tool.py extract dump_plain.bin fw/
python3 $REPO/tools/fnt_patch.py   fw/NEW_M.FNT donor.FON ru.FNT       # narrow Russian letters
python3 $REPO/tools/fnt_add_ukr.py ru.FNT       donor.FON uk.FNT       # and Є І Ї Ґ є і ї ґ
python3 $REPO/tools/lfi_replace.py dump_plain.bin 0x11400 NEW_M.FNT uk.FNT target_plain.bin
```

Expected: `all checksums OK`, and the list of sectors for experiment 5. On player 1 that is `0xE9000 0xEA000 0xEE000 0x11000`.
With `ru.FNT` alone it is `0xEE000 0x11000`. If you get other sectors, your firmware is different: the whitelist in
`spiwrite.c` does not fit it, stop here.

## 4. Write to a free sector

Goal: prove on your unit that the erase, the write and the scrambler work, before real data is at stake.
Risk: medium. It writes to one erased 4 KiB sector and erases it again.

```
sudo ./test_free_sector.sh
```

The default sector is `0x3E3000`. It lies in the top 128 KiB, the only area without write protection on player 1. The
firmware keeps its settings in the same area, so the script stops if the sector is not completely erased.

Expected: four `PASS` lines and `ALL PASS`. `erase_loops` must be greater than 0. The value 0 means that the chip ignored
the command, although no error is reported. Recorded on player 1: 3958 polls for the erase, 546 for programming.

## 5. Write the new font

Goal: the new font in the player. Risk: high. The hardware ADFU key, the backup and experiment 4 are required.

```
export SECTORS="0xE9000 0xEA000 0xEE000 0x11000"           # the list from experiment 3
sudo SECTORS="$SECTORS" DRY=1 ./apply_font_fix.sh          # every check, no write command
sudo SECTORS="$SECTORS" ./apply_font_fix.sh                # asks for "yes" before each sector
```

Expected: `verified: descrambled read-back == target` for every sector. Then, still in ADFU, compare the whole flash:

```
sudo F68=1 OUT=after_plain.bin ./dump_spi.sh
cmp -n $((0x3E0000)) after_plain.bin target_plain.bin && echo SAME
```

Unplug the cable, move the slider OFF and ON. Recorded on player 1: 2 sectors for the Russian letters, then 4 for the
Ukrainian ones, 0 differences below `0x3E0000`, the player starts and shows both alphabets.

If the script stops after the first real write, do not switch the player off. The script prints the rollback command:

```
sudo SECTORS="$SECTORS" ORIG_RAW=dump_raw.bin ROLLBACK=1 ./apply_font_fix.sh
```

Rollback writes the original raw bytes back. It passes on the simulator and the raw write was proven on a free sector, but it
has **never been run on the real sectors**.

## 6. Convert a video

Goal: a file that the player's video module accepts. Risk: none.

```
python3 $REPO/tools/make_player_avi.py movie.mp4 for_player.avi --size 160x128 --fps 15
python3 $REPO/tools/make_player_avi.py movie.mp4 for_player.amv --format amv --size 160x112
```

Expected: `passes the layout checks`. For AVI, bytes 342..345 are `AVI1`. To run the header parser from your own firmware too:

```
export MMM_VP_AL=fw/MMM_VP.AL                               # extracted in experiment 3
python3 $REPO/tools/mmm_vp_walker_emu.py for_player.avi
```

Status: the files pass the parser of the real firmware in the emulator (recorded in October) and play in ffmpeg. Nobody has tried
them on a real player yet. Please [report the result](https://github.com/zanzipanzi/atj2157-player-toolkit/issues/new?template=hardware-report.yml).

## When something goes wrong

| You see | Meaning | Do |
|---|---|---|
| `not determined` | the check of a new player stopped before a result | read `reason` in `report.txt` and `host.log` in the same folder, then run it again |
| `err=0x7` | the flash kept WEL set or was still busy, the program changed nothing | unplug, enter ADFU again, repeat |
| `err=0x3` or `err=0x4` | the flash did not finish an erase or a write in time, the sector is damaged | do not power off, run the rollback |
| `the write protection is still off` | the write ended, but the protection did not come back | finish the write or the rollback first, then restart the player |
| `unexpected status` | an earlier command failed and its answer is still queued | unplug, enter ADFU again, start from `simple_switch` |
| `ABORT: ... see host.log` | a USB command failed, the script stopped at once | read `host.log`; before the first `REAL WRITE` nothing was written |
| `erase_loops=0` with `err=0` | the sector is write protected, nothing was written | check the address and the status registers |
| `differs from dump_raw.bin` | the dump is not from this player or is out of date | make new dumps (experiment 2) |
| the player hangs in ADFU | the payload did not return | unplug; it can take until the battery is empty |
