# Where to get everything you need

This repository contains no firmware, no vendor code and no fonts. Everything below is either free software you
install yourself, or something you take from your own player. Other languages: [Українська](where-to-get.uk.md),
[Русский](where-to-get.ru.md). This page only lists the sources. The steps are in
[reproduce.md](reproduce.md).

| You need | For | Where it comes from |
|---|---|---|
| Python 3.10+ | all `tools/` | https://www.python.org/downloads/ |
| `ffmpeg` | video converter | https://ffmpeg.org/download.html (Windows: `winget install Gyan.FFmpeg`, Debian/Ubuntu: `apt install ffmpeg`) |
| `actions_dump` + `adfus.bin` | talking to the chip over USB | https://github.com/ilyakurdyukov/actions_flash (build it yourself, see below) |
| `arm-none-eabi-gcc` | building `payload/` | `apt install gcc-arm-none-eabi` or https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads |
| a Linux host with USB | everything that touches the chip | `actions_dump` is a Linux tool (libusb): https://libusb.info/ |
| your firmware dump | `lfi_tool.py`, font patches | you read it from your player: [reproduce.md, experiment 2](reproduce.md#2-read-the-whole-flash) |
| a donor font | Cyrillic / Ukrainian font patch | build a free one from GNU Unifont (recommended), or see the options below |
| `MMM_VP.AL` | only the optional emulator check | extracted from your firmware dump (below) |

## 1. `actions_dump` and `adfus.bin`

```
git clone https://github.com/ilyakurdyukov/actions_flash
cd actions_flash && make                  # builds actions_dump (needs the libusb-1.0 development package)
cd payload_arm && make NAME=adfus         # builds adfus.bin for the ATJ2157 (needs arm-none-eabi-gcc)
```

`adfus.bin` is built from open source, so there is nothing to download. For the ATJ2157 it must be loaded at
`0x118000` (see the project's README). Run `actions_dump` from this checkout; the shell drivers in
[`payload/host/`](../payload/host) expect it in the current directory.

For a player with NAND the version matters: a build from commit `0a7d9cf` ran `dump_nand` but never opened the output file. Commit
`aad4d7c` works.

## 2. A donor font

The patch tools copy Cyrillic glyphs from a donor font file (65536 records of 33 bytes, the Actions `UNICODE.FON`
layout). Three ways to get one, best first:

a) Build a free donor from GNU Unifont (recommended, no proprietary files needed).
Unifont is free software (SIL Open Font License 1.1 or GPL 2+ with the font embedding exception) and covers the whole
Cyrillic block including `Є І Ї Ґ`.

```
curl -LO https://ftp.gnu.org/gnu/unifont/unifont-18.0.01/unifont_all-18.0.01.hex.gz   # newer versions: https://ftp.gnu.org/gnu/unifont/
python tools/make_donor_from_unifont.py unifont_all-18.0.01.hex.gz donor.FON --preview preview.png
```

The letters are 8x16 and a bit wider and rounder than the original Actions font; the default makes them proportional (blank
columns trimmed). `--mono` keeps a fixed 8 px advance. The preview PNG only shows Cyrillic (spaces and punctuation come from
the player's own font, so words look glued in this preview).

b) The stock Actions SDK font. The `UNICODE.FON` of the Actions SDK is what the AGPTEK A02 firmware ships too; we checked
that both files are byte-identical (2 162 688 bytes, SHA-256
`4ebc2bed57ac29ab145c11455d4a5ae67a4bce7aae07cfd14676b4ffbadb1c85`). It is available in a public third-party repository
that contains Actions' SDK sources:
https://github.com/malos17713/US212A_ATJ2127/tree/master/case/fwpkg/font (raw file:
`https://raw.githubusercontent.com/malos17713/US212A_ATJ2127/master/case/fwpkg/font/UNICODE.FON`).
We do not host or endorse that repository; we cannot judge its legal status, so check what is allowed where you live,
or prefer option (a). Verify the download with `sha256sum UNICODE.FON`.

c) From another Actions player's firmware. Extract `UNICODE.FON` from that player's own firmware dump with
`python tools/lfi_tool.py extract dump_plain.bin out/`. The AGPTEK A02 (also an ATJ2157) is documented, with tooling that
downloads its official update and verifies it by hash, in https://github.com/TheWirelessPhoenix/a02-os (see its
`docs/FLASH-INSTALL.md`).

Then patch the font as in [reproduce.md, experiment 3](reproduce.md#3-check-the-scrambler-and-build-the-new-font). The font on the tested player
was made with donor (b). The Unifont donor passes every check of the tools, but nobody has tried it on a player yet **(unverified)**.

## 3. `MMM_VP.AL` (optional)

Only `tools/mmm_vp_walker_emu.py` (and the extra check inside `make_player_avi.py`) needs the player's video module. Take it from your
dump with `lfi_tool.py extract` and set `MMM_VP_AL` to its path, see
[reproduce.md, experiment 6](reproduce.md#6-convert-a-video). In Windows PowerShell: `$env:MMM_VP_AL = "fw\MMM_VP.AL"`. Without it
the converter still works and says that the firmware-parser check was skipped.

## 4. Related projects

- [actions_flash](https://github.com/ilyakurdyukov/actions_flash): `actions_dump`, the ADFU command set, `fwhelper` for LFI images.
- [a02-os](https://github.com/TheWirelessPhoenix/a02-os) (MIT): an open replacement OS for the AGPTEK A02 (ATJ2157) with documented flash
  procedures; useful if your player is an A02.
- [Rockbox `atjboottool`](https://github.com/Rockbox/rockbox/tree/master/utils/atj2137/atjboottool): decrypts `UPGRADE.HEX` /
  `.FWU` update files of ATJ213x/ATJ2127 players.

## 5. A player for the experiments

There is no confirmed shop link. The two listings below, seen on 24 December 2026, show a case that looks like player 1 (the
generic one with SPI NOR). **(unverified)**: no player from them has been tested here.

- [AliExpress 1005012350927884](https://www.aliexpress.com/item/1005012350927884.html), store NVPONE. Variants are named "no Card"
  and "32G Card", so the memory in the name is a card.
- [AliExpress 1005013109464931](https://www.aliexpress.com/item/1005013109464931.html), another seller, the same case in the photo.

The listings do not name the chip and do not say whether there is internal memory. The same case can hold another chip, so start
with [reproduce.md, experiment 1](reproduce.md#1-identify-the-chip): it writes nothing to flash. Before any write, go through
[SAFETY.md](../SAFETY.md). Players that were really tested are listed in [compatibility.md](compatibility.md).

Never upload firmware, dumps or fonts taken from a device to this repository or to an issue. Hashes, offsets and short hex
excerpts are enough to describe a finding.
