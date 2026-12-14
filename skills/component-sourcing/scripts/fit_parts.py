"""按物理位号合并需求。接收 compare_supply 的离线商品与库存快照，不代购。"""
from collections import defaultdict
import json
import math
import re
import time

from compare_supply import inspect, passive_rating, positive, quantity_parser, stated, link

POOL="SZLCSC_domestic_retail"
PACKAGES={"SOIC14":["SOIC-14"],"SOIC8":["SOIC-8"],"SOT23_5":["SOT-23-5","SOT-23-5L"]}


def physical_fit(item, part):
    """软偏好不得弥补额定值、脚距、身份或包装尺寸的硬缺口。"""
    kind=item["kind"]
    key=item["package"]
    limits=item.get("min_rating",{})
    if not isinstance(limits,dict) or set(limits)-{"watts","rated_v","max_ppm"}:
        raise ValueError("min_rating 只支持 watts、rated_v、max_ppm")
    if item.get("mpn") and item["mpn"]!=part.get("mpn"):
        return "与原厂模型或锁定 MPN 不一致"
    hints=item.get("choices",[])
    if hints and (not isinstance(hints,list) or part.get("lcsc_code") not in hints):
        return "不在批准的选料集合"
    package=part.get("package")
    fields=part.get("parameters") or {}
    if kind in ("R","C","L"):
        expected=key[1:] if key.startswith(kind) else key
        if package!=expected:
            return "封装不同"
        raw=fields.get({"R":"阻值","C":"容值","L":"电感值"}[kind]) or ""
        function=quantity_parser()
        value=function(raw)
        if (not value or value[0]!=({"R":"Ω","C":"F","L":"H"}[kind],None)
                or not math.isclose(float(value[1]),item["value"],rel_tol=1e-9,abs_tol=0)):
            return "标称值或量纲不同"
        tol=function(fields.get("精度") or "")
        if item.get("tolerance") is not None:
            if not tol or tol[0]!=("%","±") or not 0<=float(tol[1])<=item["tolerance"]*100+1e-9:
                return "初始精度未知或超出分配"
        ratings=passive_rating(part) or {}
        if kind=="C":
            rated=function(fields.get("额定电压") or "")
            if rated and rated[0]==("V",None):
                ratings["rated_v"]=float(rated[1])
        for name,limit in limits.items():
            if type(limit) not in (float,int) or not math.isfinite(limit) or limit<=0:
                raise ValueError("额定值限制必须为有限正数")
            actual=ratings.get({"max_ppm":"ppm"}.get(name,name))
            if actual is None or (float(actual)>limit if name=="max_ppm" else float(actual)<limit):
                return f"{name} 未知或不满足"
    elif kind=="PORT" and key==f"HDR{len(item['pins'])}":
        n=len(item["pins"])
        if (fields.get("插针结构")!=f"1x{n}P" or fields.get("总PIN位数")!=f"{n}P"
                or fields.get("间距")!="2.54mm" or fields.get("排数")!="单排"
                or fields.get("安装方式")!="直插" or package!="插件,P=2.54mm"):
            return "排针端接方式、针距或针数不符"
    elif not item.get("mpn"):
        return "有源件或特殊端子需先绑定原厂型号与脚位"
    elif key in PACKAGES and package not in PACKAGES[key]:
        return "锁定封装与商品封装不符"
    elif key not in PACKAGES and package!=key and not (hints and item.get("source")):
        return "封装键不同，需显式锁定物料并给出原厂脚位依据"
    if limits and kind not in ("R","C","L"):
        return "特殊件的额定条件需回原厂规格验证"
    return None


def grouped(parts):
    groups=defaultdict(list)
    for ref,item in parts.items():
        key={k:item.get(k) for k in ("kind","package","value","mpn","tolerance","min_rating","choices")}
        key["pins"]=len(item["pins"])
        groups[json.dumps(key,sort_keys=True)].append(ref)
    return sorted(groups.values(),key=lambda refs:-len(refs))


