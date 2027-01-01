"""Offline IFC handover checks."""

import argparse
import csv
import json
import re
from collections import defaultdict
from html import escape
from pathlib import Path

import ifcopenshell
from ifcopenshell.util.element import get_material, get_pset

COLUMNS = ("level", "guid", "field", "finding", "before", "after", "reason")
UNKNOWN = "[unknown]"
MISSING = "[missing]"
ABSENT = "[no element]"


def read_value(element, field):
    if element is None:
        return ABSENT
    try:
        if field == "Material":
            mat = get_material(element, should_inherit=True)
            if mat is None:
                return MISSING
            # A layer set is assigned even when it has no simple name.
            return "assigned:" + mat.is_a() + ":" + (getattr(mat, "Name", None) or "")
        if "." in field:
            group, key = field.split(".", 1)
            props = get_pset(element, group, psets_only=True, should_inherit=True)
            if props is None or key not in props:
                return MISSING
            value = props[key]
        elif field == "Class":
            value = element.is_a()
        else:
            value = getattr(element, field)
        if value is None or (isinstance(value, str) and not value.strip()):
            return MISSING
        if type(value) in (str, bool, int, float):
            return json.dumps(value, ensure_ascii=False)
    except (AttributeError, RuntimeError, TypeError, ValueError, KeyError, IndexError):
        pass
    return UNKNOWN


def index(model):
    result = defaultdict(list)
    for item in model.by_type("IfcElement"):
        result[item.GlobalId or ""].append(item)
    return result


def valid_field(key):
    return isinstance(key, str) and (
        key == "Material"
        or (re.fullmatch(r"[^.]+\..+", key) and key.split(".", 1)[1] != "id")
    )


def compare(old, new, required, rules=None, exceptions=()):
    if rules is None:
        rules = {"IfcElement": ["Material"]}
    if not isinstance(rules, dict) or not rules:
        raise ValueError("Expected class rules")
    matches = {}
    for cls, keys in rules.items():
        if not isinstance(keys, list) or not keys or not all(map(valid_field, keys)):
            raise ValueError("Invalid rule")
        entity = ifcopenshell.ifcopenshell_wrapper.schema_by_name(
            new.schema_identifier
        ).declaration_by_name(cls)
        if entity.name() != cls:
            raise ValueError("Check class capitalization")
        while entity and entity.name() != "IfcElement":
            entity = entity.supertype()
        if not entity:
            raise ValueError("Expected IfcElement subclass")
        matches[cls] = len(new.by_type(cls))
    if not isinstance(exceptions, (list, tuple)):
        raise ValueError("Expected an array of exceptions")
    waivers = {}
    for item in exceptions:
        if set(item) != {"guid", "field", "finding", "reason"} or not all(
            isinstance(v, str) and v.strip() for v in item.values()
        ):
            raise ValueError("Incomplete exception")
        key = item["guid"], item["field"], item["finding"]
        if key in waivers or key[2] != "persistent" or not valid_field(key[1]):
            raise ValueError("Only unique persistent exceptions allowed")
        waivers[key] = item["reason"]
    counts = dict(added=0, removed=0, changed=0, ambiguous=0)
    left, right = index(old), index(new)
    rows = []

    def add(level, field, finding, before, after):
        reason = waivers.pop((guid, field, finding), "")
        rows.append(
            dict(
                zip(
                    COLUMNS,
                    (
                        "waived" if reason else level,
                        guid,
                        field,
                        finding,
                        before,
                        after,
                        reason,
                    ),
                )
            )
        )

    for guid in sorted(left.keys() | right.keys()):
        a, b = left[guid], right[guid]
        if max(len(a), len(b)) > 1 or not re.fullmatch(r"[0-3][0-9A-Za-z_$]{21}", guid):
            counts["ambiguous"] += 1
            ids = lambda items: ", ".join("#" + str(e.id()) for e in items)
            issue = "duplicate" if max(len(a), len(b)) > 1 and guid else "invalid"
            add("error", "GlobalId", issue, ids(a), ids(b))
            continue
        x, y = next(iter(a), None), next(iter(b), None)
        if not x or not y:
            counts["added" if y else "removed"] += 1
            add(
                "info",
                "Element",
                "added" if y else "removed",
                read_value(x, "Class"),
                read_value(y, "Class"),
            )
        if not y:
            continue
        fields = required + [
            k for cls, keys in rules.items() if y.is_a(cls) for k in keys
        ]
        changed = False
        for field in dict.fromkeys(
            ["Class", "Name", "Description", "Tag", "Material", *fields]
        ):
            prev, curr = read_value(x, field), read_value(y, field)
            if x and prev != curr and UNKNOWN not in (prev, curr):
                changed = True
            if curr == UNKNOWN or prev == UNKNOWN:
                add("unknown", field, "unresolved", prev, curr)
            if curr == MISSING and field in fields:
                reason = {
                    MISSING: "persistent",
                    ABSENT: "missing on addition",
                    UNKNOWN: "missing; baseline unknown",
                }.get(prev, "lost")
                add("error", field, reason, prev, curr)
            elif x and prev != curr and UNKNOWN not in (prev, curr):
                add(
                    "info",
                    field,
                    "changed" if prev != MISSING else "filled",
                    prev,
                    curr,
                )
        counts["changed"] += int(changed)
    for guid, field, finding in sorted(waivers):
        add("unknown", field, "unused exception", "", "")
    guid = ""
    for cls, n in matches.items():
        if not n:
            add("unknown", cls, "no rule targets", "", "0")
    if not left or not right:
        add("error", "IfcElement", "empty scope", str(len(left)), str(len(right)))
    levels = {r["level"] for r in rows}
    status = "FAIL" if "error" in levels else "WARN" if "unknown" in levels else "PASS"
    return {
        "status": status,
        "summary": counts,
        "rules": rules,
        "targets": matches,
        "before_elements": sum(map(len, left.values())),
        "after_elements": sum(map(len, right.values())),
        "required": required,
        "rows": rows,
    }


