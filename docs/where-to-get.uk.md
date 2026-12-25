# Де взяти все потрібне

У цьому репозиторії немає прошивок, коду виробника й шрифтів. Нижче перелічено вільне програмне забезпечення, яке ви
встановлюєте самі, і файли, які ви берете зі свого плеєра. Інші мови: [English](where-to-get.md),
[Русский](where-to-get.ru.md). Тут перелічено лише джерела. Самі кроки описано в
[reproduce.uk.md](reproduce.uk.md).

| Що потрібно | Для чого | Звідки |
|---|---|---|
| Python 3.10+ | усі `tools/` | https://www.python.org/downloads/ |
| `ffmpeg` | конвертер відео | https://ffmpeg.org/download.html (Windows: `winget install Gyan.FFmpeg`, Debian/Ubuntu: `apt install ffmpeg`) |
| `actions_dump` + `adfus.bin` | зв'язок із чипом по USB | https://github.com/ilyakurdyukov/actions_flash (збираєте самі, див. нижче) |
| `arm-none-eabi-gcc` | збирання `payload/` | `apt install gcc-arm-none-eabi` або https://developer.arm.com/downloads/-/arm-gnu-toolchain-downloads |
| Linux із USB | усе, що торкається чипа | `actions_dump` працює на Linux (libusb): https://libusb.info/ |
| ваш дамп прошивки | `lfi_tool.py`, правка шрифту | ви читаєте його зі свого плеєра: [reproduce.uk.md, дослід 2](reproduce.uk.md#2-прочитати-всю-флешку) |
| донорський шрифт | правка кирилиці й української | зібрати вільний із GNU Unifont (рекомендовано) або інші варіанти нижче |
| `MMM_VP.AL` | лише необов'язкова перевірка емулятором | дістається з вашого дампа прошивки (нижче) |

## 1. `actions_dump` і `adfus.bin`

```
git clone https://github.com/ilyakurdyukov/actions_flash
cd actions_flash && make                  # збирає actions_dump (потрібен пакет розробника libusb-1.0)
cd payload_arm && make NAME=adfus         # збирає adfus.bin для ATJ2157 (потрібен arm-none-eabi-gcc)
```

`adfus.bin` збирається з відкритих джерел, тож завантажувати нічого не треба. Для ATJ2157 його слід завантажувати за адресою
`0x118000` (див. README проєкту). Запускайте `actions_dump` з цього каталогу: shell-скрипти з
[`payload/host/`](../payload/host) очікують його в поточній теці.

Для плеєра з NAND важлива версія: збірка з коміту `0a7d9cf` виконувала `dump_nand`, але не відкривала вихідний файл. Коміт `aad4d7c`
працює.

## 2. Донорський шрифт

Інструменти правки копіюють кириличні гліфи з донорського файла (65536 записів по 33 байти, розкладка `UNICODE.FON` від
Actions). Три способи його дістати, від найкращого:

а) Зібрати вільний донор із GNU Unifont (рекомендовано, пропрієтарні файли не потрібні).
Шрифт Unifont вільний (SIL Open Font License 1.1 або GPL 2+ з винятком для вбудовування шрифтів) і покриває весь кириличний блок,
зокрема `Є І Ї Ґ`.

```
curl -LO https://ftp.gnu.org/gnu/unifont/unifont-18.0.01/unifont_all-18.0.01.hex.gz   # новіші версії: https://ftp.gnu.org/gnu/unifont/
python tools/make_donor_from_unifont.py unifont_all-18.0.01.hex.gz donor.FON --preview preview.png
```

Літери 8x16, трохи ширші й округліші за оригінальний шрифт Actions; за замовчуванням їх робимо пропорційними (порожні стовпці
обрізаємо). `--mono` лишає фіксований крок 8 px. Картинка-перегляд показує лише кирилицю (пробіли й розділові знаки беруться зі
шрифту самого плеєра, тому слова в цьому перегляді склеєні).

