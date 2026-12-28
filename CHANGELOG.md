# Changelog

**English** | [Українська](CHANGELOG.uk.md) | [Русский](CHANGELOG.ru.md)

What changed in this repository, newest first. The history of the research itself is the [timeline](docs/technical-notes.md#timeline)
in the technical notes. Open questions are in [TODO.md](TODO.md).

## 0.5.0 (December 2026)

One command now checks a new player without writing to it. The boot code of the dumps was run in an emulator, which shows what checks the ADFU key.
The dash, the ellipsis and `№` are narrow too.

### Not checked on a real player

- `check_player.sh` and the new version of `spiwrite.c` ran only on the simulator **(unverified on hardware)**.
- What a damaged flash does at the start was seen only in the emulator **(unverified)**.
- Nobody has seen the 10 px dash, ellipsis and `№` on a screen **(unverified)**.

### Added

- `check_player.sh`: USB id, chip id, boot ROM, SPI NOR, status registers, two full reads and the scrambler fingerprint. It ends with
  suitable, not suitable or not determined, and writes a report. The steps are in `docs/reproduce.md`, experiment 1.
- The simulated player has a normal USB mode, a chip id, a mode without SPI NOR and planned USB faults.
- `docs/charts`: scripts and data files that draw every chart of the technical notes.
- Technical notes: where the ADFU key is checked, what starts with a damaged flash, what the font header means.
- Two shop listings that may be the same player as player 1, not tested, in `docs/where-to-get.md`. They come from #9.
- A picture of player 1 in the README: switched off, before the fix, with narrow Russian letters, with Ukrainian letters.

### Changed

- `fnt_patch.py` draws the dash, the ellipsis and `№` again, 10 px wide in place of 14. Cropping was planned, but their pictures fill the
  whole cell. The changed sectors are the same as before.
- `spiwrite.c` clears WEL (`0x04`) before the volatile unprotect. If WEL stays set, it changes nothing and returns error 7.
- The charts are SVG pictures. The colors can be told apart with color blindness.

### Fixed

- The RAM map showed the second boot record too small. It takes 28 KiB from `0x10E900`.
- After an erase or a write that takes too long, `spiwrite.c` stops at once and waits for the flash before it restores the protection. A
  busy flash ignored that command before. If the protection stays off, the scripts say so.

## 0.4.0 (December 2026)

All experiments are now described on one page, and reading, writing and rollback can be rehearsed on a simulated player first. The flash
scrambler has an offline model that reproduces all three dumps of player 1. The scripts that write to the flash were checked, corrected and rewritten.

### Not checked on a real player

- The rewritten host scripts, including the write and the rollback, ran only on the simulator **(unverified on hardware)**. The new font was
  written to player 1 in October with the older versions.
- Rollback has **never been run on the real sectors** of a player, with the old scripts or the new ones.
- Nobody has tried the files of the video converter or the font built from Unifont on a player **(unverified)**.

### Added

- `docs/reproduce.md`: every experiment with commands, expected result, risk and proof.
- A simulated player (`payload/sim/`). It runs the real compiled payloads against a model of the SPI controller and the flash, so
  the write and the rollback can be rehearsed without hardware. CI runs it too.
- `tools/spi_scrambler.py` (command `atj2157-spi-scrambler`): the offline scrambler model (#5).
- The second player, a RUIZU X02 with NAND: chip, ROM and boot records. It was only read.
- A timeline, this changelog and the to-do list, in three languages.
- Tests for the font and firmware tools, the payloads, the host scripts and the scrambler constants.

### Fixed

- `test_free_sector.sh` used sector `0x3DD000` by default. It is write protected, so the test could never prove anything. Now it uses
  `0x3E3000`, and an erase that did not happen is a failure.
- `apply_font_fix.sh` printed a rollback command for 2 sectors even after 4 were written. Now it prints all of them. A rollback with a
  mismatch now ends with an error.
- After a failed USB command, the host scripts could compare a file left over from an earlier run and report success. Now they delete the
  old file first and check every exit code.
- `dump_spi.sh` failed with the documented command and read 16 MiB instead of 4 by default. The scripts were not executable.
- `spiwrite.c`: the comments said that a protected sector gives error 3 or 4. In fact the chip ignores the write and the error code is 0. They
  also named the wrong scrambler bit. The whitelist comment was corrected earlier in #4. The program itself did not change: the compiled
  bytes are the same.
- `make_player_avi.py` crashed inside ffmpeg on an odd frame size. Now it explains the problem.
- Technical notes: the claim that no linear model fits the scrambler was wrong (#5).

### Changed

- Repeated instructions are merged. Steps are only in `reproduce.md`, sources only in `where-to-get.md`, facts only in the technical notes.
- The font and checksum code that existed in several tools now exists once.
- The host scripts were rewritten around a shared `lib.sh`. Replace the scripts from 0.3.0 and earlier: they have the errors listed above.
- `payload/README.md`, `CONTRIBUTING.md` and `SECURITY.md` are now in three languages.
- The documentation is worded more plainly, and the compatibility table has words in place of symbols.

## 0.3.0 (8 October 2026)

- The tools install as `atj2157-*` commands with `pipx`. Every tool answers `--help`.
- Text files have LF line endings. With CRLF several scripts did not start on Linux.
- Social preview image.

## 0.2.0 (8 October 2026)

- `make_donor_from_unifont.py` builds a free donor font from GNU Unifont.
- `docs/where-to-get.md` in three languages, technical notes in Ukrainian, compatibility table, quick-start diagrams.
- Prebuilt read-only payloads with `SHA256SUMS` in every release.

## 0.1.0 (8 October 2026)

First release (7 October in UTC): technical notes in English and Russian, tools for the firmware image, the font and video, chip payloads with a
guarded write, safety guide, CI.