def safe_cell(value):
    return "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value


def report(data, folder):
    folder.mkdir(parents=True, exist_ok=False)
    rows = data["rows"]
    (folder / "report.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2), encoding="utf8"
    )
    with (folder / "report.csv").open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(COLUMNS)
        for row in rows:
            writer.writerow(safe_cell(row[k]) for k in COLUMNS)
    page = [
        "<!doctype html><meta charset=utf-8><title>IFC Loss</title>",
        "<style>body{font:16px system-ui;margin:4%;color:#16304a}table{border-collapse:collapse;width:100%}"
        "th,td{text-align:left;padding:.65em;border-bottom:1px solid #ccd}th{background:#16304a;color:white}"
        ".error{background:#ffe5dd}.unknown{background:#fff3be}td{white-space:pre-wrap}</style>",
        "<style>h1{font-size:30px}b{color:white;background:#196553;padding:6px 12px;border-radius:6px}"
        ".FAIL{background:#a73423}.WARN{background:#865600}section{font-size:20px;padding:18px;background:#edf4fa}"
        "p{line-height:1.6}td:nth-child(2){font-family:monospace}</style>",
        f'<h1><b class="{data["status"]}">{data["status"]}</b> &nbsp; IFC Loss · {data["before_elements"]} → {data["after_elements"]} elements</h1>',
        "<section>"
        + " &nbsp; · &nbsp; ".join(f"{v} {k}" for k, v in data["summary"].items())
        + "</section>",
        "<p>"
        + "<br>".join(
            escape(f"{c} ({data['targets'][c]}): {', '.join(keys)}")
            for c, keys in data["rules"].items()
        )
        + (
            "<br>All: " + escape(", ".join(data["required"]))
            if data["required"]
            else ""
        )
        + "</p>",
        " · ".join(
            f"{sum(r['level'] == level for r in rows)} {level}"
            for level in ("error", "unknown", "waived", "info")
        ),
        "<table><tr>" + "".join(f"<th>{k}</th>" for k in COLUMNS) + "</tr>",
    ]
    for row in rows:
        page.append(
            f'<tr class="{row["level"]}">'
            + "".join(f"<td>{escape(row[k])}</td>" for k in COLUMNS)
            + "</tr>"
        )
    (folder / "report.html").write_text("".join(page) + "</table>", encoding="utf8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before", type=Path)
    parser.add_argument("after", type=Path)
    parser.add_argument("--require", action="append", default=[], metavar="Pset.Key")
    parser.add_argument("--out", required=True, type=Path, help="new report directory")
    parser.add_argument(
        "--rules", type=Path, help="class rules JSON replacing default material check"
    )
    parser.add_argument(
        "--exceptions", type=Path, help="reviewed persistent exceptions JSON"
    )
    args = parser.parse_args()
    if any(
        not re.fullmatch(r"[^.]+\..+", key) or key.split(".", 1)[1] == "id"
        for key in args.require
    ):
        parser.error("Expected Pset.Key (id is reserved)")
    try:
        models = []
        for path in (args.before, args.after):
            if path.suffix.lower() != ".ifc" or not path.is_file():
                parser.error("Expected two local .ifc files")
            models.append(ifcopenshell.open(str(path)))
        rules = (
            json.loads(args.rules.read_text(encoding="utf8")) if args.rules else None
        )
        if args.rules and not rules:
            parser.error("Empty rules")
        exceptions = (
            json.loads(args.exceptions.read_text(encoding="utf8"))
            if args.exceptions
            else []
        )
        data = compare(*models, list(dict.fromkeys(args.require)), rules, exceptions)
        report(data, args.out)
    except Exception as exc:
        parser.error(
            f"Cannot read models or create new output directory ({type(exc).__name__})"
        )
    print(data["status"], data["summary"], args.out / "report.html")
    return {"PASS": 0, "FAIL": 1, "WARN": 3}[data["status"]]
