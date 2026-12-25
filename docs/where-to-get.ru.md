# Где взять всё нужное

В этом репозитории нет прошивок, кода производителя и шрифтов. Ниже перечислено свободное ПО, которое вы ставите сами,
и файлы, которые вы берёте со своего плеера. Другие языки: [English](where-to-get.md), [Українська](where-to-get.uk.md).
Здесь перечислены только источники. Сами шаги описаны в
[reproduce.ru.md](reproduce.ru.md).

| Что нужно | Для чего | Откуда |
|---|---|---|
| Python 3.10+ | все `tools/` | https://www.python.org/downloads/ |
| `ffmpeg` | конвертер видео | https://ffmpeg.org/download.html (Windows: `winget install Gyan.FFmpeg`, Debian/Ubuntu: `apt install ffmpeg`) |
| `actions_dump` + `adfus.bin` | связь с чипом по USB | https://github.com/ilyakurdyukov/actions_flash (собираете сами, см. ниже) |
| `arm-none-eabi-gcc` | сборка `payload/` | `apt install gcc-arm-none-eabi` или https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads |
| Linux с USB | всё, что трогает чип | `actions_dump` работает на Linux (libusb): https://libusb.info/ |
| ваш дамп прошивки | `lfi_tool.py`, правка шрифта | вы читаете его со своего плеера: [reproduce.ru.md, опыт 2](reproduce.ru.md#2-прочитать-всю-флешку) |
| донорский шрифт | правка кириллицы и украинского | собрать свободный из GNU Unifont (рекомендуется) или другие варианты ниже |
| `MMM_VP.AL` | только необязательная проверка эмулятором | достаётся из вашего дампа прошивки (ниже) |

## 1. `actions_dump` и `adfus.bin`

```
git clone https://github.com/ilyakurdyukov/actions_flash
cd actions_flash && make                  # собирает actions_dump (нужен пакет разработчика libusb-1.0)
cd payload_arm && make NAME=adfus         # собирает adfus.bin для ATJ2157 (нужен arm-none-eabi-gcc)
```

`adfus.bin` собирается из открытых исходников, так что скачивать ничего не нужно. Для ATJ2157 его нужно загружать по адресу
`0x118000` (см. README проекта). Запускайте `actions_dump` из этого каталога: shell-скрипты из
[`payload/host/`](../payload/host) ожидают его в текущей папке.

Для плеера с NAND важна версия: сборка из коммита `0a7d9cf` выполняла `dump_nand`, но не открывала выходной файл. Коммит `aad4d7c`
работает.

## 2. Донорский шрифт

Инструменты правки копируют кириллические глифы из донорского файла (65536 записей по 33 байта, раскладка `UNICODE.FON` от
Actions). Три способа его достать, от лучшего:

а) Собрать свободный донор из GNU Unifont (рекомендуется, проприетарные файлы не нужны).
Шрифт Unifont свободный (SIL Open Font License 1.1 или GPL 2+ с исключением для встраивания шрифтов) и покрывает весь
кириллический блок, включая `Є І Ї Ґ`.

```
curl -LO https://ftp.gnu.org/gnu/unifont/unifont-18.0.01/unifont_all-18.0.01.hex.gz   # новые версии: https://ftp.gnu.org/gnu/unifont/
python tools/make_donor_from_unifont.py unifont_all-18.0.01.hex.gz donor.FON --preview preview.png
```

Буквы 8x16, чуть шире и круглее оригинального шрифта Actions; по умолчанию их делают пропорциональными (пустые столбцы
обрезаются). `--mono` оставляет фиксированный шаг 8 px. Картинка-просмотр показывает только кириллицу (пробелы и знаки
препинания берутся из шрифта самого плеера, поэтому слова в этом просмотре слиплись).

