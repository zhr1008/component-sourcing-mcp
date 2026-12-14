"""Offline identity, stock and engineering choices for project-level BOM grouping."""
from copy import deepcopy
from pathlib import Path
import sys
import pytest
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"skills/component-sourcing/scripts"))
import fit_parts

NOW=1800000000


def record(num=1,domestic=False,qty=35):
    url=f"https://item.szlcsc.com/{num}50000.html"
    code=f"C{num}50000"
    identity={"mpn":f"TEST-280R-{num}","brand":"示例厂商"+str(num),"package":"1206"}
    part={**identity,"lcsc_code":code,"category":"贴片电阻","product_url":url,"source":"szlcsc.com",
          "parameters":{"阻值":"280Ω","精度":"±1%","功率":"250mW","工作电压":"200V",
                      "电阻类型":"厚膜电阻","温度系数":"±100ppm/℃"}}
    stock={"lcsc_code":code,"mpn":part["mpn"],"source":"szlcsc.com","inventory_pool":"SZLCSC_domestic_retail",
           "stock":qty,"total_stock":200000,"min_order_qty":1,"order_multiple":1,"in_stock":qty>0,
           "data_freshness":{"oldest_fetched_at_unix":NOW-3,"stale_fallback":False},
           "procurement":{"source":"public_product_page","product_url":url}}
    return dict(part=part,stock_receipt=stock,domestic_brand=domestic,manufacturer="示例厂商"+str(num),
                brand_source="https://example.org/official",brand_verified=identity["brand"],
                engineering={**identity,**{k:{"status":"verified","source":"test evidence"} for k in
                    ("qualification","electrical","fit","lifecycle")}})


def circuit():
    item=dict(kind="R",pins={"1":"IN","2":"GND"},package="R1206",value=280.,display="280R",
              tolerance=.015,min_rating={"watts":.10,"rated_v":10,"max_ppm":100})
    return {"parts":{"R1":item,"R2":deepcopy(item)},"snapshot":"f"*64}


@pytest.mark.parametrize("field,value", [("阻值","280kΩ"),("功率","80mW"),("精度","±2%"),("工作电压","5V"),
                                       ("精度","1%"),("温度系数","±200ppm/℃")])
def test_soft_preference_cannot_override_specs(field,value):
    domestic=record(1,True,900)
    domestic["part"]["parameters"][field]=value
    report=fit_parts.fit(circuit(),[domestic,record(2)],{"boards":10},NOW)
    assert report["totals"]=={"C250000":20}


def test_compatible_brand_preference_and_channel_rejections():
    eligible=record(2,True)
    graph=circuit()
    report=fit_parts.fit(graph,[record(1,False,700),eligible],{"boards":10},NOW)
    assert report["totals"]=={"C250000":20} and report["all_observed"] and not report["purchase_authorized"]
    assert graph["parts"]["R1"]["sourcing"]==graph["parts"]["R2"]["sourcing"]
    eligible["stock_receipt"]["mpn"]="WRONG"
    assert fit_parts.fit(circuit(),[eligible],{},NOW)["missing_refs"]==["R1","R2"]


def test_aggregation_across_separate_requirements():
    graph=circuit()
    graph["parts"]["R2"]["min_rating"]={"watts":.08}
    report=fit_parts.fit(graph,[record(qty=19)],{"boards":10},NOW)
    assert report["totals"]=={"C150000":10} and report["missing_refs"]==["R2"]
    assert not report["all_observed"]
    with pytest.raises(ValueError,match="重复"):
        fit_parts.fit(circuit(),[record(),record()],{},NOW)


def test_old_stock_snapshot_cannot_confirm_availability():
    item=record()
    report=fit_parts.fit(circuit(),[item],{"boards":10,"max_age_hours":1},NOW+7200)
    assert not report["all_observed"] and not report["missing_refs"]
    item["stock_receipt"]["stock"]=0
    item["stock_receipt"]["in_stock"]=False
    assert fit_parts.fit(circuit(),[item],{"boards":10},NOW)["missing_refs"]==["R1","R2"]


def test_mlcc_source_category_and_roundtrip_identity(tmp_path):
    row=record()
    row["part"].update(package="0603",category="贴片电容(MLCC)",parameters={"容值":"100nF","精度":"±10%",
                      "温度系数":"X7R","额定电压":"50V"})
    row["engineering"]["package"]="0603"
    g={"snapshot":"f"*64,"parts":{"C5":{"kind":"C","package":"C0603","value":1e-7,"pins":{"1":"IN","2":"GND"},
       "display":"100nF","tolerance":.2,"min_rating":{"rated_v":5}}}}
    assert fit_parts.fit(g,[row],{},NOW)["all_observed"]
    data=fit_parts.render_selection(tmp_path,g,[row])
    assert not data["gaps"]
    assert data["rows"][0]["generic_description"]=="贴片电容/100nF/50V/±10%/X7R/0603"
    assert "100nF/50V" in (tmp_path/"ad-fields.html").read_text(encoding="utf-8")
    row["part"]["brand"]="changed"
    with pytest.raises(ValueError,match="漂移"):
        fit_parts.selection_rows(g,[row])
