# Famaly Opt Moscow — Ozon FBS Moscow stock checker
Manual GitHub Actions run. Apps Script bridges the Google spreadsheet and GitHub runner.

## Sheet layout (gid 241753362)
- Left block A:C: article in A, name B, stock C; status D.
- Right block E:G: article E, name F, stock G.
- The script reads articles from both A and E, independently by row, and writes stock only to C or G corresponding to the source block. It updates status D only for left A:C block.
- It does not modify names or any other cells. Filters warehouse name containing Moscow and excludes Vzletnaya/Vzlyotnaya.
- Writes available stock (present minus reserved); if no Moscow warehouse row is found, leaves existing stock unchanged.

## Apps Script
1. Google Sheet → Extensions → Apps Script; paste apps-script/Code.gs.
2. Script Properties: GITHUB_SHARED_SECRET = long random secret.
3. Deploy → New deployment → Web app; Execute as Me; access Anyone (requests are validated by secret). Copy /exec URL.

## GitHub Actions secrets
Settings → Secrets and variables → Actions:
- GAS_WEB_APP_URL
- GAS_SHARED_SECRET (same as Script Property)
- OZON_CLIENT_ID
- OZON_API_KEY

Run Actions → Ozon Moscow FBS stock sync → Run workflow.

First run must be monitored. Ozon endpoint response/warehouse-name labels may vary; ensure returned warehouse identity matches Moscow and not Vzletnaya before relying on bulk results. Never commit API keys.
