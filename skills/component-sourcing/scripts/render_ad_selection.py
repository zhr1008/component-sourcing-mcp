"""Render a reviewed AD selection table, or prepare a draft from an MCP result."""

import argparse
import io
import json
import os
import re
import sys
import unicodedata
import zipfile
from dataclasses import asdict, dataclass
from decimal import Decimal
from html import escape
from pathlib import Path
from string import Template
from tempfile import NamedTemporaryFile
from urllib.parse import unquote, urlsplit


UNKNOWN = "待核实"
TEMPLATE = Path(__file__).resolve().parents[1] / "assets" / "ad-selection.html"
PASSIVE_ENDINGS = ("电阻", "电容", "电感")
PASSIVE_TYPES = {"电阻阵列", "电感阵列", "电容阵列", "resistor", "capacitor", "inductor"}
SOURCE_FIELDS = (
    "mpn", "lcsc_code", "brand", "package", "component_type", "parameters",
    "ad_comment", "ad_description", "generic_description", "specific_description",
    "match_status", "evidence", "procurement",
)
HEADERS = (
    ("designator", "位号"),
    ("ad_comment", "型号（Comment）"),
    ("lcsc_code", "料号"),
    ("purpose", "用途"),
    ("package", "封装"),
    ("generic_description", "通用描述"),
    ("specific_description", "具体描述"),
    ("product_url", "商品页链接"),
)


def is_passive(component_type):
    return component_type.casefold() in PASSIVE_TYPES or component_type.endswith(PASSIVE_ENDINGS)


def field_text(row, key, default=UNKNOWN):
    value = row.get(key)
    if value is None or value == "":
        return default
    if not isinstance(value, str):
        raise ValueError(f"{key} 必须是文本，不能用 JSON 数字等类型代替。")
    if value != value.strip() or any(
        unicodedata.category(char) in {"Cc", "Cf", "Cs"} or char in "\ufffd\ufffe\uffff" for char in value
    ):
        raise ValueError(f"{key} 含首尾空白或不可见字符，请核对原字段。")
    if len(value.encode("utf-16-le")) // 2 > 32767:
        raise ValueError(f"{key} 超过 Excel 文本单元格长度上限。")
    return value


def validate_url(value):
    if value == UNKNOWN:
        return
    parts = urlsplit(value)
    if (parts.scheme not in {"https", "http"} or not parts.hostname or parts.username
            or parts.password or "\\" in value or any(char.isspace() for char in value)):
        raise ValueError("product_url 必须是公开 HTTPS/HTTP 商品页链接，或写待核实。")


def connector_details(mating):
    """Build reusable AD library fields from the housing's full complement."""
    if not isinstance(mating, dict):
        raise ValueError("mating 必须是对象。")
    parts = {}
    for role in ("housing", "terminal"):
        part = mating.get(role)
        if not isinstance(part, dict) or set(part) != {"mpn", "lcsc_code"}:
            raise ValueError(f"mating.{role} 需要 mpn 和 lcsc_code。")
        mpn, code = field_text(part, "mpn"), field_text(part, "lcsc_code")
        if code != UNKNOWN and not re.fullmatch(r"C[0-9]+", code):
            raise ValueError(f"mating.{role}.lcsc_code 需要准确 C 编号或待核实。")
        parts[role] = (mpn, code)
    full = mating.get("full_terminal_qty")
    if type(full) is not int or full < 1:
        raise ValueError("mating.full_terminal_qty 需要正整数满配端子数。")
    # Older selection inputs may contain unused_pins. It has no bearing on library fields.
    housing, terminal = parts["housing"], parts["terminal"]
    params = {
        "Board Header Qty": "1",
        "Mating Housing MPN": housing[0],
        "Mating Housing LCSC Part #": housing[1],
        "Mating Housing Qty": "1",
        "Mating Terminal MPN": terminal[0],
        "Mating Terminal LCSC Part #": terminal[1],
        "Mating Terminal Qty": str(full),
        "Mating Terminal Full Qty": str(full),
    }
    suffix = (f"/每套板座×1/胶壳{housing[0]}({housing[1]})×1"
              f"/压接端子{terminal[0]}({terminal[1]})×{full}")
    return suffix, params


