const SPREADSHEET_ID = '11WgGifLWsLvqD-x1LktbxCsH5iVfXNqIDsjP3EZzQ4A';
const SHEET_GID = 1245485868;
const FIRST_DATA_ROW = 3;
// Two independent blocks on the same worksheet:
// A:C = article, name, stock; D = status for left block.
// E:G = article, name, stock. Do not touch F (name) or other columns.
const BLOCKS = [{articleCol:1, stockCol:3, statusCol:4}, {articleCol:5, stockCol:7, statusCol:8}];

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
      const preview = sheet.getRange(1,1,Math.min(10,last||10),8).getDisplayValues();
      const formulas = sheet.getRange(1,1,Math.min(10,last||10),8).getFormulas();
      return json({ok:true,articles:articles,diagnostic:{sheet_name:sheet.getName(),last_row:last,preview:preview,formulas:formulas}});
    }
    if (payload.action === 'write_stocks') {
      if (!Array.isArray(payload.rows)) throw new Error('rows должен быть массивом');
      let updated=0, statuses=0, notFound=0;
      payload.rows.forEach(item=>{
        const row=Number(item.row), stockCol=Number(item.stock_col), statusCol=item.status_col===null?null:Number(item.status_col);
        if (!Number.isInteger(row)||row<FIRST_DATA_ROW||![3,7].includes(stockCol)||![4,8].includes(statusCol)) return;
        // Missing from Ozon catalog: stock is null, preserve prior numeric cell.
        // Confirmed catalog item with no Moscow row is sent as numeric zero.
        if (item.stock!==null&&item.stock!==undefined&&Number.isFinite(Number(item.stock))) {
          sheet.getRange(row,stockCol).setValue(Number(item.stock)); updated++;
        }
        if (item.status!==undefined) {
          sheet.getRange(row,statusCol).setValue(String(item.status).slice(0,250));
          statuses++;
          if (String(item.status).indexOf('НЕ НАЙДЕН')>=0) notFound++;
        }
      });
      // Match the Windows utility: missing catalog offers first; then positive stock
      // descending; zero-stock offers last. Sort each four-column block independently.
      sortProductBlock(sheet,1,4);
      sortProductBlock(sheet,5,4);
      return json({ok:true,updated:updated,statuses:statuses,not_found:notFound,processed:payload.rows.length});
    }
    throw new Error('Unknown action');
  } catch(err) { return json({ok:false,error:String(err&&err.message||err)}); }
}
function json(obj) { return ContentService.createTextOutput(JSON.stringify(obj)).setMimeType(ContentService.MimeType.JSON); }

function sortProductBlock(sheet, startCol, width) {
  const last=sheet.getLastRow();
  if (last<FIRST_DATA_ROW) return;
  const range=sheet.getRange(FIRST_DATA_ROW,startCol,last-FIRST_DATA_ROW+1,width);
  const values=range.getValues();
  const records=values.filter(row=>row.some(v=>v!==''&&v!==null));
  const stockIndex=2, statusIndex=3;
  function key(row) {
    const status=String(row[statusIndex]||'').toUpperCase();
    const q=Number(row[stockIndex]);
    if (status.indexOf('НЕ НАЙДЕН')>=0) return [0,0,String(row[0]||'').toLowerCase()];
    if (Number.isFinite(q)&&q>0) return [1,-q,String(row[0]||'').toLowerCase()];
    if (Number.isFinite(q)&&q===0) return [3,0,String(row[0]||'').toLowerCase()];
    return [2,0,String(row[0]||'').toLowerCase()];
  }
  records.sort((a,b)=>{const x=key(a),y=key(b);for(let i=0;i<x.length;i++){if(x[i]<y[i])return -1;if(x[i]>y[i])return 1;}return 0;});
  const output=records.concat(Array(values.length-records.length).fill(null).map(()=>Array(width).fill('')));
  range.clearContent();
  if(output.length) range.setValues(output);
}