def fit(graph, catalog, policy, now=None):
    if not isinstance(policy,dict) or set(policy)-{"boards","max_age_hours","preferred_brands","pool"}:
        raise ValueError("stock 只接受 boards、max_age_hours、preferred_brands、pool")
    qty=policy.get("boards",1)
    ttl=policy.get("max_age_hours",4)
    brands=policy.get("preferred_brands",[])
    if (not positive(qty) or type(ttl) not in (float,int) or not 0<ttl<=168 or
            not isinstance(brands,list) or not all(stated(x) for x in brands)):
        raise ValueError("需要正整数套数、至多 168 小时的有效期和精确品牌列表")
    pool=policy.get("pool",POOL)
    if not isinstance(catalog,list) or len(catalog)>10000:
        raise ValueError("catalog 应为商品/库存快照数组，超过一万条先按规格缩小候选")
    clock=time.time() if now is None else now
    seen=set()
    for row in catalog:
        if not isinstance(row,dict) or not isinstance(row.get("part"),dict):
            raise ValueError("每个候选必须含 part 和独立的 stock_receipt")
        card=row["part"]
        code=card.get("lcsc_code") if pool==POOL else card.get("mpn")
        if not stated(code) or code in seen:
            raise ValueError("库存池存在重复或空货号，需先按同一时点消歧")
        seen.add(code)
    used=defaultdict(int)
    records=[]
    for refs in grouped(graph["parts"]):
        item=graph["parts"][refs[0]]
        available=[]
        rejected=[]
        for row in catalog:
            part=row["part"]
            mismatch=physical_fit(item,part)
            if mismatch:
                if item.get("mpn")==part.get("mpn") or part.get("lcsc_code") in item.get("choices",[]):
                    rejected.append([part.get("lcsc_code"),mismatch])
                continue
            code=part["lcsc_code"] if pool==POOL else part["mpn"]
            total=used.get(code,0)+len(refs)*qty
            result=inspect(row,total,clock,ttl*3600,pool)
            if result["conflicts"] or result["inventory_state"] in ("short","unavailable"):
                rejected.append([code,result["conflicts"] or [f"本池可售 {result['stock']} 件，累计需求 {total} 件"]])
                continue
            receipt=row.get("stock_receipt") or {}
            when=result["checked_unix"]
            fresh=bool(positive(when) and 0<=clock-when<=ttl*3600
                       and (receipt.get("data_freshness") or {}).get("stale_fallback") is False)
            channel_ok=bool(fresh and link(result.get("product_url"))
                and result["product_url"]==part.get("product_url") and receipt.get("source")==part.get("source")
                and result["inventory_pool"]==pool and receipt.get("mpn")==part.get("mpn")
                and stated(part.get("brand")) and stated(part.get("mpn")) and stated(part.get("package")))
            if pool==POOL:
                channel_ok=bool(channel_ok and re.fullmatch(r"C[1-9]\d*",code)
                    and receipt.get("lcsc_code")==code and receipt.get("source")=="szlcsc.com"
                    and re.fullmatch(r"https://item\.szlcsc\.com/\d+\.html",result["product_url"])
                    and receipt.get("procurement",{}).get("source")=="public_product_page")
            current=bool(channel_ok and result["stock"] is not None and result["stock"]>=total
                         and receipt.get("in_stock") is True and not any("请刷新" in g for g in result["gaps"]))
            rank=(not current,result["status"]!="comparable",not result["domestic_preference"],
                  brands.index(result["brand"]) if result["brand"] in brands else len(brands),
                  len(result["gaps"]),-int(result["stock"] or 0),code)
            available.append((rank,code,result,current))
        record={"refs":refs,"units":len(refs)*qty,"identity":item["display"],"footprint":item["package"],
                "rejected":rejected,"selection":None,"state":"missing"}
        if available:
            available.sort()
            _,code,result,current=available[0]
            record["other_matches"]=[v[1] for v in available[1:]]
            record["selection"]=result
            record["state"]="observed" if current else "unconfirmed"
            used[code]+=record["units"]
            for ref in refs:
                graph["parts"][ref]["sourcing"]={k:result[k] for k in
                    ("mpn","lcsc_code","package","brand","product_url","checked_unix","inventory_pool")}
        records.append(record)
    return {"groups":records,"boards":qty,"totals":dict(used),"inventory_pool":pool,
            "missing_refs":[ref for row in records if row["state"]=="missing" for ref in row["refs"]],
            "all_observed":all(row["state"]=="observed" for row in records),
            "purchase_authorized":False,
            "note":"仅用于工程样件比较。现货按同一池累计，步长、资格、有效容值及厂商边界另证。"}


