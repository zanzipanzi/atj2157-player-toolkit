# Safety / Безпека / Безопасность

## English

This repository contains tools that write to the firmware flash of a media player. A wrong write can leave the player
unusable. Use it on a device you own, and only after you have:

1. Found the hardware key that enters ADFU service mode and confirmed it works (on the tested unit: hold the centre
   button while plugging USB with the slider OFF). Without a way back in, a bad write may be unrecoverable. If no key works, **do
   not write at all**: the software command that enters ADFU needs working firmware. That is the case for the RUIZU X02 we tested.
2. Made and verified a full backup of the flash (raw and descrambled) and stored it away from the repository.
3. Checked the chip with `adfu_info`, and the SHA-256 of its boot ROM ([reproduce.md, experiment 1](docs/reproduce.md#1-identify-the-chip)).
   Code meant for another chip or ROM can hang the unit.
4. Tested the write path on an erased, unused sector before touching real data. A write to a protected area is silently
   ignored by the chip, so reading back the same value proves nothing. Use an independent signal: the
   erase poll counter `erase_loops` must be greater than 0, and the sector must read back as written.
5. Used the dry run first and typed the confirmation for every sector.

Things to know:

- We tried the ADFU key only with working firmware. The second boot record in flash checks it, not the ROM
  ([details](docs/technical-notes.md#where-the-adfu-key-is-checked)). In an emulator an erased boot record, or one with a changed bit, starts ADFU
  without the key. Nobody has tried this on a player **(unverified)**. The scripts never write the boot record.
- The scripts that write to the flash and roll it back were rewritten for 0.4.0, and `spiwrite.c` was changed for 0.5.0. They ran only on
  the simulated player **(unverified on hardware)**.
- To check a new player without writing, use [`check_player.sh`](docs/reproduce.md#with-one-command). It does not check the ADFU key.
- Rehearse the whole procedure on the [simulated player](docs/reproduce.md#0-rehearsal-without-a-player) first.
- The rollback path writes the original raw bytes back. Roll back every sector that was changed, not only the last one. It has been proven only on a free sector, **never on the real
  sectors** of the tested unit.
- A program that hangs in service mode can leave the player dead for days until the battery runs flat.
- The sector whitelist and the file offsets in this repository belong to one firmware version (`1.101.56`). Other
  firmware moves things around.
- Do not publish firmware dumps: they are the vendor's copyrighted code and contain identifiers of your unit. The
  `.gitignore` excludes the usual file types; please keep it that way. No warranty, see [LICENSE](LICENSE).

## Українська

У репозиторії є інструменти, які записують у прошивкову флешку плеєра. Помилка може зробити плеєр непрацездатним.
Застосовуйте лише до власного пристрою й лише після того, як ви:

1. Знайшли апаратну кнопку входу в сервісний режим ADFU і переконалися, що вона працює (на перевіреному екземплярі:
   затиснути центральну кнопку й підключити USB при вимикачі в положенні OFF). Без шляху назад невдалий запис може
   виявитися незворотним. Якщо жодна кнопка не працює, **не пишіть зовсім**: програмна команда входу в ADFU потребує живої прошивки.
   Саме так із перевіреним RUIZU X02.
2. Зробили й перевірили повну копію флешки (сиру та розшифровану) і зберігаєте її окремо від репозиторію.
3. Перевірили чип командою `adfu_info` і SHA-256 його завантажувального ПЗП ([reproduce.uk.md, дослід 1](docs/reproduce.uk.md#1-упізнати-чип)).
   Код для іншого чипа або ПЗП може призвести до зависання пристрою.
4. Перевірили запис на стертому, невикористаному секторі, перш ніж торкатися справжніх даних. Запис в захищену
   область чип мовчки ігнорує, тому однакові дані під час читання назад нічого не доводять. Потрібна незалежна ознака:
   лічильник стирання `erase_loops` має бути більшим за 0, а сектор має читатися таким, як записано.
5. Спершу зробили сухий прогін і вводили підтвердження для кожного сектора.

Що важливо знати:

- Кнопку ADFU ми пробували лише з робочою прошивкою. Її перевіряє другий завантажувальний запис на флешці, а не ПЗП
  ([подробиці](docs/technical-notes.uk.md#де-перевіряється-кнопка-adfu)). В емуляторі стертий завантажувальний запис або запис зі зміненим бітом
  запускає ADFU без кнопки. На плеєрі цього ніхто не пробував **(unverified)**. Скрипти ніколи не пишуть завантажувальний запис.
- Скрипти запису й відкату переписано для 0.4.0, а `spiwrite.c` змінено для 0.5.0. Вони запускалися лише на симуляторі плеєра
  **(unverified: на залізі не перевірені)**.
- Щоб перевірити новий плеєр без запису, скористайтеся [`check_player.sh`](docs/reproduce.uk.md#однією-командою). Кнопку ADFU він не перевіряє.
- Спершу прорепетируйте все на [симуляторі плеєра](docs/reproduce.uk.md#0-репетиція-без-плеєра).
- Відкат записує вихідні сирі байти назад. Відкочуйте кожен змінений сектор, а не лише останній. Перевірений лише на вільному секторі, **на справжніх секторах не запускався
  жодного разу**.
- Програма, що зависла в сервісному режимі, може залишити плеєр неробочим на кілька днів, поки не розрядиться батарея.
- Білий список секторів і зміщення файлів стосуються однієї версії прошивки (`1.101.56`). В інших версіях усе
  лежить інакше.
- Не публікуйте дампи прошивки: це захищений авторським правом код виробника, у ньому є ідентифікатори вашого
  екземпляра. `.gitignore` виключає звичайні типи файлів, не прибирайте ці правила. Без гарантій, див. [LICENSE](LICENSE).

## Русский

В репозитории есть инструменты, которые записывают в прошивочную флешку плеера. Ошибка может сделать плеер
неработоспособным. Применяйте только к своему устройству и только после того, как вы:

1. Нашли аппаратную кнопку входа в сервисный режим ADFU и убедились, что она работает (на проверенном экземпляре:
   зажать центральную кнопку и подключить USB при выключателе в положении OFF). Без пути назад неудачная запись может
   оказаться необратимой. Если ни одна кнопка не работает, **не пишите вообще**: программная команда входа в ADFU требует живой
   прошивки. Именно так с проверенным RUIZU X02.
2. Сделали и проверили полную копию флешки (сырую и расшифрованную) и храните её отдельно от репозитория.
3. Проверили чип командой `adfu_info` и SHA-256 его загрузочного ПЗУ ([reproduce.ru.md, опыт 1](docs/reproduce.ru.md#1-опознать-чип)).
   Код для другого чипа или ПЗУ может привести к зависанию устройства.
4. Проверили запись на стёртом, неиспользуемом секторе, прежде чем трогать настоящие данные. Запись в защищённую
   область чип молча игнорирует, поэтому совпадение при чтении назад ничего не доказывает. Нужен независимый
   признак: счётчик стирания `erase_loops` должен быть больше 0, а сектор должен читаться таким, каким записан.
5. Сначала сделали сухой прогон и вводили подтверждение для каждого сектора.

Что важно знать:

- Кнопку ADFU мы пробовали только с рабочей прошивкой. Её проверяет вторая загрузочная запись на флешке, а не ПЗУ
  ([подробности](docs/technical-notes.ru.md#где-проверяется-кнопка-adfu)). В эмуляторе стёртая загрузочная запись или запись с изменённым битом
  запускает ADFU без кнопки. На плеере этого никто не пробовал **(unverified)**. Скрипты никогда не пишут загрузочную запись.
- Скрипты записи и отката переписаны для 0.4.0, а `spiwrite.c` изменён для 0.5.0. Они запускались только на симуляторе плеера
  **(unverified: на железе не проверены)**.
- Чтобы проверить новый плеер без записи, используйте [`check_player.sh`](docs/reproduce.ru.md#одной-командой). Кнопку ADFU он не проверяет.
- Сначала прорепетируйте всё на [симуляторе плеера](docs/reproduce.ru.md#0-репетиция-без-плеера).
- Откат записывает исходные сырые байты обратно. Откатывайте каждый изменённый сектор, а не только последний. Проверен только на свободном секторе, на настоящих секторах не
  запускался ни разу.
- Программа, зависшая в сервисном режиме, может оставить плеер нерабочим на несколько дней, пока не разрядится батарея.
- Белый список секторов и смещения файлов относятся к одной версии прошивки (`1.101.56`). В других версиях всё
  лежит иначе.
- Не публикуйте дампы прошивки: это защищённый авторским правом код производителя, в нём есть идентификаторы вашего
  экземпляра. `.gitignore` исключает обычные типы файлов, не убирайте эти правила. Без гарантий, см. [LICENSE](LICENSE).
