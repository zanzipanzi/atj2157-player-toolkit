# ATJ2157 player toolkit

[![tests](https://github.com/zanzipanzi/atj2157-player-toolkit/actions/workflows/tests.yml/badge.svg)](https://github.com/zanzipanzi/atj2157-player-toolkit/actions/workflows/tests.yml)

Reverse-engineering notes and tools for cheap Actions ATJ2157 "iPod-nano clone" MP3/MP4 players (ARM Cortex-M4F,
firmware on SPI NOR or NAND, microSD media). It started with a player that could not show Russian text properly
(letters were drawn in a CJK-width cell) and had no Ukrainian letters. Later someone with the same player asked why
no video would open.

**English** | [Українська](README.uk.md) | [Русский](README.ru.md)

![Four photos of the same player: switched off, Russian text before the fix, Russian text after the fix, Ukrainian text](docs/img/player-four-states.jpg)

Player 1 on 7 October 2026, from left to right: the player itself; a book before the fix, 9 characters per line; a test text after the
Russian letters were narrowed, up to 19 characters per line; a test text after `Є І Ї Ґ` were added.

## Where to read what

| Question | Page |
|---|---|
| What was done, when, and what is known? | [Technical notes](docs/technical-notes.md), they start with a [timeline](docs/technical-notes.md#timeline) |
| How do I repeat it? | [Step-by-step experiments](docs/reproduce.md), including a rehearsal without a player |
| Where do I get the tools and fonts? | [Where to get everything](docs/where-to-get.md) |
| Can I break my player? | [Safety](SAFETY.md) |
| Which players were tested? | [Compatibility](docs/compatibility.md) |
| What changed, what is still open? | [Changelog](CHANGELOG.md), [to-do list](TODO.md) |

## Quick start: what do you want to do?

```mermaid
flowchart TD
  A{"What do you want?"}
  A -->|"Fix Cyrillic letters or add Є І Ї Ґ"| F1["1. Dump your flash, read-only"]
  F1 --> F2["2. Build a free donor font from Unifont"]
  F2 --> F3["3. Patch NEW_M.FNT with fnt_patch and fnt_add_ukr"]
  F3 --> F4["4. Write the changed sectors with the guarded script"]
  A -->|"Make video play"| V1["1. Install ffmpeg"]
  V1 --> V2["2. make_player_avi.py movie.mp4 out.avi"]
  V2 --> V3["3. Copy it to the player and report the result"]
  A -->|"Understand the flash and firmware"| U1["1. Read the technical notes"]
  U1 --> U2["2. Rehearse on the simulated player"]
  U2 --> U3["3. Repeat the experiments on your own dump"]
```

- Fonts: read [SAFETY.md](SAFETY.md), then do [experiments 0 to 5](docs/reproduce.md).
- Video: [short answer below](#why-the-video-does-not-open-short-answer), details in [technical notes, section 9](docs/technical-notes.md).

## What is in here

| Part | What it gives you |
|---|---|
| [`docs/technical-notes.md`](docs/technical-notes.md) | ADFU service-mode protocol, memory map, boot ROM, SPI controller, the flash scrambler, write protection, LFI firmware format, `NEW_M.FNT` font format, video requirements, the second player |
| [`docs/reproduce.md`](docs/reproduce.md) | every experiment with its commands, expected result and risk |
| [`docs/where-to-get.md`](docs/where-to-get.md) | links to every tool and file you need (this repository ships none of them) |
| [`docs/compatibility.md`](docs/compatibility.md) | which players were tested and what worked |
| [`payload/`](payload) | C payloads that run on the chip (read / status / guarded write), the shell drivers around them, and a simulated player to rehearse on |
| [`tools/lfi_tool.py`](tools/lfi_tool.py), [`lfi_replace.py`](tools/lfi_replace.py) | validate / unpack the firmware directory; replace a same-size file and fix the checksums |
| [`tools/fnt_patch.py`](tools/fnt_patch.py), [`fnt_add_ukr.py`](tools/fnt_add_ukr.py) | narrow Cyrillic glyphs + Ukrainian `Є І Ї Ґ` in `NEW_M.FNT` without changing the file size |
| [`tools/spi_scrambler.py`](tools/spi_scrambler.py) | scramble or descramble a flash image offline, or compare the model with your own dumps |
| [`tools/font_transplant.py`](tools/font_transplant.py) | the same Cyrillic fix for players that use the plain `UNICODE.FON` format |
| [`tools/make_donor_from_unifont.py`](tools/make_donor_from_unifont.py) | builds the donor font for the two tools above from free GNU Unifont, so no vendor font is needed |
| [`tools/make_player_avi.py`](tools/make_player_avi.py) | convert any video into the exact AVI (or AMV) layout the player's video module accepts |
| [`tools/mmm_vp_walker_emu.py`](tools/mmm_vp_walker_emu.py) | run the player's AVI/AMV header parser under the Unicorn CPU emulator on your file |

Each release also carries prebuilt read-only payloads (`spiid`, `spistat`, `spiread`) with a `SHA256SUMS` file, built by CI
from this source, so you can dump your flash without installing a compiler. The writing payload (`spiwrite`) is published only
as source code. Read what it does before you build it.

## Why the video does not open (short answer)

The player decodes only MJPEG, in AVI or AMV. For AVI the firmware also requires that bytes 342..345 of the file
are `AVI1`, i.e. the first JPEG frame starts at byte 336 and carries an `AVI1` marker. ffmpeg's normal AVI does not
(frame at byte ~10 000, `JFIF` marker), and the player then silently refuses the file. `tools/make_player_avi.py`
re-muxes the streams into the right layout:

```
pip install -r requirements.txt            # optional: only for the emulator check and tests
python tools/make_player_avi.py movie.mp4 for_player.avi --size 160x128 --fps 15
python tools/make_player_avi.py movie.mp4 for_player.amv --format amv --size 160x112
```

Status: this is verified against the firmware's own header parser (emulated) and decodes in ffmpeg, but it has
**not been tried on a real player yet**. If you have one, please open an issue with the result.

## What is not in this repository

- No firmware, ROM dumps, flash images or unpacked firmware files: they are the vendor's copyrighted code and carry
  identifiers of one device. Dump your own player ([where to get everything](docs/where-to-get.md)).
- No donor font. Build a free one from GNU Unifont, or see the other options in [where to get everything](docs/where-to-get.md).
- No media files. The picture at the top of this page is the only photo of a device.

## Install as commands (optional)

You can run everything straight from a clone (`python tools/<name>.py`). To get short commands instead:

```
pipx install "git+https://github.com/zanzipanzi/atj2157-player-toolkit.git"
# or, to also get the firmware-parser check for the video converter (needs the Unicorn package):
pipx install "atj2157-player-toolkit[emulator] @ git+https://github.com/zanzipanzi/atj2157-player-toolkit.git"
```

(Inside a virtual environment plain `pip install` works the same way.) Each command is the script of the same name:

| Command | Script |
|---|---|
| `atj2157-lfi` | `tools/lfi_tool.py` |
| `atj2157-lfi-replace` | `tools/lfi_replace.py` |
| `atj2157-fnt-patch` | `tools/fnt_patch.py` |
| `atj2157-fnt-add-ukr` | `tools/fnt_add_ukr.py` |
| `atj2157-font-transplant` | `tools/font_transplant.py` |
| `atj2157-donor-from-unifont` | `tools/make_donor_from_unifont.py` |
| `atj2157-make-avi` | `tools/make_player_avi.py` |
| `atj2157-vp-check` | `tools/mmm_vp_walker_emu.py` |
| `atj2157-spi-scrambler` | `tools/spi_scrambler.py` |

The package is not published on PyPI. The chip programs in `payload/` are not part of it (they need a C cross-compiler): use the prebuilt read-only ones attached to each release.

## Requirements

Python 3.10+; for the chip-side parts a Linux host with `arm-none-eabi-gcc` and the
[actions_flash](https://github.com/ilyakurdyukov/actions_flash) `actions_dump` tool; `ffmpeg` for the video tool.

## Tested on, and limits

Two players with the ATJ2157, see [compatibility](docs/compatibility.md):

1. A generic player with GD25Q32 SPI NOR, firmware `1.101.56`, 1.8"-class screen. Everything here was developed on it.
2. A RUIZU X02 with NAND. It was only read. The write tools do not fit it, and **writing to it is not safe**: no hardware key for
   service mode was found.

The scripts that write to the flash and roll it back were rewritten for 0.4.0 and changed again in 0.5.0. They ran only on the simulated player
**(unverified on hardware)**. The same is true for `check_player.sh`, the read-only check of a new player.

Everything marked **(unverified)** was not confirmed on hardware. Other units with the same chip may differ.

## Reports from real players are welcome

Most of this was verified on one unit. If you have an ATJ2157 (or similar) player, please [send a hardware test report](https://github.com/zanzipanzi/atj2157-player-toolkit/issues/new?template=hardware-report.yml): failures are as useful as successes. See
[CONTRIBUTING.md](CONTRIBUTING.md) (never attach firmware or dumps).

## License

Code: MIT ([LICENSE](LICENSE)). Documentation and charts: CC BY 4.0. Credits: see the end of the technical notes.
