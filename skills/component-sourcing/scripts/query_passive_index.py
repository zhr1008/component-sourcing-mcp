"""Filter a user-supplied standard resistor/capacitor JSON index offline."""

import argparse
from collections import Counter, defaultdict
from hashlib import sha256
import json
import operator
import re
import sys
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path


UNAVAILABLE = {"", "-", "—", "待核实", "未知", "n/a"}
LCSC_CODE = re.compile(r"C[0-9]+", re.IGNORECASE)
PARAMETER = re.compile(r"([^=<>]+?)(<=|>=|=)([^=<>]+)")
QUANTITY = re.compile(r"(±)?\s*([+-]?(?:[0-9]+(?:\.[0-9]+)?|\.[0-9]+))\s*(\S+)")
COMPARE = {"=": operator.eq, ">=": operator.ge, "<=": operator.le}
PREFIX_POWER = {"": 0, "p": -12, "n": -9, "u": -6, "m": -3, "k": 3, "K": 3, "M": 6, "G": 9}
BASE_UNITS = ("Ω", "F", "V", "W", "A")
INDEX_FIELDS = (
    "lcsc_id", "code", "mpn", "brand", "package", "category", "group", "parameters",
    "parameter_sources", "engineering_parameters", "verified_at", "evidence", "url", "datasheet",
    "comment", "generic_description", "description", "symbol", "footprint",
)


def known_text(value):
    if isinstance(value, str):
        value = value.strip()
        if value.casefold() not in UNAVAILABLE:
            return value
    return None


def listing_codes(row, keys=("lcsc_id", "code")):
    return {value.upper() for key in keys
            if (value := known_text(row.get(key))) and LCSC_CODE.fullmatch(value)}


def quantity(text):
    match = QUANTITY.fullmatch(text)
    if match is None:
        return None
    symmetric, value, unit = match.groups()
    unit = unit.replace("µ", "u").replace("μ", "u").replace("Ω", "Ω").replace("℃", "°C")
    number = Decimal(value)
    if symmetric and (number < 0 or (unit not in {"%", "ppm/°C"} and not unit.endswith("F"))):
        return None
    if unit in {"%", "ppm/°C", "mm", "h"}:
        return (unit, symmetric), number
    if unit[-1] in BASE_UNITS and unit[:-1] in PREFIX_POWER:
        return (unit[-1], symmetric), number.scaleb(PREFIX_POWER[unit[:-1]])
    return None


@dataclass(frozen=True)
class ParameterCondition:
    name: str
    operation: str
    expected: str
    numeric: tuple | None

    @classmethod
    def parse(cls, expression):
        match = PARAMETER.fullmatch(expression)
        if match is None:
            raise argparse.ArgumentTypeError("参数条件格式为 名称=值、名称>=值 或 名称<=值")
        name, operation, expected = match.groups()
        name, expected = known_text(name), known_text(expected)
        if name is None or expected is None:
            raise argparse.ArgumentTypeError("参数名称和值需明确")
        numeric = quantity(expected)
        if operation != "=" and numeric is None:
            raise argparse.ArgumentTypeError("数值上下限需带支持的单位")
        return cls(name, operation, expected, numeric)

    def matches(self, value):
        actual = known_text(value)
        if actual is None:
            return None
        if self.numeric is None:
            return actual == self.expected
        measured = quantity(actual)
        if measured is None or measured[0] != self.numeric[0]:
            return None
        return COMPARE[self.operation](measured[1], self.numeric[1])


def symbol_identity_issue(row):
    """Only cross-check declared values for the MPN_C-number convention."""
    symbol = known_text(row.get("symbol"))
    if not symbol:
        return None
    prefix, _, suffix = symbol.rpartition("_")
    if not prefix or not LCSC_CODE.fullmatch(suffix):
        return None
    codes = listing_codes(row)
    mpn = known_text(row.get("mpn"))
    if codes and codes != {suffix.upper()}:
        return "符号后缀与 C 号不一致"
    if mpn and prefix != mpn:
        return "符号前缀与完整型号不一致"
    return None


