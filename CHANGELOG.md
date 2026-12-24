# Changelog

**English** | [Українська](CHANGELOG.uk.md) | [Русский](CHANGELOG.ru.md)

What changed in this repository, newest first. The history of the research itself is the [timeline](docs/technical-notes.md#timeline)
in the technical notes. Open questions are in [TODO.md](TODO.md).

## Unreleased (since 24 December 2026)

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
- The host scripts were rewritten around a shared `lib.sh`. The new versions ran only on the simulator **(unverified on hardware)**.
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
