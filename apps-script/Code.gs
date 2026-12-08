const SPREADSHEET_ID = '1IrilWFzxuTn_w6XLQlNrQUpioiRQ941kOuMvUO-UXxQ';
const SHEET_GID = 241753362;
const FIRST_DATA_ROW = 3; // row 1 title, row 2 headers
const ARTICLE_COL = 1;    // A
const STOCK_COL = 3;      // C
const STATUS_COL = 4;     // D

function doPost(e) {
  try {
    const payload = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    const props = PropertiesService.getScriptProperties();
    const expected = props.getProperty('GITHUB_SHARED_SECRET');
    if (!expected || payload.secret !== expected) return json({ok:false, error:'Unauthorized'}, 401);

    const action = payload.action;
    const sheet = SpreadsheetApp.openById(SPREADSHEET_ID)
      .getSheets().find(s => s.getSheetId() === SHEET_GID);
    if (!sheet) throw new Error('Не найден лист с gid ' + SHEET_GID);

    if (action === 'read_articles') {
      const last = sheet.getLastRow();
      if (last < FIRST_DATA_ROW) return json({ok:true, articles:[]});
      const vals = sheet.getRange(FIRST_DATA_ROW, ARTICLE_COL, last-FIRST_DATA_ROW+1, 1).getDisplayValues();
      const articles = vals.map((r,i)=>({row:FIRST_DATA_ROW+i, offer_id:String(r[0]).trim()}))
        .filter(x=>x.offer_id);
      return json({ok:true, articles:articles});
    }

    if (action === 'write_stocks') {
      if (!Array.isArray(payload.rows)) throw new Error('rows должен быть массивом');
      let updated = 0;
      payload.rows.forEach(item => {
        const row = Number(item.row);
        if (!Number.isInteger(row) || row < FIRST_DATA_ROW) return;
        const status = String(item.status || '').slice(0,250);
        // Only touch C (остаток) and D (status); never modify BAU block E:G.
        if (item.stock !== null && item.stock !== undefined && Number.isFinite(Number(item.stock))) {
          sheet.getRange(row, STOCK_COL).setValue(Number(item.stock));
          updated++;
        }
        sheet.getRange(row, STATUS_COL).setValue(status);
      });
      return json({ok:true, updated:updated, processed:payload.rows.length});
    }
    throw new Error('Unknown action');
  } catch(err) {
    return json({ok:false, error:String(err && err.message || err)});
  }
}
function json(obj) {
  return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON);
}