def conflicting_listings(records):
    """Check the entire index before filtering can hide a conflicting row."""
    first = {}
    conflicts = set()
    parameters = {}
    for row in records:
        codes = listing_codes(row)
        for code in codes:
            # Bad copies taint the whole listing, even when a later filter
            # would keep only the seemingly correct sibling.
            if code not in first:
                first[code] = row
                continue
            if len(codes) > 1 or len(listing_codes(first[code])) > 1 or any(
                    symbol_identity_issue(item) for item in (first[code], row)):
                conflicts.add(code)
            for key in ("mpn", "brand", "package"):
                old, new = known_text(first[code].get(key)), known_text(row.get(key))
                if not old or not new or old.casefold() != new.casefold():
                    conflicts.add(code)
                    break
            # A duplicate can contradict an earlier component value even
            # when both rows carry the same catalogue identifiers.
            for record in (first[code], row):
                fields = record.get("parameters")
                if not isinstance(fields, dict):
                    continue
                # Compare like with like. AC, maximum and working voltages
                # are distinct limits, even where they all use volts.
                for field in ("阻值", "容值", "额定电压", "工作电压", "工作电压(AC)",
                              "最大工作电压", "功率", "额定功率", "额定电流", "纹波电流"):
                    value = known_text(fields.get(field))
                    parsed = quantity(value) if value else None
                    if parsed and parameters.setdefault((code, field), parsed) != parsed:
                        conflicts.add(code)
    return conflicts


def query(records, *, code, mpn, fields, conditions, limit, preferred_brand=None):
    matches, pending = [], []
    conflicts = conflicting_listings(records)
    for part in records:
        codes = listing_codes(part)
        model = known_text(part.get("mpn"))
        if code and code.upper() not in codes:
            continue
        if mpn and (model is None or model.casefold() != mpn.casefold()):
            continue

        checks = []
        for key, expected in fields.items():
            if expected is not None:
                actual = known_text(part.get(key))
                checks.append((key, actual.casefold() == expected.casefold() if actual else None))
        parameters = part.get("parameters")
        if not isinstance(parameters, dict):
            parameters = {}
        checks.extend((condition.name, condition.matches(parameters.get(condition.name)))
                      for condition in conditions)
        if any(matched is False for _, matched in checks):
            continue

        unknown = list(dict.fromkeys(key for key, matched in checks if matched is None))
        if len(codes) > 1:
            unknown.append("lcsc_id 与 code 冲突")
        issue = symbol_identity_issue(part)
        if len(codes) == 1 and codes & conflicts and not issue:
            unknown.append("同 C 号跨行身份冲突或缺失")
        if issue:
            unknown.append(issue)
        if codes and not model and not parameters and not any(
                known_text(part.get(key)) for key in ("brand", "package")):
            unknown.append("仅有 C 号，缺少器件身份")
        if not codes and model is None:
            unknown.append("lcsc_id/mpn")
        row = {key: part[key] for key in INDEX_FIELDS if key in part}
        if unknown:
            pending.append({**row, "unknown_conditions": unknown})
        else:
            matches.append(row)
    if preferred_brand is not None:
        preferred_brand = preferred_brand.casefold()
        matches.sort(key=lambda row: (known_text(row.get("brand")) or "").casefold() != preferred_brand)
    return {
        "source": "local_passive_index", "record_count": len(records),
        "matched_count": len(matches), "pending_count": len(pending),
        "matched": matches[:limit], "pending": pending[:limit],
        "truncated": len(matches) > limit or len(pending) > limit,
    }