б) Стандартный шрифт из SDK Actions. Файл `UNICODE.FON` из SDK Actions идёт и в прошивке AGPTEK A02; мы
проверили, что оба файла побайтно идентичны (2 162 688 байт, SHA-256
`4ebc2bed57ac29ab145c11455d4a5ae67a4bce7aae07cfd14676b4ffbadb1c85`). Он есть в публичном стороннем репозитории с исходниками
SDK Actions:
https://github.com/malos17713/US212A_ATJ2127/tree/master/case/fwpkg/font (сам файл:
`https://raw.githubusercontent.com/malos17713/US212A_ATJ2127/master/case/fwpkg/font/UNICODE.FON`).
Мы не размещаем и не поддерживаем этот репозиторий; его правовой статус мы оценить не можем, поэтому проверьте, что разрешено у
вас, или предпочтите вариант (а). Проверяйте скачанное командой `sha256sum UNICODE.FON`.

в) Из прошивки другого плеера Actions. Извлеките `UNICODE.FON` из дампа прошивки того плеера командой
`python tools/lfi_tool.py extract dump_plain.bin out/`. AGPTEK A02 (тоже ATJ2157) описан, вместе с инструментами, которые
скачивают его официальное обновление и проверяют по хешу, в https://github.com/TheWirelessPhoenix/a02-os (см. его
`docs/FLASH-INSTALL.md`).

Затем исправьте шрифт, как описано в [reproduce.ru.md, опыт 3](reproduce.ru.md#3-проверить-шифратор-и-собрать-новый-шрифт). Шрифт на
проверенном плеере сделан из донора (б). Донор из Unifont проходит все проверки инструментов, но на плеере его ещё никто не пробовал
**(unverified)**.

## 3. `MMM_VP.AL` (необязательно)

Видеомодуль плеера нужен только `tools/mmm_vp_walker_emu.py` (и дополнительной проверке внутри `make_player_avi.py`). Извлеките его из
своего дампа командой `lfi_tool.py extract` и укажите путь в переменной `MMM_VP_AL`, см.
[reproduce.ru.md, опыт 6](reproduce.ru.md#6-сконвертировать-видео). В Windows PowerShell: `$env:MMM_VP_AL = "fw\MMM_VP.AL"`. Без него
конвертер всё равно работает и сообщает, что проверка разбором из прошивки пропущена.

## 4. Связанные проекты

- [actions_flash](https://github.com/ilyakurdyukov/actions_flash): `actions_dump`, набор команд ADFU, `fwhelper` для образов LFI.
- [a02-os](https://github.com/TheWirelessPhoenix/a02-os) (MIT): открытая ОС-замена для AGPTEK A02 (ATJ2157) с описанными
  процедурами прошивки; полезно, если у вас A02.
- [Rockbox `atjboottool`](https://github.com/Rockbox/rockbox/tree/master/utils/atj2137/atjboottool): расшифровывает файлы
  обновления `UPGRADE.HEX` / `.FWU` плееров ATJ213x/ATJ2127.

## 5. Плеер для опытов

Проверенной ссылки на магазин нет. На двух страницах ниже (просмотрены 24 декабря 2026) корпус похож на плеер 1
(безымянный, с SPI NOR). **(unverified)**: ни один плеер оттуда здесь ещё не проверяли.

- [AliExpress 1005012350927884](https://www.aliexpress.com/item/1005012350927884.html), магазин NVPONE. Варианты называются
  "no Card" и "32G Card", то есть память в названии означает карту.
- [AliExpress 1005013109464931](https://www.aliexpress.com/item/1005013109464931.html), другой продавец, на фото такой же корпус.

На страницах не указаны ни чип, ни наличие внутренней памяти. В таком же корпусе может быть другой чип, поэтому начните с
[reproduce.ru.md, опыт 1](reproduce.ru.md#1-опознать-чип): он ничего не пишет на флешку. Перед любой записью пройдите
[SAFETY.md](../SAFETY.md). Действительно проверенные плееры перечислены в [compatibility.md](compatibility.md).

Никогда не загружайте прошивки, дампы и шрифты, взятые с устройства, в этот репозиторий или в issue. Для описания находки
достаточно хешей, смещений и коротких фрагментов hex.