SPECIFIC_FIELDS = ("name", "specification", "mpn", "important_parameters", "package", "lcsc_code", "brand")
CAPACITOR_FIELDS = ("name", "capacitance", "voltage", "tolerance", "grade", "package")
PASSIVE_KINDS = {
    "贴片电容": "capacitor", "陶瓷电容": "capacitor", "电容": "capacitor", "capacitor": "capacitor",
    "贴片电阻": "resistor", "电阻": "resistor", "resistor": "resistor",
}
PREFIX_EXPONENT = {"p": -12, "n": -9, "u": -6, "m": -3, "": 0, "k": 3, "K": 3, "M": 6}
QUANTITY = re.compile(r"([+−-]?(?:\d+(?:\.\d+)?|\.\d+))\s*([pnumkKM]?)([FVWΩ%]?)\Z")


def structured_description(row, field, names):
    value = row.get(field)
    if not isinstance(value, dict) or set(value) != set(names):
        raise ValueError(f"{field} 需要这些字段：{', '.join(names)}。")
    if any(not field_text(value, name, "") for name in names):
        raise ValueError(f"{field} 有空值，未知字段请填写待核实。")
    return [field_text(value, name) for name in names]


def check_identity(actual, expected, label):
    if expected not in {"", UNKNOWN, None} and actual != expected:
        raise ValueError(f"{label} 与已核对身份不一致：{actual!r}，预期 {expected!r}。")


def check_product_code(url, code):
    if url == UNKNOWN:
        return
    parts = urlsplit(url)
    codes = set(re.findall(r"(?<![A-Za-z0-9])C[0-9]+(?![A-Za-z0-9])",
                           unquote(parts.path + "?" + parts.query), re.IGNORECASE))
    # Domestic product pages commonly have a numeric product ID instead of a C code.
    # Only an explicit C code in the URL provides an offline identity check.
    if code != UNKNOWN and codes and {value.upper() for value in codes} != {code.upper()}:
        raise ValueError("商品页链接与渠道料号不一致。")


def engineering_value(text, unit):
    if text == UNKNOWN:
        return UNKNOWN
    normalized = text.replace("µ", "u").replace("μ", "u").replace("Ω", "Ω").replace("−", "-")
    if unit == "%":
        return normalized.replace(" ", "").replace("+/-", "±").removeprefix("±").removesuffix("%")
    match = QUANTITY.fullmatch(normalized)
    if match and (match[3] == unit or (unit == "Ω" and match[2] and not match[3])):
        return Decimal(match[1]).scaleb(PREFIX_EXPONENT[match[2]])
    return normalized.casefold()


def compare_value(actual, expected, unit, label):
    left, right = engineering_value(actual, unit), engineering_value(expected, unit)
    if unit == "%":
        try:
            left, right = Decimal(left), Decimal(right)
        except ArithmeticError:
            pass
    if left != right:
        raise ValueError(f"{label}：{actual!r} 与 {expected!r} 不一致。")


def comment_for(name, value, rating):
    if name == "capacitor":
        return f"{value}/{rating}"
    match = QUANTITY.fullmatch(value)
    if match and match[3] == "Ω" and match[2] in {"m", "k", "K", "M"}:
        return match[1] + match[2].replace("k", "K")
    return value


