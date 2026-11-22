#!/usr/bin/env python3
"""Checks for the language layer (see docs/07-languages.md).

  python3 tools/i18n_check.py english SANDBOX GOLDEN     the English reports are byte for byte what they were
  python3 tools/i18n_check.py pseudo SANDBOX [--path P]  nothing but the wording depends on the language, and
                                                         a list of text that cannot be translated yet
  python3 tools/i18n_check.py keys [--dump DIR]          every text in the code has a translation in every catalogue

SANDBOX is a throwaway workspace: python3 -m adlab demo --dir /tmp/x --end 2026-11-16
GOLDEN is a copy of its reports/<date>/ folder taken before the change being checked.
"""
from __future__ import annotations

import argparse
import ast
import json
import re
import sys
from pathlib import Path
from string import Formatter

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from adlab import analyze, config, db, i18n, report  # noqa: E402

WEB = ROOT / "adlab" / "web"
WORD = re.compile(r"[A-Za-z]{3,}")
# Calls whose literal arguments are texts to translate: {function name: positions of those arguments}.
PY_CALLS = {"_": (0,), "N_": (0,), "n_": (0, 1), "plural": (1, 2)}
JS_ONE = re.compile(r"""(?<![\w$.])(?:tx|Tx|Hx)\(\s*(?P<q>['"])(?P<a>(?:\\.|(?!(?P=q)).)*)(?P=q)""", re.S)
JS_TWO = re.compile(r"""(?<![\w$.])(?P<f>txn|Txn|txc|Txc)\(\s*(?P<q>['"])(?P<a>(?:\\.|(?!(?P=q)).)*)(?P=q)\s*,\s*(?P<r>['"])(?P<b>(?:\\.|(?!(?P=r)).)*)(?P=r)""", re.S)


# ---------------------------------------------------------------- the texts in the code

