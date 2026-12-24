# To do

**English** | [Українська](TODO.uk.md) | [Русский](TODO.ru.md)

Open questions and work, most useful first. Each item says what would settle it. Results go into the
[technical notes](docs/technical-notes.md), and the item is removed from here.

## Needs a player with SPI NOR

- [ ] **Video on a real player.** Play the files from [experiment 6](docs/reproduce.md#6-convert-a-video). Find out which JPEG sizes the hardware
  decoder takes, whether it plays IMA ADPCM sound from an AVI, and whether it accepts the zero sizes that ffmpeg writes into AMV.
- [ ] **New host scripts on hardware.** They ran only on the simulator. Run experiments 1, 2 and 4, then the dry run of experiment 5.
- [ ] **Rollback on real sectors.** Never done. Needs a player that may be lost.
- [ ] **Scrambler of another unit.** Look for `91 42 17 dc 0c 9f 1c 09` in a raw dump. A hit means the same constants in every chip.
- [ ] **Font built from Unifont.** The tools accept it, nobody has looked at it on a screen.
- [ ] **Ukrainian text in full.** Capital and small `Є І Ї Ґ` were seen on the screen. Still to check: the rest of the test text (end of the
  alphabet, quotes), file names, and the apostrophe `ʼ` (U+02BC), which the font does not have.
- [ ] **Volatile unprotect while WEL is set.** After ADFU entry `SR1` is `0x0A`. Send `0x04` before `0x50`, or prove that it is not needed.
- [ ] **One flipped bit on the free sector.** Write two blocks that differ in one bit and compare the change with the model.

## Needs the RUIZU X02, read only

- [ ] **Hardware ADFU key.** Not tried yet: plug in the cable while the centre button is held after the slider is switched ON. Until a key is found,
  writing stays forbidden.
- [ ] **Firmware in NAND.** Read the LFI pages. Is it plaintext? What does `decrypt fail!` refer to?
- [ ] **Does the RUIZU X02 show Cyrillic correctly?** Which font format does it use?
- [ ] **Which NAND part it is.** The id gives only the maker and the size.

## Needs only the dumps or the disassembly

- [ ] **Where the ADFU key is checked**, in the ROM or in the boot record. This decides whether a damaged boot record can be repaired.
- [ ] **The word at `0xC0020000 + 0x18`.** Is it fuse data that selects the boot source?
- [ ] **Bytes 6 to 9 of the `NEW_M.FNT` header and its 417-byte trailer.** Their meaning is unknown, the tools keep them unchanged.
- [ ] **Dash, ellipsis and `№`** still take 14 px. Crop them like the quotes.

## Needs only this repository

- [ ] **Release** with the changes since 0.3.0.
- [ ] **Chart scripts.** The pictures in `docs/img` were made by scripts that are not in the repository, so they cannot be rebuilt.
