"""A small Markdown-to-HTML converter for the briefs this package writes (headings, lists, tables,
block quotes, bold/italic/code, <details>). Not a general Markdown implementation."""
from __future__ import annotations

import html
import re


def _inline(text: str) -> str:
    out = html.escape(text, quote=False)
    out = re.sub(r"`([^`]+)`", r"<code>\1</code>", out)
    out = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", out)
    out = re.sub(r"(?<![*\w])\*([^*\n]+)\*(?![*\w])", r"<em>\1</em>", out)
    return out


def render(md: str) -> str:
    lines = md.splitlines()
    out: list[str] = []
    i = 0
    list_stack: list[int] = []

    def close_lists(to: int = 0):
        while len(list_stack) > to:
            out.append("</li></ul>")
            list_stack.pop()

    para: list[str] = []

    def flush_para():
        if para:
            out.append("<p>" + "<br>".join(_inline(p) for p in para) + "</p>")
            para.clear()

    while i < len(lines):
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            flush_para()
            close_lists()
            i += 1
            continue
        fold = re.fullmatch(r"<details><summary>(.*)</summary>", stripped)
        if fold or stripped == "</details>":
            # the only raw HTML allowed through, and only in the exact shape report.py writes it;
            # anything else that looks like a tag is escaped like ordinary text
            flush_para(); close_lists()
            out.append(f"<details><summary>{_inline(fold.group(1))}</summary>" if fold else "</details>")
            i += 1
            continue
        m = re.match(r"^(#{1,4})\s+(.*)$", stripped)
        if m:
            flush_para(); close_lists()
            n = len(m.group(1))
            out.append(f"<h{n}>{_inline(m.group(2))}</h{n}>")
            i += 1
            continue
        if stripped == "---":
            flush_para(); close_lists()
            out.append("<hr>")
            i += 1
            continue
        if stripped.startswith("|") and i + 1 < len(lines) and re.match(r"^\|[\s:|-]+\|$", lines[i + 1].strip()):
            flush_para(); close_lists()
            split = lambda s: [c.strip().replace("\\|", "|") for c in re.split(r"(?<!\\)\|", s.strip().strip("|"))]  # noqa: E731
            head = split(stripped)
            out.append('<div class="tw"><table><thead><tr>' + "".join(f"<th>{_inline(c)}</th>" for c in head) + "</tr></thead><tbody>")
            i += 2
            while i < len(lines) and lines[i].strip().startswith("|"):
                out.append("<tr>" + "".join(f"<td>{_inline(c)}</td>" for c in split(lines[i])) + "</tr>")
                i += 1
            out.append("</tbody></table></div>")
            continue
        if stripped.startswith(">"):
            flush_para(); close_lists()
            out.append("<blockquote>" + _inline(stripped.lstrip("> ").strip()) + "</blockquote>")
            i += 1
            continue
        m = re.match(r"^(\s*)(?:[-*]|\d+\.)\s+(.*)$", line)
        if m:
            flush_para()
            depth = len(m.group(1)) // 2 + 1
            if depth > len(list_stack):
                while depth > len(list_stack):
                    out.append("<ul><li>")
                    list_stack.append(1)
                out.append(_inline(m.group(2)))
            else:
                close_lists(depth)
                out.append("</li><li>" + _inline(m.group(2)))
            i += 1
            continue
        close_lists()
        para.append(stripped)
        i += 1
    flush_para()
    close_lists()
    return "\n".join(out)


PAGE_CSS = """
:root{--bg:#fbfaf7;--fg:#1f2421;--muted:#5d6661;--line:#dcdad2;--card:#ffffff;--accent:#2f6b4f;--warn:#9a5b00;--bad:#a12a2a}
@media (prefers-color-scheme: dark){:root:not([data-theme="light"]){--bg:#161a18;--fg:#e9ece9;--muted:#a3ada7;--line:#2e3632;--card:#1e2421;--accent:#7fc7a2;--warn:#e0a94f;--bad:#ef8b8b}}
:root[data-theme="dark"]{--bg:#161a18;--fg:#e9ece9;--muted:#a3ada7;--line:#2e3632;--card:#1e2421;--accent:#7fc7a2;--warn:#e0a94f;--bad:#ef8b8b}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.55 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1100px;margin:0 auto;padding:24px 16px 64px}
h1{font-size:1.6rem;line-height:1.25;margin:0 0 12px}h2{font-size:1.2rem;margin:32px 0 10px;padding-top:16px;border-top:1px solid var(--line)}
h3{font-size:1.02rem;margin:22px 0 8px}p{margin:8px 0}a{color:var(--accent)}
code{background:var(--card);border:1px solid var(--line);border-radius:4px;padding:1px 5px;font-size:.88em}
blockquote{margin:12px 0;padding:10px 14px;border-left:4px solid var(--accent);background:var(--card)}
ul{padding-left:22px;margin:6px 0}li{margin:3px 0}
.tw{overflow-x:auto;margin:10px 0;border:1px solid var(--line);border-radius:8px;background:var(--card)}
table{border-collapse:collapse;width:100%;font-size:.88rem;font-variant-numeric:tabular-nums}
th,td{padding:7px 10px;text-align:left;border-bottom:1px solid var(--line);vertical-align:top}
th{font-weight:600;color:var(--muted);white-space:nowrap}tr:last-child td{border-bottom:0}
details{margin:10px 0;padding:10px 14px;border:1px solid var(--line);border-radius:8px;background:var(--card)}summary{cursor:pointer;font-weight:600}
hr{border:0;border-top:1px solid var(--line);margin:28px 0}
.card{border:1px solid var(--line);border-radius:10px;background:var(--card);padding:16px;margin:14px 0}
.drop{border:2px dashed var(--line);border-radius:12px;padding:34px 16px;text-align:center;color:var(--muted);cursor:pointer}
.drop.over{border-color:var(--accent);color:var(--fg)}
.ok{color:var(--accent)}.warn{color:var(--warn)}.bad{color:var(--bad)}.muted{color:var(--muted)}
button,textarea{font:inherit}textarea{width:100%;min-height:84px;padding:10px;border:1px solid var(--line);border-radius:8px;background:var(--bg);color:var(--fg)}
button{padding:9px 16px;border-radius:8px;border:1px solid var(--accent);background:var(--accent);color:var(--bg);cursor:pointer}
#log div{padding:6px 0;border-bottom:1px solid var(--line);white-space:pre-wrap;overflow-wrap:anywhere}
nav{display:flex;gap:14px;flex-wrap:wrap;margin:0 0 18px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(250px,1fr));gap:14px}
.grid .card{margin:0}.grid h3{margin:0 0 2px}
.banner{border-left:4px solid var(--warn)}
"""


def page(title: str, body: str, lang: str = "en") -> str:
    return (f'<!doctype html><html lang="{html.escape(lang)}"><head><meta charset="utf-8">'
            f'<meta name="viewport" content="width=device-width, initial-scale=1"><title>{html.escape(title)}</title>'
            f"<style>{PAGE_CSS}</style></head><body><main>{body}</main></body></html>")
