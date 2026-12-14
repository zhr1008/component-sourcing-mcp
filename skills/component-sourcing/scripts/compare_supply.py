"""候选级采购复核。读取已取得的渠道快照，不采购、不签核、不联网。"""
import argparse
import datetime as dt
import hashlib
import importlib.util
from functools import lru_cache
import json
from pathlib import Path
import re
from urllib.parse import urlparse

MISSING = {"", "-", "?", "unknown", "tbd", "待证", "待核实", "未核对", "暂无", "无"}


def stated(x):
    return isinstance(x,str) and x.strip().casefold() not in MISSING


def positive(x):
    return type(x) is int and x>0


def link(s):
    return stated(s) and urlparse(s).scheme in ("http","https") and bool(urlparse(s).hostname)


@lru_cache(maxsize=1)
def quantity_parser():
    # 直接调用、按路径加载与测试使用相同的同目录解析器，不从当前工程搜索同名脚本。
    path=Path(__file__).resolve().with_name("query_passive_index.py")
    spec=importlib.util.spec_from_file_location("supply_passive_index",path)
    module=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.quantity


def passive_rating(part):
    """返回可复算的原始量纲。无单位、无符号公差及不明参数保留待核。"""
    fields = part.get("parameters")
    if not isinstance(fields, dict) or not set(fields).intersection({"阻值","电阻值"}):
        return None
    # 本入口的 CLI 与离线标准库使用同一单位解析逻辑。
    quantity=quantity_parser()
    result = {}
    for names, tag, unit, bilateral in [
            (("阻值","电阻值"), "ohm", "Ω", False),
            (("精度","阻值精度"), "tol", "%", True),
            (("温度系数","阻值温度系数"), "ppm", "ppm/°C", True),
            (("功率","额定功率"), "watts", "W", False),
            (("工作电压",), "rated_v", "V", False)]:
        matches = [fields[n] for n in names if n in fields]
        parsed = [quantity(x.strip()) if isinstance(x,str) else None for x in matches]
        if parsed and all(x and x[0][0]==unit and bool(x[0][1])==bilateral for x in parsed):
            values = {v[1] for v in parsed}
            if len(values)==1 and 0<=parsed[0][1]<=10**12 and (tag not in ("ohm","watts","rated_v") or parsed[0][1]>0):
                result[tag]=str(parsed[0][1])
    return result


