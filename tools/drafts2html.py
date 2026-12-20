#!/usr/bin/env python3
"""content/drafts/*.txt（簡易記法）→ content/articles/<slug>.html に変換する。

記法:
  @@ slug             … 記事の開始
  title: / cat: / type: / kw: / desc: / lead: / rel: (カンマ区切りslug)
  ---                 … ここから本文
  ## 見出し            … h2（idは自動）   ### 小見出し … h3
  | a | b |           … 表（1行目が見出し。「|>」で始まる行はキャプション）
  - 項目              … 箇条書き      1) 項目 … 番号付き
  > 見出し :: 本文      … ステップ（手順の連番ブロック）
  Q: 質問 / A: 答え    … Q&A
  !note 見出し :: 本文  … 注意・専門家への橋渡し
  !point 見出し :: 本文 … 補足ポイント
  [[slug]] [[slug|テキスト]] … 内部リンク（存在チェックあり）  **強調**
"""
import re, json, sys, html
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DRAFTS, OUT = ROOT / "content" / "drafts", ROOT / "content" / "articles"
DATE = "2026-12-20"


def parse_all():
    arts = []
    for f in sorted(DRAFTS.glob("*.txt")):
        for block in f.read_text(encoding="utf-8").split("\n@@ ")[0:]:
            block = block.strip()
            if not block:
                continue
            if block.startswith("@@ "):
                block = block[3:]
            head, _, body = block.partition("\n---\n")
            lines = head.splitlines()
            a = {"slug": lines[0].strip(), "rel": []}
            for ln in lines[1:]:
                k, _, v = ln.partition(":")
                k, v = k.strip(), v.strip()
                if k == "rel":
                    a["rel"] = [s.strip() for s in v.split(",") if s.strip()]
                elif k:
                    a[k] = v
            a["body_src"] = body
            arts.append(a)
    return arts


def existing_titles():
    t = {}
    for f in OUT.glob("*.html"):
        m = re.match(r"\s*<!--META\s*(\{.*?\})\s*-->", f.read_text(encoding="utf-8"), re.S)
        if m:
            t[f.stem] = json.loads(m.group(1))["title"]
    return t