def reconcile(records, rows):
    by_code, by_mpn = defaultdict(list), defaultdict(list)
    conflicts = conflicting_listings(records)
    for record in records:
        for code in listing_codes(record):
            by_code[code].append(record)
        if mpn := known_text(record.get("mpn")):
            by_mpn[mpn.casefold()].append(record)
    results = []
    for number, row in enumerate(rows, 1):
        source = row.get("source")
        if source is None:
            source = {}
        if not isinstance(source, dict):
            raise ValueError(f"第 {number} 行 source 必须为对象")
        code_fields = ("lcsc_code", "lcsc_id", "code")
        codes = listing_codes(row, code_fields)
        source_codes = listing_codes(source, code_fields)
        fields = {}
        disagreements = []
        for key in ("mpn", "brand", "package"):
            current, original = known_text(row.get(key)), known_text(source.get(key))
            if current and original and current.casefold() != original.casefold():
                disagreements.append(key)
            fields[key] = current or original
        supplied_codes = codes | source_codes
        code = next(iter(supplied_codes)) if len(supplied_codes) == 1 else None
        if len(supplied_codes) > 1 or any(
            not LCSC_CODE.fullmatch(value)
            for record in (row, source) for key in code_fields if (value := known_text(record.get(key)))
        ):
            disagreements.append("lcsc_code")
        mpn = fields["mpn"]
        direct = by_code.get(code, [])
        same_mpn = by_mpn.get(mpn.casefold(), []) if mpn else []
        relevant = [*direct, *(part for part in same_mpn if code not in listing_codes(part))]
        candidates = []
        for part in relevant:
            indexed_codes = listing_codes(part)
            actual = {key: known_text(part.get(key)) for key in fields}
            mismatches = [key for key, value in fields.items()
                          if value and actual[key] and value.casefold() != actual[key].casefold()]
            missing = [key for key in fields if not actual[key]]
            exact_code = code in indexed_codes
            if mismatches and not exact_code:
                continue
            if not exact_code and not fields["brand"]:
                missing.append("requested_brand")
            if not exact_code and not (fields["package"] and actual["package"]):
                missing.append("package")
            if len(indexed_codes) > 1:
                mismatches.append("index_listing_code")
            if indexed_codes & conflicts:
                mismatches.append("index_cross_row_identity")
            if symbol_identity_issue(part):
                mismatches.append("index_symbol_identity")
            if not indexed_codes:
                missing.append("index_listing_code")
            candidates.append({
                **{key: part[key] for key in ("lcsc_id", "code", "mpn", "brand", "package", "url", "symbol", "footprint")
                   if key in part},
                "relation": "exact_code" if exact_code else "same_mpn",
                "mismatches": mismatches, "missing_identity": list(dict.fromkeys(missing)),
            })
        if disagreements or any(row["relation"] == "exact_code" and row["mismatches"] for row in candidates):
            status = "identity_conflict"
        elif direct:
            status = "needs_identity" if any(row["missing_identity"] for row in candidates
                                             if row["relation"] == "exact_code") else "exact_code"
        elif any(not row["mismatches"] and not row["missing_identity"] for row in candidates):
            status = "same_mpn_other_listing" if code else "same_mpn"
        elif candidates or not (mpn and fields["brand"] and fields["package"]):
            status = "needs_identity"
        else:
            status = "not_in_index"
        results.append({"row": number, "designator": row.get("designator"), "requested_code": code,
                        **fields, "status": status, "input_conflicts": disagreements, "candidates": candidates})
    return {"row_count": len(results), "counts": dict(Counter(row["status"] for row in results)), "rows": results}