def passive_fields(row, source, kind, component_type, comment, code, package):
    capacitor = kind == "capacitor"
    unit, rating_key, rating_unit = ("F", "voltage", "V") if capacitor else ("Ω", "power", "W")
    part_source = source or {}
    specs = part_source.get("specs")
    explicit = specs is not None
    generic = field_text(row, "generic_description", "")
    specific = field_text(row, "specific_description")
    legacy = generic.split("/") if generic not in {"", UNKNOWN} else None
    if "generic_fields" in row:
        if not capacitor:
            raise ValueError("generic_fields 当前用于六段电容描述。")
        legacy = structured_description(row, "generic_fields", CAPACITOR_FIELDS)
        if generic not in {"", UNKNOWN, "/".join(legacy)}:
            raise ValueError("generic_description 与 generic_fields 不一致。")
    supplied = None
    if "specific_fields" in row:
        supplied = structured_description(row, "specific_fields", SPECIFIC_FIELDS)
        if specific not in {UNKNOWN, "/".join(supplied)}:
            raise ValueError("specific_description 与 specific_fields 不一致。")
    elif specific not in {UNKNOWN, f"{component_type}/{UNKNOWN}"}:
        supplied = specific.split("/")
        if len(supplied) != 7 or not all(supplied):
            raise ValueError("具体 Description 需要七段。内部含斜杠时请使用具名字段。")
    if not explicit and supplied is None and legacy is None:
        return comment, generic, specific
    if explicit:
        if not isinstance(specs, dict):
            raise ValueError("source.specs 必须是 JSON 对象。")
        names = ("name", "value", rating_key, "tolerance", "grade")
        if not all(key in specs for key in names):
            raise ValueError(f"source.specs 需要 {', '.join(names)}。")
        name, value, rating, tolerance, grade = (field_text(specs, key) for key in names)
        for text, dim in ((value, unit), (rating, rating_unit)):
            if text != UNKNOWN and not isinstance(engineering_value(text, dim), Decimal):
                raise ValueError(f"source.specs 标称值或额定值缺少有效的 {dim} 单位：{text!r}。")
        extras = specs.get("extra", [])
        if not isinstance(extras, list) or not all(field_text({"value": x}, "value", "") for x in extras):
            raise ValueError("source.specs.extra 必须是非空文本项组成的数组。")
        if code != UNKNOWN and field_text(part_source, "product_url") == UNKNOWN:
            raise ValueError("有渠道料号的结构化来源须给出已核实的商品页链接。")
    else:
        if not legacy or len(legacy) != 6 or not all(legacy):
            raise ValueError("完整阻容描述需要 source.specs 或可对照的六段旧通用描述。")
        name, value, rating, tolerance, grade, footprint = legacy
        check_identity(footprint, package, "通用描述封装")
        extras = []
    if PASSIVE_KINDS.get(name) != kind or (component_type not in {kind, "电容", "电阻"} and name != component_type):
        raise ValueError("通用名称与器件类别不一致。")
    if capacitor:
        value = value.replace("µF", "uF").replace("μF", "uF")
    if legacy is not None:
        if len(legacy) != 6:
            raise ValueError("通用 Description 需要六段。")
        for actual, expected, dim in zip(legacy, (name, value, rating, tolerance, grade, package),
                                         ("", unit, rating_unit, "%", "", "")):
            compare_value(actual, expected, dim, "通用描述")
    output_comment = comment_for(kind, value, rating)
    if "ad_comment" in row and (comment != UNKNOWN or not explicit):
        if capacitor:
            fields = comment.split("/")
            if len(fields) != 2:
                raise ValueError("电容 Comment 需要容值/耐压。")
            compare_value(fields[0], value, unit, "Comment 容值")
            compare_value(fields[1], rating, rating_unit, "Comment 耐压")
        else:
            compare_value(comment, value, unit, "Comment 阻值")
    # Older reviewed rows carried the complete identity only in their seven fields.
    # Preserve it when no structured source exists, but never override source evidence.
    mpn = field_text(part_source, "mpn", supplied[2] if supplied and not part_source else UNKNOWN)
    brand = field_text(part_source, "brand", supplied[6] if supplied and not part_source else UNKNOWN)
    if explicit or (supplied and part_source):
        required = ("mpn", "brand", "package", "lcsc_code")
        if not all(key in part_source for key in required) or any(
                claimed != UNKNOWN and field_text(part_source, key) == UNKNOWN
                for key, claimed in (("mpn", supplied[2] if supplied else mpn), ("brand", supplied[6] if supplied else brand),
                                     ("package", package), ("lcsc_code", code))):
            raise ValueError("完整阻容具体版需要对应 source 身份，未知项请写待核实。")
    output_params = " ".join((rating, tolerance, grade, *extras))
    if supplied:
        for actual, expected, dim in zip((*supplied[:3], *supplied[4:]),
                                         (name, value, mpn, package, code, brand), ("", unit, "", "", "", "")):
            if dim:
                compare_value(actual, expected, dim, "具体描述规格")
            elif actual != expected:
                raise ValueError(f"具体描述字段 {actual!r} 与已核字段 {expected!r} 不一致。")
        prefix = re.sub(r"(?<=\d)\s+(?=[µμpnumkKM]?[VW%](?:\s|$))", "", supplied[3].replace("+/-", "±"))
        parameters = prefix.split()
        expected = (rating, tolerance, grade)
        units = (rating_unit, "%", "")
        minimum = 3 if explicit or capacitor else 1
        if len(parameters) < minimum:
            raise ValueError("具体描述缺少已核额定值、精度或介质。")
        for actual, expected_value, dim in zip(parameters[:3], expected, units):
            compare_value(actual, expected_value, dim, "具体描述重要参数")
        if explicit and " ".join(parameters[3:]) != " ".join(extras):
            raise ValueError("具体描述的附加参数与已核来源不一致。")
    if explicit:
        return output_comment, "/".join((name, value, rating, tolerance, grade, package)), "/".join(
            (name, value, mpn, output_params, package, code, brand))
    return comment, "/".join(legacy), "/".join(supplied) if supplied else specific