def inline(s, titles, errs, slug, raw=False):
    if not raw:
        s = html.escape(s, quote=False)
    def link(m):
        target, _, text = m.group(1).partition("|")
        if target not in titles:
            errs.append(f"{slug}: link to missing [{target}]")
            return text or target
        return f'<a href="{target}.html">{text or titles[target]}</a>'
    s = re.sub(r"\[\[([^\]]+)\]\]", link, s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<strong>\1</strong>", s)
    return s


def render(src, titles, errs, slug):
    out, i, n = [], 0, 0
    L = src.strip().splitlines()
    while i < len(L):
        ln = L[i].rstrip()
        if not ln.strip():
            i += 1; continue
        if ln.startswith("## "):
            n += 1
            out.append(f'<h2 id="s{n}">{inline(ln[3:], titles, errs, slug)}</h2>'); i += 1
        elif ln.startswith("### "):
            out.append(f"<h3>{inline(ln[4:], titles, errs, slug)}</h3>"); i += 1
        elif ln.startswith("|"):
            rows, cap = [], ""
            while i < len(L) and L[i].startswith("|"):
                if L[i].startswith("|>"):
                    cap = L[i][2:].strip()
                elif not re.match(r"^\|[\s\-:|]+\|$", L[i]):
                    rows.append([c.strip() for c in L[i].strip().strip("|").split("|")])
                i += 1
            ncol = len(rows[0])
            narrow = " narrow" if ncol <= 2 else ""
            t = [f'<div class="tbl{narrow}"><table>' + (f"<caption>{inline(cap, titles, errs, slug)}</caption>" if cap else "")]
            t.append("<thead><tr>" + "".join(f"<th>{inline(c, titles, errs, slug)}</th>" for c in rows[0]) + "</tr></thead><tbody>")
            for r in rows[1:]:
                cells = [f"<th>{inline(r[0], titles, errs, slug)}</th>"] + [f"<td>{inline(c, titles, errs, slug)}</td>" for c in r[1:]]
                t.append("<tr>" + "".join(cells) + "</tr>")
            t.append("</tbody></table></div>")
            if ncol >= 3:
                t.append('<p class="scrollhint">表は横にスクロールできます。</p>')
            out.append("".join(t))
        elif ln.startswith("- "):
            items = []
            while i < len(L) and L[i].startswith("- "):
                items.append(f"<li>{inline(L[i][2:], titles, errs, slug)}</li>"); i += 1
            out.append("<ul>" + "".join(items) + "</ul>")
        elif re.match(r"^\d+\) ", ln):
            items = []
            while i < len(L) and re.match(r"^\d+\) ", L[i]):
                items.append(f"<li>{inline(re.sub(r'^\d+\) ', '', L[i]), titles, errs, slug)}</li>"); i += 1
            out.append("<ol>" + "".join(items) + "</ol>")
        elif ln.startswith("> "):
            items = []
            while i < len(L) and L[i].startswith("> "):
                h, _, b = L[i][2:].partition("::")
                items.append(f"<li><h3>{inline(h.strip(), titles, errs, slug)}</h3><p>{inline(b.strip(), titles, errs, slug)}</p></li>"); i += 1
            out.append('<ol class="steps">' + "".join(items) + "</ol>")
        elif ln.startswith("Q: "):
            qa = []
            while i < len(L) and (L[i].startswith("Q: ") or L[i].startswith("A: ")):
                if L[i].startswith("Q: "):
                    qa.append(f'<p class="q">{inline(L[i][3:], titles, errs, slug)}</p>')
                else:
                    qa.append(f'<div class="a"><p>{inline(L[i][3:], titles, errs, slug)}</p></div>')
                i += 1
            out.append('<div class="qa">' + "".join(qa) + "</div>")
        elif ln.startswith("!note ") or ln.startswith("!point "):
            kind = "note" if ln.startswith("!note ") else "point"
            h, _, b = ln.split(" ", 1)[1].partition("::")
            out.append(f'<div class="{kind}"><span class="nh">{inline(h.strip(), titles, errs, slug)}</span><p>{inline(b.strip(), titles, errs, slug)}</p></div>'); i += 1
        else:
            out.append(f"<p>{inline(ln, titles, errs, slug)}</p>"); i += 1
    return "\n".join(out)


def main():
    drafts = parse_all()
    titles = existing_titles()
    for a in drafts:
        titles[a["slug"]] = a["title"]
    errs, seen = [], set()
    for a in drafts:
        if a["slug"] in seen:
            errs.append(f"duplicate slug {a['slug']}")
        seen.add(a["slug"])
        for k in ("title", "cat", "type", "kw", "desc", "lead"):
            if k not in a:
                errs.append(f"{a['slug']}: missing {k}")
        for r in a["rel"]:
            if r not in titles:
                errs.append(f"{a['slug']}: rel to missing [{r}]")
        body = render(a["body_src"], titles, errs, a["slug"])
        if "<table" not in body and 'class="steps"' not in body:
            errs.append(f"{a['slug']}: no table/diagram")
        meta = {"title": a["title"], "category": a["cat"], "type": a["type"], "published": a.get("published", DATE), "updated": a.get("updated", a.get("published", DATE)),
                "description": a["desc"], "lead": inline(a["lead"], titles, errs, a["slug"], raw=True), "related": a["rel"],
                "keyword": a["kw"], "depth": a.get("depth", "base")}
        (OUT / f"{a['slug']}.html").write_text(f"<!--META {json.dumps(meta, ensure_ascii=False)} -->\n{body}\n", encoding="utf-8")
    print(f"{len(drafts)} drafts converted")
    if errs:
        print("\n".join(errs)); sys.exit(1)


if __name__ == "__main__":
    main()