def inspect(row, qty, now, ttl, pool):
    part = row.get("part") or {}
    stock = row.get("stock_receipt") or {}
    identity = {k:part.get(k) for k in ("mpn","brand","package","lcsc_code")}
    needs, conflicts = [], []
    def check(ok, reason):
        if not ok:
            needs.append(reason)
    check(all(stated(identity[k]) for k in ("mpn","brand","package")), "完整型号、渠道原样品牌与封装")
    check(stated(row.get("manufacturer")) and link(row.get("brand_source")), "制造商主体与品牌依据")
    for field in ("manufacturer","brand_verified"):
        if not stated(row.get(field)) or not isinstance(row.get(field),str):
            needs.append("身份待核 "+field)
    evidence = row.get("engineering") or {}
    for name in ("electrical","fit","qualification","lifecycle"):
        item = evidence.get(name) or {}
        if item.get("status")=="fail":
            conflicts.append(name)
        else:
            check(item.get("status")=="verified" and stated(item.get("source")),name)
    if evidence:
        for key in ("mpn","brand","package"):
            if not stated(evidence.get(key)):
                needs.append("适用性证据缺 "+key)
            elif evidence[key]!=identity[key]:
                conflicts.append("适用性与型号身份冲突 "+key)
    if not stated(stock.get("mpn")):
        needs.append("查库存的完整型号")
    elif stock["mpn"]!=identity["mpn"]:
        conflicts.append("库存与型号不一致")
    freshness = stock.get("data_freshness") or {}
    when = freshness.get("oldest_fetched_at_unix")
    # 仅比较明确属于同一渠道、同一库存池的两次观察。零售量不与 total_stock 比较。
    part_fresh=part.get("data_freshness") or {}
    part_proc=part.get("procurement") or {}
    part_pool=part.get("inventory_pool")
    same_pool=part_pool==pool or (
        not part_pool and pool=="SZLCSC_domestic_retail" and part.get("source")=="szlcsc.com"
        and part_proc.get("source")=="public_product_page")
    if same_pool and part.get("source")==stock.get("source") and stock.get("inventory_pool")==pool:
        observed=part_fresh.get("oldest_fetched_at_unix")
        disagree=[key for key in ("stock","in_stock","min_order_qty","order_multiple")
                  if part.get(key) is not None and stock.get(key) is not None
                  and (type(part[key])!=type(stock[key]) or part[key]!=stock[key])]
        if disagree:
            if positive(when) and observed==when:
                conflicts.append("同一时点商品页与库存回执矛盾 "+"、".join(disagree))
            else:
                needs.append("不同时点的商品页与库存回执不同，请刷新 "+"、".join(disagree))
    check(positive(when) and 0<=now-when<=ttl, "缺查询时间、时间在未来或库存需刷新")
    check(freshness.get("stale_fallback") is False,"需无过期回退的查询")
    proc = stock.get("procurement") or {}
    product_url = proc.get("product_url")
    check(link(product_url) and product_url==part.get("product_url"), "同一商品的在售链接")
    check(stated(stock.get("source")), "销售渠道")
    check(stock.get("inventory_pool")==pool, "匹配的同一库存池")
    if pool == "SZLCSC_domestic_retail":
        for field in ("brand","package"):
            if stated(stock.get(field)) and stock[field]!=identity[field]:
                conflicts.append("渠道回执身份冲突 "+field)
        for record in (part,stock,proc):
            if record.get("product_id") is not None and str(record["product_id"])!=str(product_url or "").rsplit("/",1)[-1].split(".")[0]:
                conflicts.append("商品 ID 与在售链接不一致")
        code = identity["lcsc_code"]
        check(bool(re.fullmatch(r"C[1-9]\d*",code or "")), "准确 C 编号")
        if code and stock.get("lcsc_code") and code!=stock["lcsc_code"]:
            conflicts.append("渠道物料编号冲突")
        check(stock.get("lcsc_code")==code and bool(code), "查库存的 C 编号")
        check(stock.get("source")=="szlcsc.com" and proc.get("source")=="public_product_page"
              and bool(re.fullmatch(r"https://item\.szlcsc\.com/\d+\.html",product_url or "")), "国内立创商品页")
    else:
        check(stock.get("brand")==identity["brand"] and stock.get("package")==identity["package"],
              "其他渠道的品牌和封装匹配")
    moq=stock.get("min_order_qty")
    multiple=stock.get("order_multiple")
    check(positive(moq),"起订量")
    check(positive(multiple),"购买步长")
    required=max(qty,moq) if positive(moq) else qty
    if positive(multiple):
        required=((required+multiple-1)//multiple)*multiple
    count=stock.get("stock")
    if type(count) is int and count>=0:
        check(count>=required,"该渠道现货不足")
    else:
        count=None
        needs.append("当前可售现货数量")
    if stock.get("in_stock") is False:
        needs.append("该通道标为无货")
    if (count is not None and isinstance(stock.get("in_stock"),bool)
            and bool(count) != stock["in_stock"]):
        conflicts.append("可售件数和现货标记冲突")
    if stock.get("manufacturer") and row.get("manufacturer") and stock["manufacturer"]!=row["manufacturer"]:
        conflicts.append("渠道制造商与原厂主体不符")
    if row.get("domestic_brand") is True and row.get("brand_verified")!=identity["brand"]:
        needs.append("国产品牌主体未对齐")
    if "allowed" in row and type(row["allowed"]) is not bool:
        needs.append("品牌或渠道白名单状态需为布尔值")
    domestically_branded=(row.get("domestic_brand") is True and link(row.get("brand_source"))
                          and stated(row.get("manufacturer")) and row.get("brand_verified")==identity["brand"]
                          and stated(identity["brand"]))
    if stated(row.get("brand_verified")) and row["brand_verified"]!=identity["brand"]:
        conflicts.append("品牌主体与商品页冲突")
    check(row.get("brand_verified")==identity["brand"] and stated(row.get("brand_verified")), "已核对的品牌")
    if row.get("allowed") is False:
        conflicts.append("项目禁用品牌或渠道")
    preferred=domestically_branded and not needs and not conflicts
    return {**identity,"manufacturer":row.get("manufacturer"),"brand_source":row.get("brand_source"),
            "card_parameters":passive_rating(part),
            "inventory_state":("unknown" if count is None else "unavailable" if count==0
                               else "short" if count<required else "lot_unverified" if not positive(multiple)
                               or not positive(moq) else "quantity_covered"),
            "channel":stock.get("source"),"inventory_pool":stock.get("inventory_pool"),"product_url":product_url,
            "stock":count,"checked_unix":when,"moq":moq,"multiple":multiple,
            "required_quantity":required if positive(moq) and positive(multiple) else None,
            "status":"conflict" if conflicts else "pending" if needs else "comparable",
            "domestic_preference":preferred,"conflicts":conflicts,"gaps":needs}


def compare(request, now=None):
    qty,ttl=request.get("quantity"),request.get("max_age_hours")
    pool=request.get("inventory_pool")
    items=request.get("candidates")
    if (not positive(qty) or not positive(ttl) or not stated(pool) or not isinstance(items,list) or not items):
        raise ValueError("需同一功能位、需求量、库存池、时效小时数和非空候选")
    now=now if now is not None else int(dt.datetime.now(dt.timezone.utc).timestamp())
    rows=[inspect(x,qty,now,ttl*3600,pool) for x in items]
    by_code={}
    by_receipt={}
    by_page={}
    by_rating={}
    for row in rows:
        for field,quantity in (row["card_parameters"] or {}).items():
            if row["lcsc_code"]:
                by_rating.setdefault((row["lcsc_code"],field),set()).add(float(quantity))
        if row["product_url"]:
            key=(row["product_url"],row["channel"],row["inventory_pool"],row["checked_unix"])
            by_receipt.setdefault(key,set()).add((row["stock"],row["moq"],row["multiple"]))
        if row["product_url"] and pool=="SZLCSC_domestic_retail":
            by_page.setdefault(row["product_url"],set()).add(tuple(row[k] for k in ("lcsc_code","mpn","brand","package","manufacturer")))
        if row["lcsc_code"]:
            by_code.setdefault(row["lcsc_code"],set()).add((row["mpn"],row["brand"],row["package"],row["manufacturer"],row["product_url"]))
    for row in rows:
        key=(row["product_url"],row["channel"],row["inventory_pool"],row["checked_unix"])
        if any(len(by_rating.get((row["lcsc_code"],field),()))>1 for field in (row["card_parameters"] or {})):
            row["conflicts"].append("同一渠道编码的电气参数冲突")
            row.update(status="conflict",domestic_preference=False)
        if len(by_receipt.get(key,()))>1:
            row["conflicts"].append("同一时点同一库存池的件数或采购条件互相矛盾")
            row.update(status="conflict",domestic_preference=False)
        if len(by_page.get(row["product_url"],()))>1:
            row["conflicts"].append("同一国内商品页对应多个身份")
            row.update(status="conflict",domestic_preference=False)
        if len(by_code.get(row["lcsc_code"],()))>1:
            row["conflicts"].append("同一渠道编码对应多个身份")
            row.update(status="conflict",domestic_preference=False)
    rows.sort(key=lambda x:({"comparable":0,"pending":1,"conflict":2}[x["status"]],
                            not x["domestic_preference"],
                            x["brand"]!="FH(风华)" if x["domestic_preference"] and x["card_parameters"] else False))
    return {"schema":"supply-screen-v1","as_of_unix":now,"requested":qty,"max_age_hours":ttl,"results":rows,
            "input_sha256":hashlib.sha256(json.dumps(request,ensure_ascii=False,allow_nan=False,
                                                     sort_keys=True,separators=(",",":")).encode()).hexdigest(),
            "scope":"各候选独立核对。国产指已核品牌主体，不推断晶圆或封测地。不汇总库存，不认定锁货、价格、正式替代或审批。"}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input",type=Path)
    args=parser.parse_args()
    try:
        result=compare(json.loads(args.input.read_text(encoding="utf-8-sig")))
    except (OSError,ValueError,KeyError,TypeError,AttributeError,ArithmeticError) as exc:
        parser.exit(2,str(exc)+"\n")
    print(json.dumps(result,ensure_ascii=False,indent=2))
    return 0 if any(row["status"]=="comparable" for row in result["results"]) else (
        2 if any(row["status"]=="pending" for row in result["results"]) else 1)


if __name__=="__main__":
    raise SystemExit(main())