def descriptions(row, component_type, comment, code, package, source, draft):
    specific = field_text(row, "specific_description")
    generic = field_text(row, "generic_description", "")
    if draft:
        return generic, specific
    if "specific_fields" in row:
        parts = structured_description(row, "specific_fields", SPECIFIC_FIELDS)
        joined = "/".join(parts)
        if specific != UNKNOWN and specific != joined:
            raise ValueError("specific_description 与七个已核对字段不一致。")
        specific = joined
    elif specific not in {UNKNOWN, f"{component_type}/{UNKNOWN}"}:
        parts = specific.split("/")
        if row.get("mating") is not None and len(parts) == 3 and parts[0] == component_type and parts[2] == comment:
            parts.extend([UNKNOWN, package, code, field_text(source or {}, "brand")])
            specific = "/".join(parts)
        if len(parts) != len(SPECIFIC_FIELDS) or any(not field_text({"part": s}, "part", "") for s in parts):
            raise ValueError("具体 Description 需要七段。字段内有合法斜杠时请提供 specific_fields。")
    else:
        parts = None
    if parts:
        name, _, mpn, _, footprint, channel, brand = parts
        check_identity(footprint, package, "具体描述封装")
        check_identity(channel, code, "具体描述渠道料号")
        check_identity(mpn, field_text(source or {}, "mpn"), "具体描述型号")
        check_identity(brand, field_text(source or {}, "brand"), "具体描述品牌")
        if not is_passive(component_type):
            check_identity(mpn, comment, "具体描述型号与 Comment")
    part_source = source or {}
    check_identity(code, field_text(part_source, "lcsc_code"), "表格渠道料号")
    check_identity(package, field_text(part_source, "package"), "表格封装")
    if component_type.endswith("电容") or component_type.casefold() == "capacitor":
        if "generic_fields" in row:
            cap = structured_description(row, "generic_fields", CAPACITOR_FIELDS)
            joined = "/".join(cap)
            if generic not in {"", UNKNOWN, joined}:
                raise ValueError("通用电容描述与六个已核对字段不一致。")
            generic = joined
        elif generic not in {"", UNKNOWN}:
            cap = generic.split("/")
            if len(cap) != len(CAPACITOR_FIELDS) or any(not value.strip() for value in cap):
                raise ValueError("电容通用 Description 需要六段。字段内有合法斜杠时请提供 generic_fields。")
        else:
            cap = None
        if cap:
            check_identity(cap[-1], package, "通用描述封装")
            check_identity(comment, f"{cap[1]}/{cap[2]}", "电容 Comment")
        if re.search("[µμ]F", "/".join((generic, specific, comment))):
            raise ValueError("电容微法须使用 uF。")
    elif "generic_fields" in row:
        raise ValueError("generic_fields 当前用于六段电容描述。")
    return generic, specific


