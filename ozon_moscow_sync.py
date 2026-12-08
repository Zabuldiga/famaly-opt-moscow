import os, json, time, urllib.request

GAS_URL=os.environ["GAS_WEB_APP_URL"].strip()
GAS_SECRET=os.environ["GAS_SHARED_SECRET"]
CLIENT_ID=os.environ["OZON_CLIENT_ID"]
API_KEY=os.environ["OZON_API_KEY"]
OZON="https://api-seller.ozon.ru"
WAREHOUSE_MARK="москва"

def gas(payload):
    payload["secret"]=GAS_SECRET
    req=urllib.request.Request(GAS_URL,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"},method="POST")
    with urllib.request.urlopen(req,timeout=90) as r: return json.loads(r.read().decode())

def ozon(path,payload):
    req=urllib.request.Request(OZON+path,data=json.dumps(payload).encode(),headers={"Client-Id":CLIENT_ID,"Api-Key":API_KEY,"Content-Type":"application/json"},method="POST")
    with urllib.request.urlopen(req,timeout=90) as r: return json.loads(r.read().decode())

def extract_items(resp):
    root=resp.get("result",resp)
    if isinstance(root,list): return root
    if isinstance(root,dict):
        for k in ("items","stocks","rows","products"):
            if isinstance(root.get(k),list): return root[k]
    return []

def get_stock_for_offer(offer):
    cursor=""; all_items=[]
    for _ in range(20):
        data=ozon("/v2/product/info/stocks-by-warehouse/fbs",{"offer_id":[offer],"limit":1000,"cursor":cursor})
        root=data.get("result",data); all_items.extend(extract_items(data))
        if not isinstance(root,dict): break
        nxt=root.get("cursor") or root.get("next_cursor") or ""
        if not root.get("has_next",root.get("has_more",False)) or not nxt or nxt==cursor: break
        cursor=nxt
    candidates=[]
    for item in all_items:
        oid=str(item.get("offer_id") or item.get("offerId") or "").strip()
        if oid and oid!=offer: continue
        wh=str(item.get("warehouse_name") or item.get("warehouseName") or item.get("name") or "")
        if WAREHOUSE_MARK not in wh.casefold() or "взлет" in wh.casefold() or "взлёт" in wh.casefold(): continue
        candidates.append(item)
    if not candidates: return None,"Москва не найдена в ответе API"
    total=0
    for it in candidates:
        try: total+=max(0,int(it.get("present",it.get("stock",it.get("quantity",0))) or 0)-int(it.get("reserved",0) or 0))
        except (ValueError,TypeError): pass
    return total,"OK · Москва"

def main():
    read=gas({"action":"read_articles"})
    if not read.get("ok"): raise RuntimeError(read.get("error","Apps Script read failed"))
    articles=read.get("articles",[])
    print("Артикулов в обоих блоках:",len(articles))
    rows=[]
    for n,item in enumerate(articles,1):
        try:
            stock,status=get_stock_for_offer(str(item["offer_id"]).strip())
            rows.append({"row":int(item["row"]),"stock_col":int(item["stock_col"]),"status_col":item.get("status_col"),"stock":stock,"status":status if stock is not None else "НЕ ОБНОВЛЕНО · "+status})
        except Exception as e:
            rows.append({"row":int(item["row"]),"stock_col":int(item["stock_col"]),"status_col":item.get("status_col"),"stock":None,"status":"API ERROR: "+str(e)[:180]})
        if n%25==0: print(f"Обработано {n}/{len(articles)}")
        time.sleep(0.08)
    result=gas({"action":"write_stocks","rows":rows})
    if not result.get("ok"): raise RuntimeError(result.get("error","Apps Script write failed"))
    print("Завершено. Обновлено ячеек остатков:",result.get("updated"),"строк:",result.get("processed"))
if __name__=="__main__": main()