def compare_catalogue(path, records, limit):
    """Compare exact symbol and footprint identities. Never infer an approved part from a name."""
    from altium_monkey import AltiumIntLib

    seen = {}
    missing_symbol = []
    identity_issues = []
    conflicting = conflicting_listings(records)
    for number, row in enumerate(records, 1):
        symbol = known_text(row.get("symbol"))
        codes = listing_codes(row)
        issue = symbol_identity_issue(row)
        if len(codes) > 1 or codes & conflicting or issue:
            identity_issues.append({"row": number, "symbol": symbol, "codes": sorted(codes),
                                    "reason": issue or "同 C 号跨行矛盾、缺项或行内 C 号冲突"})
        if not symbol:
            missing_symbol.append(number)
        elif symbol in seen:
            raise ValueError(f"索引符号重复：{symbol}")
        else:
            seen[symbol] = known_text(row.get("footprint"))
    library_hash = sha256(path.read_bytes()).hexdigest()
    with AltiumIntLib.from_file(path) as library:
        if library.component_parse_error:
            raise ValueError("无法读取 IntLib 目录")
        actual = {}
        for item in library.components:
            if item.name in actual:
                raise ValueError(f"IntLib 符号重复：{item.name}")
            actual[item.name] = [m.name for m in item.models if m.model_type.upper() == "PCBLIB"]
    if sha256(path.read_bytes()).hexdigest() != library_hash:
        raise ValueError("对账期间 IntLib 已更新，请用当前配套版本重试")
    only_library = sorted(actual.keys() - seen.keys())
    only_index = sorted(seen.keys() - actual.keys())
    conflicts = sorted(name for name in seen.keys() & actual.keys() if seen[name] not in actual[name])
    return {
        "scope": "symbol_and_footprint_catalogue", "library_count": len(actual), "index_count": len(records),
        "consistent": bool(actual) and not (only_library or only_index or conflicts or missing_symbol or identity_issues),
        "identity_issue_count": len(identity_issues), "identity_issues": identity_issues[:limit],
        "library_sha256": library_hash,
        "library_only_count": len(only_library), "index_only_count": len(only_index),
        "missing_symbol_count": len(missing_symbol), "footprint_conflict_count": len(conflicts),
        "library_only": [{"symbol": key, "footprints": actual[key]} for key in only_library[:limit]],
        "index_only": only_index[:limit], "missing_symbol_rows": missing_symbol[:limit],
        "footprint_conflicts": [{"symbol": key, "index": seen[key], "library": actual[key]}
                                for key in conflicts[:limit]],
        "truncated": max(map(len, (only_library, only_index, conflicts, missing_symbol, identity_issues))) > limit,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("index", type=Path, help="用户明确提供的 UTF-8 JSON 索引路径")
    parser.add_argument("--audit-library", type=Path, help="与配套 IntLib 比对符号集合及索引指定的封装")
    parser.add_argument("--code", help="准确立创 C 号")
    parser.add_argument("--mpn", help="完整订购料号，忽略大小写")
    parser.add_argument("--group", help="准确分组名")
    parser.add_argument("--package", help="准确封装名")
    parser.add_argument("--brand", help="硬条件，要求准确品牌名")
    parser.add_argument("--preferred-brand", help="准确品牌名，优先显示满足硬条件的该品牌候选")
    parser.add_argument("--param", action="append", type=ParameterCondition.parse, default=[], metavar="条件")
    parser.add_argument("--limit", type=int, default=10, help="匹配项和待核实项各显示的最大条数")
    parser.add_argument("--reconcile", type=Path, help="批量复核阻容候选 JSON 的 C 号、完整 MPN、品牌和封装")
    args = parser.parse_args()
    fields = {key: getattr(args, key) for key in ("group", "package", "brand")}
    text_values = (args.mpn, *fields.values(), args.preferred_brand)
    if any(value is not None and known_text(value) is None for value in text_values):
        parser.error("筛选值需明确")
    if args.code is not None and not LCSC_CODE.fullmatch(args.code.strip()):
        parser.error("--code 需要准确的立创 C 号")
    has_filters = args.code or args.mpn or any(fields.values()) or args.param
    if args.reconcile is not None and (has_filters or args.preferred_brand is not None):
        parser.error("--reconcile 与单项或规格筛选分开调用")
    if args.audit_library and (args.reconcile or has_filters or args.preferred_brand):
        parser.error("--audit-library 单独核整库，与筛选或 --reconcile 分开")
    if args.reconcile is None and not has_filters and not args.audit_library:
        parser.error("至少提供一个料号或规格条件")
    if args.limit < 1:
        parser.error("--limit 必须大于 0")
    try:
        index = args.index.read_bytes()
        records = json.loads(index.decode("utf-8-sig"))
        if not isinstance(records, list) or any(not isinstance(part, dict) for part in records):
            raise ValueError("索引需要是由器件对象组成的 JSON 数组")
        if args.audit_library:
            result = compare_catalogue(args.audit_library, records, args.limit)
            result["index_sha256"] = sha256(index).hexdigest()
            if args.index.read_bytes() != index:
                raise ValueError("对账期间索引已更新，请用当前配套版本重试")
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0 if result["consistent"] else 1
        if args.reconcile is not None:
            raw = args.reconcile.read_bytes()
            payload = json.loads(raw.decode("utf-8-sig"))
            rows = payload.get("rows") if isinstance(payload, dict) else payload
            if not isinstance(rows, list) or not rows or any(not isinstance(row, dict) for row in rows):
                raise ValueError("候选清单需要非空器件数组或包含 rows 的对象")
            result = {"schema": "standard-passive-reconciliation-v1", "source": "local_passive_index",
                      "input_sha256": sha256(raw).hexdigest(), "index_sha256": sha256(index).hexdigest(),
                      "record_count": len(records),
                      **reconcile(records, rows)}
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
    except (OSError, ValueError, ImportError, RuntimeError) as exc:
        print(f"无法完成标准库查询：{exc}", file=sys.stderr)
        return 2 if args.audit_library else 1
    result = query(records, code=known_text(args.code), mpn=known_text(args.mpn),
                   fields={key: known_text(value) for key, value in fields.items()},
                   conditions=args.param, limit=args.limit, preferred_brand=known_text(args.preferred_brand))
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