def python_keys() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    for path in sorted((ROOT / "adlab").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            name = node.func.id if isinstance(node.func, ast.Name) else node.func.attr if isinstance(node.func, ast.Attribute) else None
            for i in PY_CALLS.get(name, ()):
                if i < len(node.args) and isinstance(node.args[i], ast.Constant) and isinstance(node.args[i].value, str):
                    found.setdefault(node.args[i].value, []).append(f"{path.relative_to(ROOT)}:{node.lineno}")
    import tomllib
    for i, rule in enumerate(tomllib.loads((ROOT / "config" / "compliance.toml").read_text(encoding="utf-8")).get("rule", []), 1):
        for field in ("why", "suggest"):  # the copy-compliance rules explain themselves to the buyer
            if rule.get(field):
                found.setdefault(rule[field], []).append(f"config/compliance.toml:{rule.get('id', i)}")
    choices = json.loads((WEB / "requirements.json").read_text(encoding="utf-8")).get("tentative", [])
    for q in choices:  # the open design choices are shown on the Feedback page
        for field in ("title", "choice", "alternative"):
            if q.get(field):
                found.setdefault(q[field], []).append(f"adlab/web/requirements.json:{q['id']}")
    return found


def _js_text(raw: str) -> str:
    return json.loads('"' + re.sub(r"\\'", "'", raw).replace('"', '\\"').replace('\\\\"', '\\"') + '"') if "\\" in raw else raw


def js_keys() -> dict[str, list[str]]:
    found: dict[str, list[str]] = {}
    shell = (WEB / "index.html").read_text(encoding="utf-8")
    for m in re.finditer(r'data-t(?:-label)?="([^"]+)"', shell):
        found.setdefault(m[1].replace("&amp;", "&"), []).append(f"adlab/web/index.html:{shell.count(chr(10), 0, m.start()) + 1}")
    for path in sorted(WEB.glob("*.js")):
        src = path.read_text(encoding="utf-8")
        line = lambda m: f"{path.relative_to(ROOT)}:{src.count(chr(10), 0, m.start()) + 1}"  # noqa: E731
        for m in JS_ONE.finditer(src):
            found.setdefault(_js_text(m["a"]), []).append(line(m))
        for m in JS_TWO.finditer(src):
            a, b = _js_text(m["a"]), _js_text(m["b"])
            if m["f"] in ("txc", "Txc"):     # txc('context', 'text'): the same English word, translated per use
                found.setdefault(f"{a}|{b}", []).append(line(m))
            else:                            # txn('one', 'many', n)
                found.setdefault(a, []).append(line(m))
                found.setdefault(b, []).append(line(m))
    return found


def fields(text: str, js: bool) -> list:
    if js:
        return sorted(re.findall(r"\{(\w+)\}", text))
    try:
        return sorted((f, s or "", c or "") for _, f, s, c in Formatter().parse(text) if f is not None)
    except ValueError:
        return ["<unbalanced braces>"]


def check_keys(dump: str | None) -> int:
    problems = 0
    sources = {"python": (python_keys(), i18n.LOCALE, False), "pages": (js_keys(), WEB / "lang", True)}
    if dump:
        Path(dump).mkdir(parents=True, exist_ok=True)
        for kind, (keys, _, _) in sources.items():
            (Path(dump) / f"{kind}.json").write_text(json.dumps(keys, indent=1, ensure_ascii=False), encoding="utf-8")
        print(f"texts written to {dump}: " + ", ".join(f"{k} {len(v[0])}" for k, v in sources.items()))
    for code in i18n.LANGUAGES:
        if code == i18n.DEFAULT:
            continue
        for kind, (keys, folder, js) in sources.items():
            path = folder / f"{code}.json"
            cat = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
            # an empty translation is right only for glue made of spaces (Chinese writes no space between sentences)
            missing = [k for k in keys if k not in cat or (cat[k] == "" and k.strip())]
            unused = [k for k in cat if k not in keys]
            # a translation may leave a placeholder out only where the plural form makes it redundant ("{n}")
            wrong = [k for k in keys if cat.get(k) and fields(k.split("|", 1)[-1] if js and "|" in k else k, js) != fields(cat[k], js)
                     and set(fields(cat[k], js)) - set(fields(k, js))]
            lost = [k for k in keys if cat.get(k) and set(fields(k, js)) - set(fields(cat[k], js)) - ({"n"} if js else {("n", "", "")})]
            print(f"{code} {kind}: {len(keys)} texts, {len(missing)} without a translation, {len(unused)} no longer used, "
                  f"{len(wrong) + len(lost)} with different placeholders")
            for label, items in (("no translation", missing), ("not used", unused), ("placeholder the English does not have", wrong),
                                 ("placeholder lost", lost)):
                for k in items[:12]:
                    print(f"    {label}: {k[:110]!r}" + (f"  ({keys[k][0]})" if k in keys else ""))
                if len(items) > 12:
                    print(f"    … and {len(items) - 12} more with {label}")
            problems += len(missing) + len(unused) + len(wrong) + len(lost)
    return 1 if problems else 0


# ---------------------------------------------------------------- the analysis in the test language

def _load(sandbox: str, day: str | None):
    cfg = config.load(sandbox)
    if not (cfg.root / ".adlab-demo").exists():
        sys.exit(f"{cfg.root} is not a throwaway sandbox (no .adlab-demo marker). Build one with `python3 -m adlab demo --dir …`.")
    folders = sorted(p.name for p in cfg.reports.iterdir() if p.is_dir() and any(p.glob("*.facts.json")))
    return cfg, db.connect(cfg.db_path), day or folders[-1]


def _normal(result: dict) -> dict:
    return json.loads(json.dumps(result, default=report._jsonable, ensure_ascii=False))


def _walk(node, path=""):
    if isinstance(node, dict):
        for k, v in node.items():
            yield from _walk(v, f"{path}.{k}" if path else k)
    elif isinstance(node, list):
        for i, v in enumerate(node):
            yield from _walk(v, f"{path}[{i}]")
    else:
        yield path, node


def check_english(sandbox: str, golden: str, day: str | None) -> int:
    cfg, con, day = _load(sandbox, day)
    try:
        report.write_all(cfg, analyze.run_all(cfg, con, day))
    finally:
        con.close()
    bad = 0
    for g in sorted(Path(golden).iterdir()):
        if not g.is_file():
            continue
        now = cfg.reports / day / g.name
        a, b = g.read_text(encoding="utf-8").splitlines(), (now.read_text(encoding="utf-8").splitlines() if now.exists() else [])
        if a != b:
            bad += 1
            i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            print(f"CHANGED {g.name} line {i + 1}\n    was: {a[i][:230] if i < len(a) else '<end>'}\n    now: {b[i][:230] if i < len(b) else '<end>'}")
    print("English output unchanged." if not bad else f"{bad} file(s) changed in English.")
    return 1 if bad else 0


def check_pseudo(sandbox: str, day: str | None, prefix: str | None, limit: int) -> int:
    cfg, con, day = _load(sandbox, day)
    try:
        en = analyze.run_all(cfg, con, day, store=False)
        with i18n.use(i18n.PSEUDO):
            xx = analyze.run_all(cfg, con, day, store=False)
            briefs_xx = {a["buyer"]["id"]: report.buyer_brief(a) for a in xx["analyses"]}
            team_xx = report.team_summary(xx, cfg)
        briefs_en = {a["buyer"]["id"]: report.buyer_brief(a) for a in en["analyses"]}
    finally:
        con.close()
    en_n, xx_n = _normal(en), _normal(xx)
    keep = lambda path: not prefix or re.sub(r"^analyses\[\d+\]\.", "", path).startswith(prefix)  # noqa: E731

    # 1. take the accents off again: what is left must be the English analysis, number for number
    en_leaves, xx_leaves = dict(_walk(en_n)), dict(_walk(xx_n))
    logic = [(p, en_leaves.get(p), v) for p, v in xx_leaves.items()
             if (i18n.plain(v) if isinstance(v, str) else v) != en_leaves.get(p, "<absent>")]
    logic += [(p, v, "<absent>") for p, v in en_leaves.items() if p not in xx_leaves]
    logic = [x for x in logic if keep(x[0])]
    print(f"== depends on the language beyond its wording: {len(logic)}")
    for p, a, b in logic[:limit]:
        print(f"  {p}\n      English: {str(a)[:200]!r}\n      test language, accents removed: {(i18n.plain(b) if isinstance(b, str) else b)!r:.200}")
    brief_diffs = 0
    for bid, text in list(briefs_xx.items()) + [("team", team_xx)]:
        want = briefs_en[bid] if bid != "team" else report.team_summary(en, cfg)
        got = i18n.plain(text)
        if got != want and not prefix:
            brief_diffs += 1
            a, b = want.splitlines(), got.splitlines()
            i = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
            print(f"  brief {bid} line {i + 1}\n      English: {a[i][:200] if i < len(a) else '<end>'}\n      test language, accents removed: {b[i][:200] if i < len(b) else '<end>'}")

    # 2. plain letters that survived: text that never went through _()
    data = {v for v in xx_leaves.values() if isinstance(v, str) and len(v) >= 3 and v in en_leaves.values()}
    strip = sorted(data, key=len, reverse=True)

    def leftover(text: str) -> str:
        for token in strip:
            text = text.replace(token, " ")
        return " ".join(WORD.findall(text))

    whole: dict[str, list] = {}
    part: dict[str, list] = {}
    for p, v in xx_leaves.items():
        if not isinstance(v, str) or not keep(p) or not WORD.search(v):
            continue
        shape = re.sub(r"\[\d+\]", "[]", re.sub(r"^analyses\[\d+\]\.", "", p))
        if v == en_leaves.get(p):
            whole.setdefault(shape, []).append(v)
        elif leftover(v):
            part.setdefault(shape, []).append((leftover(v), v))
    print(f"\n== identical in both languages (names, codes and choices are fine here; sentences and labels are not): {len(whole)} places")
    for shape, values in sorted(whole.items()):
        distinct = list(dict.fromkeys(values))
        print(f"  {shape}  ×{len(values)}: " + " | ".join(repr(v[:60]) for v in distinct[:6]) + (" …" if len(distinct) > 6 else ""))
    print(f"\n== translated, but with plain words inside (a piece that was put in untranslated): {len(part)} places")
    for shape, values in sorted(part.items()):
        words, sample = values[0]
        print(f"  {shape}  ×{len(values)}: plain words {words[:80]!r}\n      in {sample[:200]!r}")
    if not prefix:
        lines = [(leftover(line), line) for text in list(briefs_xx.values()) + [team_xx] for line in text.splitlines()]
        lines = list(dict.fromkeys((re.sub(r"\d+", "0", w), s) for w, s in lines if w))
        seen = {}
        for w, s in lines:
            seen.setdefault(w, s)
        print(f"\n== brief documents: {len(seen)} kinds of line with plain words")
        for w, s in list(seen.items())[:limit * 3]:
            print(f"  {w[:70]!r}  in  {s[:150]!r}")
    return 1 if logic or brief_diffs else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    e = sub.add_parser("english"); e.add_argument("sandbox"); e.add_argument("golden"); e.add_argument("--date")
    p = sub.add_parser("pseudo"); p.add_argument("sandbox"); p.add_argument("--date"); p.add_argument("--path")
    p.add_argument("--limit", type=int, default=40)
    k = sub.add_parser("keys"); k.add_argument("--dump")
    a = ap.parse_args()
    if a.cmd == "english":
        return check_english(a.sandbox, a.golden, a.date)
    if a.cmd == "pseudo":
        return check_pseudo(a.sandbox, a.date, a.path, a.limit)
    return check_keys(a.dump)


if __name__ == "__main__":
    sys.exit(main())