@dataclass(frozen=True)
class SelectionRow:
    designator: str
    ad_comment: str
    lcsc_code: str
    purpose: str
    package: str
    component_type: str
    generic_description: str
    specific_description: str
    product_url: str
    source: dict | None
    mating: dict | None = None

    @classmethod
    def from_dict(cls, payload, draft=False):
        if not isinstance(payload, dict):
            raise ValueError("每一行必须是 JSON 对象。")
        hinted_type = field_text(payload, "component_type")
        kind = PASSIVE_KINDS.get(hinted_type.casefold())
        source = payload.get("source")
        structured = not draft and kind and isinstance(source, dict) and "specs" in source
        for field in (("component_type",) if structured else
                      ("ad_comment", "lcsc_code", "package", "component_type", "product_url")):
            if not draft and field not in payload:
                raise ValueError(f"缺少 {field}，未取得的字段可写待核实。")
        if not draft and not structured and not {"specific_description", "specific_fields"} & payload.keys():
            raise ValueError("需要 specific_fields 或 specific_description。")

        component_type = field_text(payload, "component_type")
        generic = field_text(payload, "generic_description", "")
        if generic and not is_passive(component_type):
            raise ValueError("通用描述只用于阻容感，请核对 component_type。")
        url = field_text(payload, "product_url", field_text(source, "product_url") if structured else UNKNOWN)
        validate_url(url)
        if source is not None and not isinstance(source, dict):
            raise ValueError("source 必须是 JSON 对象。")
        mating = payload.get("mating")
        if mating is not None:
            connector_details(mating)
        comment = field_text(payload, "ad_comment")
        code = field_text(payload, "lcsc_code", field_text(source, "lcsc_code") if structured else UNKNOWN)
        package = field_text(payload, "package", field_text(source, "package") if structured else UNKNOWN)
        if not draft:
            check_product_code(url, code)
            if source:
                check_identity(code, field_text(source, "lcsc_code"), "表格渠道料号")
                check_identity(package, field_text(source, "package"), "表格封装")
                check_identity(url, field_text(source, "product_url"), "表格商品页")
                check_identity(component_type, field_text(source, "component_type"), "器件类别")
        if not draft and kind:
            comment, generic, specific = passive_fields(payload, source, kind, component_type, comment, code, package)
        else:
            generic, specific = descriptions(payload, component_type, comment, code, package, source, draft)
        return cls(
            field_text(payload, "designator", ""), comment,
            code, field_text(payload, "purpose", ""),
            package, component_type,
            (generic or UNKNOWN) if is_passive(component_type) else "",
            specific, url, source, mating,
        )


def unwrap_payload(payload):
    """Accept a direct JSON payload, CallToolResult, or JSON-RPC tool response."""
    while isinstance(payload, dict):
        if payload.get("isError") or payload.get("is_error") or payload.get("ok") is False:
            raise ValueError("输入记录为工具失败，请先处理错误。")
        if payload.get("jsonrpc") == "2.0":
            if "result" not in payload:
                raise ValueError("JSON-RPC 响应无 result。")
            payload = payload["result"]
        elif "rows" in payload or "results" in payload:
            return payload
        elif payload.get("structuredContent") is not None:
            payload = payload["structuredContent"]
        elif payload.get("structured_content") is not None:
            payload = payload["structured_content"]
        else:
            content = payload.get("content")
            if (not isinstance(content, list) or len(content) != 1 or not isinstance(content[0], dict)
                    or content[0].get("type") != "text" or not isinstance(content[0].get("text"), str)):
                break
            payload = json.loads(content[0]["text"])
    raise ValueError("未找到规范化 rows 或 szlcsc_select 返回的 results。")