б) Стандартний шрифт з SDK Actions. Файл `UNICODE.FON` з SDK Actions йде і в прошивці AGPTEK A02; ми
перевірили, що обидва файли побайтно ідентичні (2 162 688 байт, SHA-256
`4ebc2bed57ac29ab145c11455d4a5ae67a4bce7aae07cfd14676b4ffbadb1c85`). Він є в публічному сторонньому репозиторії з вихідними
кодами SDK Actions:
https://github.com/malos17713/US212A_ATJ2127/tree/master/case/fwpkg/font (сам файл:
`https://raw.githubusercontent.com/malos17713/US212A_ATJ2127/master/case/fwpkg/font/UNICODE.FON`).
Ми не розміщуємо й не підтримуємо цей репозиторій; оцінювати його правовий статус не нам, тож перевірте, що дозволено у вас,
або віддайте перевагу варіантові (а). Перевіряйте завантаження командою `sha256sum UNICODE.FON`.

в) З прошивки іншого плеєра Actions. Витягніть `UNICODE.FON` із дампа прошивки того плеєра командою
`python tools/lfi_tool.py extract dump_plain.bin out/`. AGPTEK A02 (теж ATJ2157) описано, разом з інструментами, що
завантажують його офіційне оновлення й перевіряють за хешем, у https://github.com/TheWirelessPhoenix/a02-os (див. його
`docs/FLASH-INSTALL.md`).

Потім виправте шрифт, як описано в [reproduce.uk.md, дослід 3](reproduce.uk.md#3-перевірити-шифратор-і-зібрати-новий-шрифт). Шрифт на
перевіреному плеєрі зроблено з донора (б). Донор з Unifont проходить усі перевірки інструментів, але на плеєрі його ще ніхто не пробував
**(unverified)**.

## 3. `MMM_VP.AL` (необов'язково)

Відеомодуль плеєра потрібен лише `tools/mmm_vp_walker_emu.py` (і додатковій перевірці всередині `make_player_avi.py`). Витягніть його зі
свого дампа командою `lfi_tool.py extract` і вкажіть шлях у змінній `MMM_VP_AL`, див.
[reproduce.uk.md, дослід 6](reproduce.uk.md#6-сконвертувати-відео). У Windows PowerShell: `$env:MMM_VP_AL = "fw\MMM_VP.AL"`. Без нього
конвертер усе одно працює й повідомляє, що перевірку розбором із прошивки пропущено.

## 4. Пов'язані проєкти, про які варто знати

- [actions_flash](https://github.com/ilyakurdyukov/actions_flash): `actions_dump`, набір команд ADFU, `fwhelper` для образів LFI.
- [a02-os](https://github.com/TheWirelessPhoenix/a02-os) (MIT): відкрита ОС-заміна для AGPTEK A02 (ATJ2157) з описаними
  процедурами прошивання; корисно, якщо у вас A02.
- [Rockbox `atjboottool`](https://github.com/Rockbox/rockbox/tree/master/utils/atj2137/atjboottool): розшифровує файли
  оновлення `UPGRADE.HEX` / `.FWU` для плеєрів ATJ213x/ATJ2127.

## 5. Плеєр для дослідів

Перевіреного посилання на магазин немає. На двох сторінках нижче (переглянуто 24 грудня 2026) корпус схожий на плеєр 1
(безіменний, із SPI NOR). **(unverified)**: жодного плеєра звідти тут ще не перевіряли.

- [AliExpress 1005012350927884](https://www.aliexpress.com/item/1005012350927884.html), магазин NVPONE. Варіанти називаються
  "no Card" і "32G Card", тобто пам'ять у назві означає картку.
- [AliExpress 1005013109464931](https://www.aliexpress.com/item/1005013109464931.html), інший продавець, на фото такий самий корпус.

На сторінках не вказано ні чип, ні наявність внутрішньої пам'яті. У такому самому корпусі може бути інший чип, тому почніть із
[reproduce.uk.md, дослід 1](reproduce.uk.md#1-упізнати-чип): він нічого не пише на флешку. Перед будь-яким записом пройдіть
[SAFETY.md](../SAFETY.md). Справді перевірені плеєри наведено в [compatibility.md](compatibility.md).

Ніколи не завантажуйте прошивки, дампи чи шрифти, взяті з пристрою, у цей репозиторій чи в issue. Для опису знахідки
достатньо хешів, зміщень і коротких фрагментів hex.
