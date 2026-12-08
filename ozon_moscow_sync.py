import os, json, time, urllib.request, urllib.error

GAS_URL=os.environ["GAS_WEB_APP_URL"].strip()
GAS_SECRET=os.environ["GAS_SHARED_SECRET"]
CLIENT_ID=os.environ["OZON_CLIENT_ID"]
API_KEY=os.environ["OZON_API_KEY"]
OZON="https://api-seller.ozon.ru"
CATALOG_ENDPOINT="/v3/product/info/list"
WAREHOUSES_ENDPOINT="/v2/warehouse/list"
STOCKS_ENDPOINT="/v2/product/info/stocks-by-warehouse/fbs"
BATCH_SIZE=100
PAGE_LIMIT=1000

def gas(payload):
    payload["secret"]=GAS_SECRET
    req=urllib.request.Request(GAS_URL,data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"},method="POST")
    with urllib.request.urlopen(req,timeout=90) as r:
        return json.loads(r.read().decode())

def ozon(path,payload):
    req=urllib.request.Request(OZON+path,data=json.dumps(payload).encode(),headers={"Client-Id":CLIENT_ID,"Api-Key":API_KEY,"Content-Type":"application/json"},method="POST")
    try:
        with urllib.request.urlopen(req,timeout=60) as r:
            return json.loads(r.read().decode())
    except urllib.error.HTTPError as e:
        body=e.read().decode("utf-8","replace")[:1200]
        raise RuntimeError(f"Ozon API {path}: HTTP {e.code}: {body}") from e

def response_root(data):
    return data.get("result",data) if isinstance(data,dict) else data

def extract_items(data):
    obj=response_root(data)
    if isinstance(obj,list): return obj,obj
    if isinstance(obj,dict):
        for key in ("items","stocks","products","rows","warehouse_stocks","warehouses"):
            if isinstance(obj.get(key),list): return obj[key],obj
        # tolerate one nested wrapper
        for val in obj.values():
            if isinstance(val,dict):
                for key in ("items","stocks","products","rows","warehouses"):
                    if isinstance(val.get(key),list): return val[key],val
    return [],obj

def normalize(v):
    return "" if v is None else str(v).strip()

def get_moscow_warehouse():
    data=ozon(WAREHOUSES_ENDPOINT,{})
    items,_=extract_items(data)
    matches=[]
    for w in items:
        name=normalize(w.get("name") or w.get("warehouse_name"))
        wid=w.get("warehouse_id") or w.get("id")
        if name.casefold()=="москва" and wid is not None:
            matches.append((str(wid),name))
    if len(matches)==1: return matches[0]
    names=", ".join(normalize(w.get("name") or w.get("warehouse_name")) for w in items)
    if len(matches)>1: raise RuntimeError("В Ozon найдено несколько складов с точным названием Москва; остановлено во избежание выбора не того склада.")
    raise RuntimeError("Склад с точным именем Москва не найден. Склады API: "+(names or "список пуст"))

def get_catalog(offers):
    # Ozon отдаёт архив отдельной выборкой visibility=ARCHIVED.
    # Проверяем оба состояния, аккумулируя найденные offer_id.
    wanted=set(o for o in offers if o)
    found=set()
    for visibility in ("ALL","ARCHIVED"):
        last_id=""
        seen=set()
        total=None
        for page in range(1000):
            payload={"filter":{"visibility":visibility},"limit":1000,"last_id":last_id}
            data=ozon("/v3/product/list",payload)
            items,obj=extract_items(data)
            if not isinstance(obj,dict) or not isinstance(items,list):
                raise RuntimeError(f"Ozon /v3/product/list ({visibility}) вернул неожиданный формат. Таблица не изменена.")
            if not items and page==0:
                # An empty archived subset is legitimate; an empty ALL subset is suspicious.
                if visibility=="ALL":
                    raise RuntimeError("Ozon /v3/product/list вернул пустой активный каталог. Синхронизация остановлена; таблица не изменена.")
                break
            page_offers=[]
            for it in items:
                offer=normalize(it.get("offer_id") or it.get("offerId"))
                if offer:
                    page_offers.append(offer)
                    if offer in wanted:
                        found.add(offer)
            if page==0:
                print(f"Диагностика {visibility}: первые offer_id: "+repr(page_offers[:12]))
            total=obj.get("total_items",total)
            next_id=normalize(obj.get("last_id"))
            print(f"Каталог Ozon [{visibility}]: страница {page+1}, получено {len(items)}, совпадений всего {len(found)}"+(f", товаров в выборке {total}" if total is not None else ""))
            if not items or not next_id or next_id==last_id or next_id in seen:
                break
            seen.add(next_id)
            last_id=next_id
        else:
            raise RuntimeError(f"Превышен лимит страниц каталога Ozon ({visibility}); таблица не изменена.")
    return found

def item_qty(item):
    for key in ("available","free_to_sell_amount","stock","quantity"):
        if item.get(key) is not None:
            try: return max(0,int(float(item[key])))
            except (TypeError,ValueError): pass
    if item.get("present") is not None:
        try: return max(0,int(float(item["present"]))-int(float(item.get("reserved") or 0)))
        except (TypeError,ValueError): pass
    return None

def get_moscow_stocks(offers,warehouse_id):
    stock_map={}
    unique=list(dict.fromkeys(o for o in offers if o))
    for i in range(0,len(unique),BATCH_SIZE):
        batch=unique[i:i+BATCH_SIZE]
        cursor=""
        seen=set()
        for page in range(1000):
            payload={"offer_id":batch,"limit":PAGE_LIMIT,"cursor":cursor}
            data=ozon(STOCKS_ENDPOINT,payload)
            items,meta=extract_items(data)
            if not items:
                obj=response_root(data)
                if isinstance(obj,dict) and obj:
                    raise RuntimeError("Не распознан ответ API остатков. Таблица не изменена.")
                break
            for it in items:
                offer=normalize(it.get("offer_id") or it.get("offerId"))
                if not offer: continue
                nested=it.get("stocks")
                candidates=nested if isinstance(nested,list) and nested else [it]
                for st in candidates:
                    if not isinstance(st,dict): continue
                    wid=st.get("warehouse_id") or st.get("warehouseId")
                    wname=normalize(st.get("warehouse_name") or st.get("name")).casefold()
                    # Exact Moscow warehouse ID; name fallback only when API omitted ID.
                    if (wid is not None and str(wid)==str(warehouse_id)) or (wid is None and wname=="москва"):
                        q=item_qty(st)
                        if q is not None: stock_map[offer]=stock_map.get(offer,0)+q
            obj=response_root(data)
            next_cursor=normalize(obj.get("cursor") or obj.get("next_cursor")) if isinstance(obj,dict) else ""
            has_next=obj.get("has_next") if isinstance(obj,dict) else None
            if not next_cursor or next_cursor==cursor or next_cursor in seen or has_next is False: break
            seen.add(next_cursor); cursor=next_cursor
        print(f"Остатки Москва: обработано {min(i+len(batch),len(unique))}/{len(unique)} артикулов")
    return stock_map

def main():
    read=gas({"action":"read_articles"})
    if not read.get("ok"): raise RuntimeError(read.get("error","Apps Script read failed"))
    articles=read.get("articles",[])
    if read.get("diagnostic"): print("Диагностика листа: "+json.dumps(read["diagnostic"],ensure_ascii=False))
    offers=list(dict.fromkeys(normalize(x.get("offer_id")) for x in articles if normalize(x.get("offer_id"))))
    print(f"Артикулов в таблице: {len(articles)}; уникальных: {len(offers)}")
    warehouse_id,warehouse_name=get_moscow_warehouse()
    print(f"Точный склад выбран: {warehouse_name}, ID {warehouse_id}. Склад Взлётная не используется.")
    catalog=get_catalog(offers)
    absent=set(offers)-catalog
    print(f"Подтверждено в каталоге Ozon: {len(catalog)}; отсутствует: {len(absent)}")
    # Fail closed: an empty catalog result for a populated sheet is almost certainly
    # an API/query mismatch. Never mark every SKU absent or modify the spreadsheet.
    if offers and not catalog:
        raise RuntimeError("Каталог Ozon вернул 0 товаров при наличии артикула в таблице. Синхронизация остановлена: Google Sheet не изменена, чтобы не записать ложные статусы НЕ НАЙДЕН.")
    stock_map=get_moscow_stocks(sorted(catalog),warehouse_id) if catalog else {}
    rows=[]
    for item in articles:
        offer=normalize(item.get("offer_id"))
        is_absent=offer not in catalog
        # Not found in catalog: status only, preserve old stock cell. Confirmed catalog item
        # with no Moscow stock row is a real zero and is written as 0.
        stock=None if is_absent else int(stock_map.get(offer,0))
        rows.append({"row":int(item["row"]),"stock_col":int(item["stock_col"]),
                     "status_col":item.get("status_col"),"stock":stock,
                     "status":"НЕ НАЙДЕН В OZON" if is_absent else ""})
    result=gas({"action":"write_stocks","rows":rows})
    if not result.get("ok"): raise RuntimeError(result.get("error","Apps Script write failed"))
    print(f"Готово: обновлено остатков {result.get('updated')}; отмечено отсутствующих {result.get('not_found')}; строк обработано {result.get('processed')}.")

if __name__=="__main__":
    main()
