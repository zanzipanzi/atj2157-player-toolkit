# Contributing / Як допомогти / Как помочь

[English](#english) | [Українська](#українська) | [Русский](#русский)

## English

Reports from real players are needed most, because most of what is
here was verified on a single unit.

### Reports from real players (most wanted)

Open an issue with the Hardware test report form: what you tried (video AVI/AMV, font patch, flash read/write), the
player and chip (`adfu_info` answer), the firmware version string, and the result. Failures are as useful as successes.
Issues in English, Ukrainian or Russian are all fine.

### Hard rules

- **Never attach or commit firmware, ROM or flash dumps, unpacked firmware files, donor fonts, photos of a device or
  anything that carries a serial number or user data.** They are the vendor's copyrighted code and identify your unit.
  The `.gitignore` blocks the usual file types; do not work around it. To describe a finding, give hashes, offsets and
  short hex excerpts. The photo of the player in the README is the only exception, added by the owner of the repository.
- Read [SAFETY.md](SAFETY.md) before running or proposing anything that writes to flash. Do not widen the address
  whitelist in `payload/spiwrite.c` without evidence from a dump of the same firmware.
- Mark anything you did not test on hardware as **(unverified)** in the docs.

### Code changes

```
pip install -r requirements.txt
python -m pytest tools/tests -q
```

Python 3.10+, small functions, no new dependencies without a reason. CI runs the tests on Python 3.10-3.13, builds the
chip payloads and runs them with the host scripts on the simulated player. To do the same locally: `make -C payload` first.
The charts in `docs/img` are drawn by a script. After a change in `docs/charts` run `python docs/charts/make_charts.py`; a test compares
the pictures with the script. `docs/charts/measure.py` computes the data files again from your own dumps.
A change that a user can notice goes into the changelog, a new open question into the to-do list, in all three languages. By contributing you agree that your code is released under the MIT license and your text and charts
under CC BY 4.0.

### Conduct and security

See the [Code of Conduct](CODE_OF_CONDUCT.md). Security-relevant problems (for example a way around the whitelist or the
dry run, or a leaked identifier) should go through the private form described in [SECURITY.md](SECURITY.md).

## Українська

Найбільше потрібні звіти зі справжніх плеєрів, бо майже все тут перевірено на одному екземплярі.

- Звіт: відкрийте issue з формою Hardware test report. Напишіть, що пробували (відео, шрифт, читання або запис), який плеєр і чип
  (відповідь `adfu_info`), рядок версії прошивки і результат. Невдачі так само корисні, як удачі. Можна писати англійською, українською або російською.
- **Ніколи не додавайте й не комітьте** прошивки, дампи ПЗП чи флешки, розпаковані файли прошивки, донорські шрифти, фотографії пристрою і
  все, де є серійний номер або дані користувача. Для опису достатньо хешів, зміщень і коротких фрагментів hex.
  Фотографія плеєра в README є єдиним винятком, її додав власник репозиторію.
- Прочитайте [SAFETY.md](SAFETY.md) до будь-якого запису. Не розширюйте білий список у `payload/spiwrite.c` без доказів із дампа тієї самої прошивки.
- Усе, що не перевірено на залізі, позначайте **(unverified)**.
- Код: `pip install -r requirements.txt`, `make -C payload`, `python -m pytest tools/tests -q`. Python 3.10+, невеликі функції, без нових
  залежностей без потреби. Графіки в `docs/img` малює скрипт: після зміни в `docs/charts` запустіть `python docs/charts/make_charts.py`. Помітну зміну запишіть у журнал, а нове відкрите питання у список справ, трьома мовами.
- Код публікується за ліцензією MIT, а текст і графіки за CC BY 4.0. Правила спілкування: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
  Проблеми безпеки: [SECURITY.md](SECURITY.md).

## Русский

Больше всего нужны отчёты с настоящих плееров, потому что почти всё здесь проверено на одном экземпляре.

- Отчёт: откройте issue с формой Hardware test report. Напишите, что пробовали (видео, шрифт, чтение или запись), какой плеер и чип
  (ответ `adfu_info`), строку версии прошивки и результат. Неудачи так же полезны, как удачи. Можно писать на английском, украинском или русском.
- **Никогда не прикладывайте и не коммитьте** прошивки, дампы ПЗУ или флешки, распакованные файлы прошивки, донорские шрифты, фотографии
  устройства и всё, где есть серийный номер или данные пользователя. Для описания достаточно хешей, смещений и коротких фрагментов hex.
  Фотография плеера в README единственное исключение, её добавил владелец репозитория.
- Прочитайте [SAFETY.md](SAFETY.md) до любой записи. Не расширяйте белый список в `payload/spiwrite.c` без доказательств из дампа той же прошивки.
- Всё, что не проверено на железе, помечайте **(unverified)**.
- Код: `pip install -r requirements.txt`, `make -C payload`, `python -m pytest tools/tests -q`. Python 3.10+, небольшие функции, без новых
  зависимостей без нужды. Графики в `docs/img` рисует скрипт: после изменения в `docs/charts` запустите `python docs/charts/make_charts.py`. Заметное изменение запишите в журнал, а новый открытый вопрос в список дел, на трёх языках.
- Код публикуется по лицензии MIT, а текст и графики по CC BY 4.0. Правила общения: [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md).
  Проблемы безопасности: [SECURITY.md](SECURITY.md).
