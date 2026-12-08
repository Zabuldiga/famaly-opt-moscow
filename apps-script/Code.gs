const SPREADSHEET_ID = '1IrilWFzxuTn_w6XLQlNrQUpioiRQ941kOuMvUO-UXxQ';
const SHEET_GID = 241753362;
const FIRST_DATA_ROW = 3;
// Two independent blocks on the same worksheet:
// A:C = article, name, stock; D = status for left block.
// E:G = article, name, stock. Do not touch F (name) or other columns.
const BLOCKS = [{articleCol:1, stockCol:3, statusCol:4}, {articleCol:5, stockCol:7, statusCol:null}];

function doPost(e) {
  try {
    const payload = JSON.parse((e && e.postData && e.postData.contents) || '{}');
    const expected = PropertiesService.getScriptProperties().getProperty('GITHUB_SHARED_SECRET');
    if (!expected || payload.secret !== expected) return json({ok:false, error:'Unauthorized'});
    const sheet = SpreadsheetApp.openById(SPREADSHEET_ID).getSheets()
      .find(s => s.getSheetId() === SHEET_GID);
    if (!sheet) throw new Error('Не найден лист gid ' + SHEET_GID);
    if (payload.action === 'read_articles') {
      const last = sheet.getLastRow(), articles=[];
      if (last >= FIRST_DATA_ROW) {
        BLOCKS.forEach(block => {
          const vals=sheet.getRange(FIRST_DATA_ROW,block.articleCol,last-FIRST_DATA_ROW+1,1).getDisplayValues();
          vals.forEach((r,i)=>{
            const offer=String(r[0]||'').trim();
            if (offer) articles.push({row:FIRST_DATA_ROW+i,offer_id:offer,stock_col:block.stockCol,status_col:block.statusCol});
          });
        });
      }
      return json({ok:true,articles:articles});
    }
    if (payload.action === 'write_stocks') {
      if (!Array.isArray(payload.rows)) throw new Error('rows должен быть массивом');
      let updated=0;
      payload.rows.forEach(item=>{
        const row=Number(item.row), stockCol=Number(item.stock_col);
        if (!Number.isInteger(row)||row<FIRST_DATA_ROW||![3,7].includes(stockCol)) return;
        // Write ONLY stock columns C/G. Never alter product names or status columns.
        if (item.stock!==null&&item.stock!==undefined&&Number.isFinite(Number(item.stock))) {
          sheet.getRange(row,stockCol).setValue(Number(item.stock)); updated++;
        }
      });
      return json({ok:true,updated:updated,processed:payload.rows.length});
    }
    throw new Error('Unknown action');
  } catch(err) { return json({ok:false,error:String(err&&err.message||err)}); }
}
function json(obj) { return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON); }
