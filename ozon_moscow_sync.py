import os, json, time, urllib.request, urllib.error

GAS_URL=os.environ["GAS_WEB_APP_URL"].strip()
GAS_SECRET=os.environ["GAS_SHARED_SECRET"]
CLIENT_ID=os.environ["OZON_CLIENT_ID"]
API_KEY=os.environ["OZON_API_KEY"]
OZON="https://api-seller.ozon.ru"
STOCKS_ENDPOINT="/v2/product/info/stocks-by-warehouse/fbs"
WAREHOUSE_MARK="москва"
BATCH_SIZE=1000
PAGE_LIMIT=1000

def gas(payload):
    payload["secret"]=GAS_SECRET
    req=urllib.request.Request(GAS_URL,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"},method="POST")
    with urllib.request.urlopen(req,timeout=90) as r: return json.loads(r.read().decode())

def ozon(path,payload):
    req=urllib.request.Request(OZON+path,data=json.dumps(payload).encode(),headers={"Client-Id":CLIENT_ID,"Api-Key":API_KEY,"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=90) as r: return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body=e.read().decode("utf-8","replace")[:2000]
        raise RuntimeError(f"Ozon HTTP {e.code}: {body}") from e

def response_root(resp):
    return resp.get("result",resp) if isinstance(resp,dict) else resp

def extract_items(resp):
    root=response_root(resp)
    if isinstance(root,list): return root
    if isinstance(root,dict):
        for k in ("products","items","stocks","rows","result"):
            if isinstance(root.get(k),list): return root[k]
    return []

def fetch_batch_with_isolation(batch, stocks, skipped):
    """A validation error can poison a batch. Bisect it until valid offers are kept
    and individually rejected/incomplete offers are reported without aborting sync."""
    cursor=""
    seen_cursors=set()
    try:
        for page in range(100):
            payload={"offer_id":batch,"limit":PAGE_LIMIT}
            if cursor: payload["cursor"]=cursor
            data=ozon(STOCKS_ENDPOINT,payload)
            root=response_root(data)
            items=extract_items(data)
            for item in items:
                offer=str(item.get("offer_id") or item.get("offerId") or "").strip()
                if not offer or offer not in batch: continue
                warehouse=str(item.get("warehouse_name") or item.get("warehouseName") or item.get("name") or "")
                folded=warehouse.casefold()
                if WAREHOUSE_MARK not in folded or "взлет" in folded or "взлёт" in folded: continue
                try:
                    present=int(item.get("present",item.get("stock",item.get("quantity",0))) or 0)
                    reserved=int(item.get("reserved",0) or 0)
                    free=item.get("free_stock")
                    value=max(0,int(free)) if free is not None else max(0,present-reserved)
                except (ValueError,TypeError):
                    continue
                stocks[offer]=stocks.get(offer,0)+value
            if not isinstance(root,dict): break
            next_cursor=str(root.get("cursor") or root.get("next_cursor") or "")
            has_next=bool(root.get("has_next",root.get("has_more",False)))
            if not has_next or not next_cursor or next_cursor==cursor or next_cursor in seen_cursors: break
            seen_cursors.add(next_cursor)
            cursor=next_cursor
    except RuntimeError as exc:
        msg=str(exc)
        if "product creation incomplete" not in msg.casefold():
            raise
        if len(batch)==1:
            skipped.append((batch[0],msg))
            print(f"Пропущен артикул {batch[0]}: карточка не завершена/ошибка API")
            return
        mid=len(batch)//2
        fetch_batch_with_isolation(batch[:mid],stocks,skipped)
        fetch_batch_with_isolation(batch[mid:],stocks,skipped)

def get_moscow_stocks(offers):
    """Fetch up to 1000 offer IDs/request; isolate Ozon's incomplete-card errors."""
    stocks={}
    skipped=[]
    unique=list(dict.fromkeys(str(x).strip() for x in offers if str(x).strip()))
    for start in range(0,len(unique),BATCH_SIZE):
        batch=unique[start:start+BATCH_SIZE]
        fetch_batch_with_isolation(batch,stocks,skipped)
        print(f"Ozon batches: {min(start+BATCH_SIZE,len(unique))}/{len(unique)} offer IDs")
        if start+BATCH_SIZE<len(unique): time.sleep(0.15)
    if skipped:
        print(f"Внимание: не удалось получить данные по {len(skipped)} артикулам:")
        for offer,reason in skipped[:30]: print(f"  - {offer}: {reason[:220]}")
        if len(skipped)>30: print(f"  ... и ещё {len(skipped)-30}")
    return stocks

def main():
    read=gas({"action":"read_articles"})
    if not read.get("ok"): raise RuntimeError(read.get("error","Apps Script read failed"))
    articles=read.get("articles",[])
    print("Артикулов в обоих блоках таблицы:",len(articles))
    offers=list(dict.fromkeys(str(item.get("offer_id","")).strip() for item in articles if str(item.get("offer_id","")).strip()))
    print("Уникальных артикулов для запроса Ozon:",len(offers))
    stocks=get_moscow_stocks(offers)
    rows=[]
    missing=set()
    for item in articles:
        offer=str(item.get("offer_id","")).strip()
        stock=stocks.get(offer)
        # For known absent/incomplete products, leave the stock cell unchanged (never write 0)
        # and mark the adjacent status column with the explicit Ozon-not-found status.
        if offer in missing:
            stock=None
        rows.append({"row":int(item["row"]),"stock_col":int(item["stock_col"]),"status_col":None,"stock":stock,"status":"НЕ НАЙДЕН В OZON" if stock is None else "OK · Москва"})
    result=gas({"action":"write_stocks","rows":rows})
    if not result.get("ok"): raise RuntimeError(result.get("error","Apps Script write failed"))
    print("Завершено. Обновлено ячеек остатков:",result.get("updated"),"строк:",result.get("processed"))
if __name__=="__main__": main()
