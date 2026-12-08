import os, json, sys, time, urllib.request, urllib.error

GAS_URL = os.environ["GAS_WEB_APP_URL"].strip()
GAS_SECRET = os.environ["GAS_SHARED_SECRET"]
CLIENT_ID = os.environ["OZON_CLIENT_ID"]
API_KEY = os.environ["OZON_API_KEY"]
OZON = "https://api-seller.ozon.ru"
WAREHOUSE_MARK = "москва"

def gas(payload):
    payload["secret"] = GAS_SECRET
    req = urllib.request.Request(GAS_URL, data=json.dumps(payload).encode(),
        headers={"Content-Type":"application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8"))

def ozon(path, payload):
    req = urllib.request.Request(OZON+path, data=json.dumps(payload).encode(),
        headers={"Client-Id":CLIENT_ID,"Api-Key":API_KEY,"Content-Type":"application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=90) as r:
        return json.loads(r.read().decode("utf-8"))

def extract_items(resp):
    root=resp.get("result",resp)
    if isinstance(root,list): return root
    if isinstance(root,dict):
        for k in ("items","stocks","rows","products"):
            if isinstance(root.get(k),list): return root[k]
    return []

def get_stock_for_offer(offer):
    # Current FBS warehouse-specific method. Search by seller article (offer_id).
    cursor=""
    all_items=[]
    for _ in range(20):
        body={"offer_id":[offer],"limit":1000,"cursor":cursor}
        data=ozon("/v2/product/info/stocks-by-warehouse/fbs",body)
        root=data.get("result",data)
        all_items.extend(extract_items(data))
        if not isinstance(root,dict): break
        nxt=root.get("cursor") or root.get("next_cursor") or ""
        has_more=root.get("has_next",root.get("has_more",False))
        if not has_more or not nxt or nxt==cursor: break
        cursor=nxt
    # Match exact article and exact warehouse-name criterion. No writes to Ozon.
    candidates=[]
    for item in all_items:
        oid=str(item.get("offer_id") or item.get("offerId") or "").strip()
        if oid and oid != offer: continue
        wh=str(item.get("warehouse_name") or item.get("warehouseName") or item.get("name") or "")
        if WAREHOUSE_MARK not in wh.casefold(): continue
        # Reject any name that explicitly signals Vzletnaya, even if Moscow appears too.
        if "взлет" in wh.casefold() or "взлёт" in wh.casefold(): continue
        candidates.append(item)
    if not candidates: return None, "Склад Москва не найден в ответе API"
    # If multiple Moscow rows for same offer, aggregate available stock.
    total=0
    for it in candidates:
        present=it.get("present",it.get("stock",it.get("quantity",0)))
        reserved=it.get("reserved",0)
        try: total += max(0,int(present or 0)-int(reserved or 0))
        except (ValueError,TypeError): pass
    return total, "OK · Москва (доступно)"

def main():
    read=gas({"action":"read_articles"})
    if not read.get("ok"): raise RuntimeError(read.get("error","Apps Script read failed"))
    articles=read.get("articles",[])
    print("Строк для проверки:",len(articles))
    rows=[]
    for n,item in enumerate(articles,1):
        offer=str(item["offer_id"]).strip()
        row=int(item["row"])
        try:
            stock,status=get_stock_for_offer(offer)
            rows.append({"row":row,"stock":stock,"status":status if stock is not None else "НЕ ОБНОВЛЕНО · "+status})
        except Exception as e:
            rows.append({"row":row,"stock":None,"status":"API ERROR: "+str(e)[:180]})
        if n%25==0: print(f"Обработано {n}/{len(articles)}")
        time.sleep(0.08)
    result=gas({"action":"write_stocks","rows":rows})
    if not result.get("ok"): raise RuntimeError(result.get("error","Apps Script write failed"))
    print("Готово. Записано остатков:",result.get("updated"),"Строк обработано:",result.get("processed"))
if __name__=="__main__":
    main()