def candidate_row(payload):
    if not isinstance(payload, dict):
        raise ValueError("选型候选必须是 JSON 对象。")
    evidence = payload.get("evidence") or {}
    if not isinstance(evidence, dict):
        raise ValueError("选型候选 evidence 必须是 JSON 对象。")
    kind = field_text(payload, "component_type")
    generic_in_tool = kind.endswith("电容") or kind == "贴片电阻"
    legacy_description = payload.get("ad_description")
    return {
        "ad_comment": payload.get("ad_comment"),
        "lcsc_code": payload.get("lcsc_code"),
        "package": payload.get("package"),
        "component_type": kind,
        "generic_description": payload.get("generic_description", legacy_description if generic_in_tool else ""),
        "specific_description": payload.get("specific_description", UNKNOWN if generic_in_tool else legacy_description),
        "product_url": evidence.get("product_url"),
        "source": {field: payload[field] for field in SOURCE_FIELDS if field in payload},
    }


def technical_lookup_rows(payload):
    rows = []
    skipped = 0
    for item in payload["results"]:
        if not isinstance(item, dict):
            raise ValueError("批查结果的每项必须是 JSON 对象。")
        if item.get("status") != "found":
            skipped += 1
            continue
        part = item.get("part")
        if not isinstance(part, dict) or not (part.get("lcsc_code") or part.get("mpn")):
            raise ValueError("批查命中条目缺少器件详情或料号。")
        rows.append({
            "lcsc_code": part.get("lcsc_code"),
            "package": part.get("package"),
            "product_url": part.get("product_url"),
            "source": dict(part, identifier=item.get("identifier"), input_rows=item.get("input_rows")),
        })
    if skipped or payload.get("blank_count"):
        print("批查未取得详情的项目保留在来源报告，底稿只包含已命中条目。", file=sys.stderr)
    return rows


def load_rows(payload, draft=False):
    payload = unwrap_payload(payload)
    if "rows" in payload:
        values = payload["rows"]
        if "reviewed" in payload and not isinstance(payload["reviewed"], bool):
            raise ValueError("reviewed 必须是布尔值。")
        if payload.get("reviewed") is not True and not draft:
            raise ValueError("核对字段后明确设置 reviewed: true，或显式预览 --draft。")
    else:
        if not draft:
            raise ValueError("工具结果是候选或技术详情，需要先核对。使用 --draft --write-rows 生成待核对底稿。")
        if not isinstance(payload["results"], list):
            raise ValueError("results 必须是 JSON 数组。")
        if "input_count" in payload and "unique_count" in payload:
            values = technical_lookup_rows(payload)
        else:
            values = [candidate_row(row) for row in payload["results"]]
    if not isinstance(values, list) or not values:
        raise ValueError("选型表至少需要一条记录。")

    rows = []
    for index, value in enumerate(values, 1):
        try:
            rows.append(SelectionRow.from_dict(value, draft=draft))
        except ValueError as exc:
            raise ValueError(f"第 {index} 行：{exc}") from exc
    return rows


def table_values(rows):
    columns = dict(HEADERS)
    if not any(row.designator for row in rows):
        del columns["designator"]
    if not any(is_passive(row.component_type) for row in rows):
        del columns["generic_description"]
    return columns, [
        tuple(
            row.specific_description + connector_details(row.mating)[0]
            if field == "specific_description" and row.mating is not None else getattr(row, field)
            for field in columns
        )
        for row in rows
    ]


def html_cell(value, key, heading):
    if not value:
        return "<td></td>"
    text = escape(value, quote=True)
    link = ""
    if key == "product_url" and value != UNKNOWN:
        link = f' <a href="{text}" target="_blank" rel="noopener noreferrer">打开</a>'
    return f'<td><button type="button" data-copy="{text}" title="复制{heading}">{text}</button>{link}</td>'