def selection_rows(graph,catalog):
    """Reuse the AD renderer's validation. No classification or brand guess from the MPN."""
    import render_ad_selection as render
    index={row["part"].get("lcsc_code"):row["part"] for row in catalog}
    groups=defaultdict(list)
    for ref,item in graph["parts"].items():
        groups[item.get("sourcing",{}).get("lcsc_code")].append(ref)
    rows=[]
    gaps=[]
    for code,refs in groups.items():
        if not code:
            gaps.append({"refs":refs,"reason":"尚未绑定准确渠道号"})
            continue
        part=index[code]
        identity={key:part[key] for key in ("lcsc_code","package","mpn","brand","product_url")}
        if any(any(graph["parts"][ref]["sourcing"].get(k)!=v for k,v in identity.items()) for ref in refs):
            raise ValueError("选型字段和设计图出现漂移 "+code)
        kind=graph["parts"][refs[0]]["kind"]
        fields=part["parameters"]
        title=part.get("category") or ""
        if title=="贴片电容(MLCC)" and kind=="C":
            title="贴片电容"
        entry={"designator":", ".join(refs),"purpose":"、".join(dict.fromkeys(
            graph["parts"][ref].get("purpose") or graph["parts"][ref].get("block") or "实验接口" for ref in refs))}
        source={**identity,"component_type":title}
        entry.update(component_type=title,source=source)
        try:
            if kind in ("R","C") and title in render.PASSIVE_KINDS:
                cap=kind=="C"
                source["specs"]={"name":title,"value":fields["容值" if cap else "阻值"],
                    "voltage" if cap else "power":fields["额定电压" if cap else "功率"],
                    "tolerance":fields["精度"],"grade":fields["温度系数" if cap else "电阻类型"],
                    "extra":[] if cap else [fields[k] for k in ("工作电压","温度系数") if fields.get(k)]}
            else:
                if title=="排针":
                    spec=fields["插针结构"]+" "+fields["间距"]
                    critical=("触头材质","触头镀层","安装方式","额定电流","配合针长度")
                elif title=="运算放大器":
                    spec=fields["放大器数"]+" 通道 "+fields["轨到轨"]
                    critical=("单电源电压","增益带宽积(GBW)","压摆率(SR)")
                elif title=="逻辑门" and kind=="IC":
                    spec=fields["系列"]+" "+fields["逻辑类型"]+" "+fields["门电路数量"]+" 门，每门 "+fields["每门输入数量"]+" 输入"
                    critical=("工作电压","工作温度","传播延迟(tpd)")
                elif title=="反相器":
                    spec=fields["通道数"]+" 路 "+fields["输入类型"]+" "+fields["输出类型"]
                    critical=("工作电压","灌电流(IOL)","拉电流(IOH)")
                else:
                    raise ValueError("特殊器件应按原厂资料补分类专用参数或配对件，未自动套用")
                parameters=" ".join(k+" "+fields[k] for k in critical)
                entry.update(ad_comment=identity["mpn"],lcsc_code=code,product_url=identity["product_url"],
                             package=identity["package"],
                             specific_fields={k:v for k,v in identity.items() if k!="product_url"}|
                               {"name":title,"specification":spec,"important_parameters":parameters})
            row=render.SelectionRow.from_dict(entry)
            if any(bad in row.specific_description for bad in ("?","\ufffd","待核实")):
                raise ValueError("字段存在未核文本")
            rows.append(row)
        except (KeyError,ValueError,TypeError) as exc:
            gaps.append({"refs":refs,"reason":str(exc)})
    return rows,gaps


def render_selection(directory,graph,catalog):
    import render_ad_selection as render
    from dataclasses import asdict
    rows,gaps=selection_rows(graph,catalog)
    report={"schema":"ad-fields-candidate-v1","graph_sha256":graph["snapshot"],"gaps":gaps,
            "rows":[asdict(row) for row in rows],"scope":"来源字段与设计身份核对。正式建库另核原厂图、配对件和中文双表示。"}
    if rows:
        columns,values=render.table_values(rows)
        page=render.render_html(columns,values,draft=False)
        with (directory/"ad-fields.html").open("xb") as dest:
            dest.write(page)
    return report
