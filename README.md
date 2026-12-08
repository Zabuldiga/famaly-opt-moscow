# Famaly Opt Moscow — Ozon FBS Moscow stock checker

Ручной запуск GitHub Actions для чтения остатков Ozon FBS по артикулам из Google Sheets.

## Что обновляет
- Google Spreadsheet ID задан в Apps Script.
- Лист по gid 241753362 (скрин: «остатки»).
- Артикул: A, данные начинаются с 3 строки.
- Остаток: C.
- Статус: D.
- Не меняет столбцы E:G (вторая витрина/BAU), не меняет остатки в Ozon.
- Склад фильтруется по имени, содержащему «Москва»; строки «Взлетная/Взлётная» исключаются.
- В ячейку C записывается доступный остаток present - reserved. Если московский склад не найден, C не перезаписывается, статус сообщает об этом.

## 1. Apps Script
1. Открой указанную Google Таблицу → Расширения → Apps Script.
2. Создай проект и вставь содержимое `apps-script/Code.gs`.
3. В Project Settings → Script properties добавь:
   - `GITHUB_SHARED_SECRET` = длинный случайный секрет (не публикуй).
4. Deploy → New deployment → Web app:
   - Execute as: Me
   - Who has access: Anyone (доступ защищён shared secret; не используй слабый секрет).
5. Скопируй Web app URL, заканчивающийся `/exec`.

## 2. GitHub Secrets
В репозитории Settings → Secrets and variables → Actions → New repository secret:
- `GAS_WEB_APP_URL` — URL Web App /exec
- `GAS_SHARED_SECRET` — тот же секрет
- `OZON_CLIENT_ID` — Client ID магазина
- `OZON_API_KEY` — API key магазина

## 3. Запуск
Actions → Ozon Moscow FBS stock sync → Run workflow.

## Важно
- Не добавляй ключи в файлы репозитория.
- Сначала проверь Apps Script permissions, выдав доступ к таблице тому Google-аккаунту, под которым развёрнут Web App.
- API Ozon и формат ответа могут отличаться по аккаунту/актуальной версии. Первый запуск проверь на небольшой копии/нескольких строках. Workflow пишет только в C:D.