def render_html(columns, values, draft):
    headings = "".join(f'<th scope="col">{heading}</th>' for heading in columns.values())
    cells = [
        "<tr>" + "".join(html_cell(value, key, heading) for (key, heading), value in zip(columns.items(), row))
        + "</tr>"
        for row in values
    ]
    note = '<p class="draft">待核对底稿。请按精确料号核对商品页字段，电气和库证据另行复核。</p>' if draft else ""
    return Template(TEMPLATE.read_text(encoding="utf-8")).substitute(
        title="AD 选型表 · 待核对底稿" if draft else "AD 选型表",
        draft_note=note,
        headings=headings,
        rows="\n".join(cells),
    ).encode("utf-8")


SPREADSHEET_NS = "http://schemas.openxmlformats.org/spreadsheetml/2006/main"
PACKAGE_RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
DOCUMENT_RELS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
WORKBOOK = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"
WORKSHEET = "application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"


def render_xlsx(headings, values, draft):
    # This fixed table has at most eight columns. Inline strings preserve exact
    # text and never turn '+', '-' or '=' into a formula.
    sheet_rows = []
    for index, row in enumerate((tuple(headings), *values), 1):
        cells = "".join(
            f'<c r="{column}{index}" t="inlineStr"><is><t xml:space="preserve">{escape(value)}</t></is></c>'
            for column, value in zip("ABCDEFGH", row)
        )
        sheet_rows.append(f'<row r="{index}">{cells}</row>')

    sheet_name = "AD 选型表 - 待核对" if draft else "AD 选型表"
    parts = {
        "[Content_Types].xml": (
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            f'<Override PartName="/xl/workbook.xml" ContentType="{WORKBOOK}"/>'
            f'<Override PartName="/xl/worksheets/sheet1.xml" ContentType="{WORKSHEET}"/></Types>'
        ),
        "_rels/.rels": (
            f'<Relationships xmlns="{PACKAGE_RELS}"><Relationship Id="rId1"'
            f' Type="{DOCUMENT_RELS}/officeDocument" Target="xl/workbook.xml"/></Relationships>'
        ),
        "xl/workbook.xml": (
            f'<workbook xmlns="{SPREADSHEET_NS}" xmlns:r="{DOCUMENT_RELS}">'
            f'<sheets><sheet name="{sheet_name}" sheetId="1" r:id="rId1"/></sheets></workbook>'
        ),
        "xl/_rels/workbook.xml.rels": (
            f'<Relationships xmlns="{PACKAGE_RELS}"><Relationship Id="rId1"'
            f' Type="{DOCUMENT_RELS}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>'
        ),
        "xl/worksheets/sheet1.xml": (
            f'<worksheet xmlns="{SPREADSHEET_NS}"><sheetData>{"".join(sheet_rows)}</sheetData></worksheet>'
        ),
    }
    book = io.BytesIO()
    with zipfile.ZipFile(book, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for name, content in parts.items():
            archive.writestr(name, '<?xml version="1.0" encoding="UTF-8"?>' + content)
    return book.getvalue()


def write_atomic(path, contents, *, no_clobber=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary_path = None
    try:
        with NamedTemporaryFile(dir=path.parent, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            temporary.write(contents)
        if not no_clobber:
            temporary_path.replace(path)
        elif os.name == "nt":
            temporary_path.rename(path)
        else:
            os.link(temporary_path, path)
    finally:
        if temporary_path is not None:
            temporary_path.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path, help="已核对 rows 或 MCP 选型候选 JSON，'-' 从标准输入读取")
    parser.add_argument("--output", type=Path, metavar="STEM", help="输出路径不含 .html 或 .xlsx")
    excel = parser.add_mutually_exclusive_group()
    excel.add_argument("--xlsx", action="store_true", help="另生成与 HTML 同列同值的文本 Excel")
    excel.add_argument("--xlsx-only", action="store_true", help="只生成 Excel，保留同名 HTML")
    parser.add_argument("--draft", action="store_true", help="允许导入选型候选并标为待核对")
    parser.add_argument("--write-rows", type=Path, help="写待核对 JSON 底稿，可与 --draft 单独使用")
    parser.add_argument("--mating-parameters", type=Path, help="输出已核对的线对板配套 AD 参数 JSON")
    parser.add_argument("--no-clobber", action="store_true", help="仅创建新文件，拒绝覆盖现有输出")
    parser.add_argument("--link-only", action="store_true", help="仅输出 JSON 的 product_url 到 .txt 文件")
    args = parser.parse_args(argv)
    if not args.output and not args.write_rows and not args.mating_parameters:
        parser.error("提供 --output STEM、--draft --write-rows FILE.json 或 --mating-parameters FILE.json。")
    if (args.xlsx or args.xlsx_only) and not args.output:
        parser.error("--xlsx 或 --xlsx-only 需要 --output STEM。")
    if args.write_rows and not args.draft:
        parser.error("--write-rows 需要 --draft。")
    if args.mating_parameters and (args.draft or args.mating_parameters.suffix.lower() != ".json"):
        parser.error("--mating-parameters 需要已核对输入以及 .json 文件路径。")

    try:
        read_stdin = args.input == Path("-")
        source = sys.stdin.buffer.read().decode("utf-8-sig") if read_stdin else args.input.read_text(encoding="utf-8-sig")
        data = json.loads(source)
        if args.link_only:
            if not args.output or args.xlsx or args.xlsx_only or args.write_rows or args.mating_parameters or args.draft:
                raise ValueError("--link-only 需要 --output STEM，且无其他导出选项。")
            if not isinstance(data, dict):
                raise ValueError("仅链接输入需要 product_url 字段。")
            url = field_text(data, "product_url", "")
            if not url or url == UNKNOWN:
                raise ValueError("缺少已核对商品页链接。")
            validate_url(url)
            target = Path(f"{args.output}.txt")
            if not read_stdin and args.input.resolve() == target.resolve():
                raise ValueError("输入与输出需要使用不同路径。")
            write_atomic(target, (url + "\n").encode("utf-8"), no_clobber=args.no_clobber)
            print(target)
            return 0
        rows = load_rows(data, draft=args.draft)
        outputs = {}
        if args.output:
            columns, values = table_values(rows)
            if not args.xlsx_only:
                outputs[Path(f"{args.output}.html")] = render_html(columns, values, args.draft)
            if args.xlsx or args.xlsx_only:
                outputs[Path(f"{args.output}.xlsx")] = render_xlsx(columns.values(), values, args.draft)
        if args.write_rows:
            draft_path = args.write_rows
            if draft_path.suffix.lower() != ".json":
                raise ValueError("--write-rows 的输出必须使用 .json。")
            draft_rows = {
                "reviewed": False,
                "rows": [{key: value for key, value in asdict(row).items() if value is not None} for row in rows],
            }
            outputs[draft_path] = (json.dumps(draft_rows, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        if args.mating_parameters:
            connectors = []
            for row in rows:
                if row.mating is not None:
                    suffix, params = connector_details(row.mating)
                    connectors.append({
                        "designator": row.designator, "mpn": row.ad_comment, "lcsc_code": row.lcsc_code,
                        "description": row.specific_description + suffix, "parameters": params,
                    })
            if not connectors:
                raise ValueError("输入没有线对板 mating 数据。")
            outputs[args.mating_parameters] = (json.dumps(connectors, ensure_ascii=False, indent=2) + "\n").encode("utf-8")

        paths = [path.resolve() for path in outputs]
        if (not read_stdin and args.input.resolve() in paths) or len(set(paths)) != len(paths):
            raise ValueError("输入、底稿和导出文件需要使用不同路径。")
        if args.no_clobber:
            for path in outputs:
                if path.exists() or path.is_symlink():
                    raise FileExistsError(f"输出文件已存在，请另选路径。{path}")
        for path, content in outputs.items():
            write_atomic(path, content, no_clobber=args.no_clobber)
            print(path)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
