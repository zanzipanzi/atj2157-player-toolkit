# Payloads that run on the chip

[English](#english) | [Українська](#українська) | [Русский](#русский)

| File | Writes to flash? | Size, SHA-256 of the build with gcc 13.2.1 |
|---|---|---|
| `spiid.c` | no | 376 bytes, `de27552e1e139136aee138269b85321e7ab8abbd2459f7efeb72c7f3623f99b0` |
| `spistat.c` | no | 356 bytes, `c6e983ce6cd11296adc64c056072f6d09c0c40714c82c900a3219fd138ab9f1b` |
| `spiread.c` | no | 220 bytes, `950b4e7015bd29326f41a665bba70ad3a172a075572df2492d5d3df779f0f75b` |
| `spiwrite.c` | yes | 1120 bytes, not published |

## English

Small freestanding Thumb-2 programs. The host loads them into chip RAM over ADFU. They need an ATJ2157 with the same boot ROM and
with SPI NOR. How they work: [technical notes](../docs/technical-notes.md), sections 2, 4, 5 and 8. How to run them:
[reproduce.md](../docs/reproduce.md).

- `spiid.c` finds the SPI flash (JEDEC id) on three pin banks.
- `spistat.c` reads the JEDEC id and status registers 1 to 3.
- `spiread.c` reads the flash through the ROM routine, with or without the descrambler.
- `spiwrite.c` erases and programs one 4 KiB sector: whitelist, dry run, volatile unprotect and restore. Since 0.5.0 it clears WEL
  before the unprotect **(unverified on hardware)**.
- `host/` holds the scripts for the computer: `check_player.sh` and `dump_spi.sh` (both read only), `test_free_sector.sh`, `apply_font_fix.sh`, and `lib.sh` with the
  parts they share. They call `actions_dump` from [actions_flash](https://github.com/ilyakurdyukov/actions_flash).
- `sim/` holds the simulated player: `player_sim.py` runs the compiled payloads in a CPU emulator, `rehearse.py` prepares a folder with
  synthetic data.

Build: `make` on Linux or WSL with `arm-none-eabi-gcc`. The `*.bin` files are ignored by git. Every release has the three
read-only payloads and `SHA256SUMS`, built by CI. They are byte for byte the ones that ran on the tested player. Another
compiler version can give other bytes. `spiwrite.bin` is not attached to releases: read `spiwrite.c`, then build it yourself.

**The whitelist in `spiwrite.c` belongs to firmware `1.101.56`.** Do not reuse it on another firmware. Read [SAFETY.md](../SAFETY.md) first.

## Українська

Невеликі самостійні програми Thumb-2. Комп'ютер завантажує їх в ОЗП чипа через ADFU. Їм потрібен ATJ2157 з тим самим завантажувальним
ПЗП і з SPI NOR. Як вони працюють: [технічні нотатки](../docs/technical-notes.uk.md), розділи 2, 4, 5 і 8. Як запускати:
[reproduce.uk.md](../docs/reproduce.uk.md).

- `spiid.c` шукає SPI-флешку (JEDEC id) на трьох банках виводів.
- `spistat.c` читає JEDEC id і регістри стану 1-3.
- `spiread.c` читає флешку через функцію ПЗП, з розшифруванням або без нього.
- `spiwrite.c` стирає і записує один сектор 4 КіБ: білий список, сухий прогін, тимчасове зняття захисту і його повернення. З версії 0.5.0
  перед зняттям захисту скидає WEL **(unverified: на залізі не перевірено)**.
- У `host/` лежать скрипти для комп'ютера: `check_player.sh` і `dump_spi.sh` (обидва лише читають), `test_free_sector.sh`, `apply_font_fix.sh` і `lib.sh` зі спільними
  частинами. Вони викликають `actions_dump` з [actions_flash](https://github.com/ilyakurdyukov/actions_flash).
- У `sim/` лежить симулятор плеєра: `player_sim.py` виконує зібрані payload в емуляторі процесора, `rehearse.py` готує папку зі штучними даними.

Збирання: `make` на Linux або WSL з `arm-none-eabi-gcc`. Файли `*.bin` не потрапляють у git. У кожному релізі є три програми
для читання і `SHA256SUMS`, зібрані CI. Вони побайтно ті самі, що працювали на перевіреному плеєрі. Інша версія компілятора може дати
інші байти. `spiwrite.bin` до релізів не додано: прочитайте `spiwrite.c` і зберіть самі.

**Білий список у `spiwrite.c` стосується прошивки `1.101.56`.** Не використовуйте його з іншою прошивкою. Спершу прочитайте [SAFETY.md](../SAFETY.md).

## Русский

Небольшие самостоятельные программы Thumb-2. Компьютер загружает их в ОЗУ чипа через ADFU. Им нужен ATJ2157 с тем же загрузочным ПЗУ
и с SPI NOR. Как они работают: [технические заметки](../docs/technical-notes.ru.md), разделы 2, 4, 5 и 8. Как запускать:
[reproduce.ru.md](../docs/reproduce.ru.md).

- `spiid.c` ищет SPI-флешку (JEDEC id) на трёх банках выводов.
- `spistat.c` читает JEDEC id и регистры состояния 1-3.
- `spiread.c` читает флешку через функцию ПЗУ, с расшифровкой или без неё.
- `spiwrite.c` стирает и записывает один сектор 4 КиБ: белый список, сухой прогон, временное снятие защиты и её возврат. С версии 0.5.0
  перед снятием защиты сбрасывает WEL **(unverified: на железе не проверено)**.
- В `host/` лежат скрипты для компьютера: `check_player.sh` и `dump_spi.sh` (оба только читают), `test_free_sector.sh`, `apply_font_fix.sh` и `lib.sh` с общими
  частями. Они вызывают `actions_dump` из [actions_flash](https://github.com/ilyakurdyukov/actions_flash).
- В `sim/` лежит симулятор плеера: `player_sim.py` выполняет собранные payload в эмуляторе процессора, `rehearse.py` готовит папку с искусственными
  данными.

Сборка: `make` на Linux или WSL с `arm-none-eabi-gcc`. Файлы `*.bin` не попадают в git. В каждом релизе есть три программы для
чтения и `SHA256SUMS`, собранные CI. Они побайтно те же, что работали на проверенном плеере. Другая версия компилятора может дать другие
байты. `spiwrite.bin` к релизам не приложен: прочитайте `spiwrite.c` и соберите сами.

**Белый список в `spiwrite.c` относится к прошивке `1.101.56`.** Не используйте его с другой прошивкой. Сначала прочитайте [SAFETY.md](../SAFETY.md).
