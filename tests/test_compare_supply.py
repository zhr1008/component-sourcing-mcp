from pathlib import Path
import json
import subprocess
import sys
from copy import deepcopy
import importlib.util

ENTRY=Path(__file__).resolve().parents[1]/"skills/component-sourcing/scripts/compare_supply.py"
spec=importlib.util.spec_from_file_location("supply_case",ENTRY)
supply=importlib.util.module_from_spec(spec)
spec.loader.exec_module(supply)
NOW=1800000000


def row(domestic=True):
    url="https://item.szlcsc.com/123456.html"
    ident={"mpn":"D-100X","package":"0603","brand":"示例牌"}
    engineering=dict(ident,**{key:{"status":"verified","source":"sample datasheet p.3"} for key in
             ("electrical","fit","qualification","lifecycle")})
    return {"manufacturer":"示例厂","domestic_brand":domestic,"brand_verified":"示例牌",
            "brand_source":"https://example.org/identity","engineering":engineering,
            "part":dict(ident,lcsc_code="C123456",product_url=url),
            "stock_receipt":{"lcsc_code":"C123456","mpn":ident["mpn"],"source":"szlcsc.com",
            "inventory_pool":"SZLCSC_domestic_retail","stock":100,"total_stock":10000,
            "min_order_qty":10,"order_multiple":10,"in_stock":True,
            "data_freshness":{"oldest_fetched_at_unix":NOW-20,"stale_fallback":False},
            "procurement":{"source":"public_product_page","product_url":url}}}


def compare(*rows):
    return supply.compare({"quantity":91,"inventory_pool":"SZLCSC_domestic_retail","max_age_hours":24,
                           "candidates":list(rows)},now=NOW)["results"]


def test_domestic_is_only_a_soft_preference():
    a,b=row(False),row()
    a["manufacturer"]="示例厂乙"
    a["part"].update(brand="示例品牌乙",lcsc_code="C123457")
    a["brand_verified"]=a["engineering"]["brand"]="示例品牌乙"
    a["stock_receipt"]["lcsc_code"]="C123457"
    a["part"]["product_url"]=a["stock_receipt"]["procurement"]["product_url"]="https://item.szlcsc.com/123457.html"
    result=compare(a,b)
    assert result[0]["domestic_preference"] and result[0]["required_quantity"]==100
    b["engineering"]["fit"]["status"]="fail"
    assert compare(a,b)[0]["manufacturer"]=="示例厂乙"
    assert compare(b)[0]["status"]=="conflict"


def test_pool_quantity_time_and_channel_are_not_interchangeable():
    for key,val in [("stock",99),("stock",None),("stock",False),("inventory_pool","JLCPCB"),
                    ("order_multiple",None),("source","unknown"),("min_order_qty",101)]:
        a=row()
        a["stock_receipt"][key]=val
        assert compare(a)[0]["status"]=="pending"
    for dt in (-3600*25,1):
        a=row()
        a["stock_receipt"]["data_freshness"]["oldest_fetched_at_unix"]=NOW+dt
        assert compare(a)[0]["status"]=="pending"
    a=row()
    a["stock_receipt"]["procurement"]["product_url"]="https://example.org/"
    assert compare(a)[0]["status"]=="pending"


def test_identity_conflict_and_unconfirmed_brand_never_win():
    a=row()
    a["brand_verified"]="另一品牌"
    assert compare(a)[0]["status"]=="conflict"
    for key in ("brand_verified","brand_source","engineering","manufacturer"):
        a=row()
        del a[key]
        assert compare(a)[0]["status"]=="pending"
    b=row()
    b["part"]["mpn"]="D-100Y"
    assert all(r["status"]=="conflict" for r in compare(row(),b))
    a=row()
    a["domestic_brand"]="true"
    assert not compare(a)[0]["domestic_preference"]


def test_cli_indeterminate_when_step_unknown(tmp_path):
    a=row()
    a["stock_receipt"]["order_multiple"]=None
    p=tmp_path/"同一需求.json"
    p.write_text(json.dumps(dict(quantity=1,inventory_pool="SZLCSC_domestic_retail",max_age_hours=24,
                                 candidates=[a]),ensure_ascii=False),encoding="utf-8")
    resp=subprocess.run([sys.executable,"-B","-X","utf8",str(ENTRY),str(p)],
                         capture_output=True,encoding="utf8",check=False)
    assert resp.returncode==2 and "购买步长" in json.loads(resp.stdout)["results"][0]["gaps"]


def test_page_and_receipt_cannot_disagree_with_channel_identity():
    other=row()
    other["part"]["lcsc_code"]=other["stock_receipt"]["lcsc_code"]="C123459"
    other["part"]["mpn"]=other["stock_receipt"]["mpn"]=other["engineering"]["mpn"]="D-OTHER"
    assert all(r["status"]=="conflict" and not r["domestic_preference"] for r in compare(row(),other))
    for key,val in [("brand","另一家"),("package","1206"),("product_id",123457)]:
        c=row()
        c["stock_receipt"][key]=val
        assert compare(c)[0]["status"]=="conflict"


def populated():
    sample=row()
    sample["part"]["parameters"]={"阻值":"1.15kΩ","精度":"±1%","温度系数":"±100ppm/℃",
                                  "工作电压":"75V","额定功率":"100mW"}
    return sample


def test_resistor_units_do_not_make_alias_or_guarantee_assumptions():
    c=populated()
    got=compare(c)[0]
    assert got["status"]=="comparable" and float(got["card_parameters"]["ohm"])==1150
    assert float(got["card_parameters"]["watts"])==.1 and float(got["card_parameters"]["ppm"])==100
    c["part"]["parameters"].update({"电阻值":"1.2kΩ","温度系数":"100ppm/℃","精度":"1%"})
    assert set(compare(c)[0]["card_parameters"])=={"rated_v","watts"}


def test_same_snapshot_rejects_disagreement_before_domestic_ranking():
    for key,value in [("manufacturer","other"),("in_stock",False),("stock",200),("min_order_qty",2)]:
        c=populated()
        c["stock_receipt"][key]=value
        results=compare(populated(),c)
        assert any(x["status"]=="conflict" for x in results)
        assert all(not x["domestic_preference"] for x in results if x["status"]=="conflict")
    c=populated()
    c["part"]["parameters"]["阻值"]="1.2kΩ"
    assert all(x["status"]=="conflict" for x in compare(populated(),c))
    c=populated()
    c["stock_receipt"]["order_multiple"]=None
    a=compare(c)[0]
    assert a["status"]=="pending" and a["inventory_state"]=="lot_unverified" and a["required_quantity"] is None


def test_same_candidate_public_page_and_receipt_cannot_rank_on_conflict():
    c=populated()
    for key in ("source","inventory_pool","data_freshness","procurement"):
        c["part"][key]=deepcopy(c["stock_receipt"][key])
    c["part"].update(stock=0,in_stock=False)
    result=compare(c)[0]
    assert result["status"]=="conflict" and not result["domestic_preference"]
    c["part"]["data_freshness"]["oldest_fetched_at_unix"]-=1
    assert compare(c)[0]["status"]=="pending"
    c["part"].update(stock=100,in_stock=True,total_stock=10000)
    assert compare(c)[0]["status"]=="comparable"
    c["part"].update(inventory_pool="other_pool",stock=0,in_stock=False)
    assert compare(c)[0]["status"]=="comparable"
