# Security policy / Політика безпеки / Политика безопасности

## English

This repository contains tools that can **write to the firmware flash of a media player**, and documentation of how that
flash is protected and scrambled. It does not contain any vendor code.

### What to report privately

- a way to bypass the address whitelist, the dry run or the confirmation in the write tools;
- a bug that could write outside the intended sector, or leave the protection bits changed;
- firmware, dumps, serial numbers or other identifiers that ended up in the repository or its history;
- supply-chain problems in the CI workflow or dependencies.

Please use **Security -> Report a vulnerability** on GitHub (private vulnerability reporting is enabled) instead of a
public issue. There is no bounty. Only the latest `main` is supported.

Ordinary bugs and hardware results belong in public issues.

## Українська

Репозиторій містить інструменти, що **пишуть на флешку плеєра**. Коду виробника в ньому немає. Приватно повідомляйте про таке:

- спосіб обійти білий список адрес, сухий прогін або підтвердження в інструментах запису;
- помилку, через яку запис потрапляє не в той сектор або змінюються біти захисту;
- прошивку, дампи, серійні номери чи інші ідентифікатори в репозиторії або його історії;
- проблеми з ланцюжком постачання в CI чи залежностях.

Скористайтеся **Security -> Report a vulnerability** на GitHub замість публічного issue. Винагороди немає. Підтримується лише остання `main`.
Звичайні помилки й результати на залізі пишіть у публічні issues.

## Русский

Репозиторий содержит инструменты, которые **пишут на флешку плеера**. Кода производителя в нём нет. Приватно сообщайте о таком:

- способ обойти белый список адресов, сухой прогон или подтверждение в инструментах записи;
- ошибка, из-за которой запись попадает не в тот сектор или меняются биты защиты;
- прошивка, дампы, серийные номера или другие идентификаторы в репозитории или его истории;
- проблемы цепочки поставок в CI или зависимостях.

Используйте **Security -> Report a vulnerability** на GitHub вместо публичного issue. Вознаграждения нет. Поддерживается только последняя `main`.
Обычные ошибки и результаты на железе пишите в публичные issues.
