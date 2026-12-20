#!/usr/bin/env python3
"""終活新聞 公開前チェック。build.py の後に実行する。

    python3 tools/check.py

エラーがあれば一覧を出して終了コード1で終わる（警告だけなら0）。
チェック内容:
  - dist/ 内のリンク・画像の参照先がすべて存在する
  - ページ内アンカー（#id）が存在する
  - 構造化データ（JSON-LD）がJSONとして正しい
  - すべての記事に title / description / h1 / パンくず / 著者ボックスがある
  - すべての記事に、他の記事の本文からのリンクが1本以上ある
  - 記事に表・手順・図解のいずれかがある
  - description の長さ（警告）、本文中の内部リンク数（警告）、TOPの画像枠（警告）
"""
import re, os, json, sys, glob, collections
from pathlib import Path

DIST = Path(__file__).resolve().parent.parent / "dist"


def main():
    if not DIST.exists():
        print("dist/ がありません。先に python3 build.py を実行してください。"); sys.exit(1)
    os.chdir(DIST)
    errors, warns = [], []
    body_in = collections.Counter()
    pages = glob.glob("**/*.html", recursive=True)
    for f in pages:
        s = open(f, encoding="utf-8").read()
        ids = set(re.findall(r'id="([^"]+)"', s))
        for h in re.findall(r'(?:href|src)="([^"#:?]+)(?:#[^"]*)?"', s):
            if h.startswith("//"):
                continue
            if not os.path.exists(os.path.normpath(os.path.join(os.path.dirname(f), h))):
                errors.append(f"{f}: 参照先がない → {h}")
        for a in re.findall(r'href="#([^"]+)"', s):
            if a not in ids and a != "main":
                errors.append(f"{f}: ページ内アンカーがない → #{a}")
        if 'id="main"' not in s:
            errors.append(f"{f}: id=main がない")
        for m in re.findall(r'<script type="application/ld\+json">(.*?)</script>', s, re.S):
            try:
                json.loads(m)
            except Exception as e:
                errors.append(f"{f}: JSON-LDが不正 ({e})")
        if not re.search(r"<title>.+</title>", s):
            errors.append(f"{f}: titleがない")
        d = re.search(r'<meta name="description" content="([^"]*)"', s)
        if not d or not d.group(1):
            errors.append(f"{f}: descriptionがない")
        elif f.startswith("articles/") and not (60 <= len(d.group(1)) <= 160):
            warns.append(f"{f}: descriptionが{len(d.group(1))}字（目安80〜130字）")
        if "<div class=\"body\">" in s:
            seg = s.split('<div class="body">')[1].split('<section class="ab"')[0]
            for h in re.findall(r'href="([^"#]+\.html)', seg):
                t = os.path.normpath(os.path.join(os.path.dirname(f), h))
                if t.startswith("articles/") and t != f:
                    body_in[t] += 1
        if f.startswith("articles/"):
            for need, label in [('<h1 class="ph">', "h1"), ('class="bc"', "パンくず"), ('class="ab"', "著者ボックス"), ('"@type": "Article"', "Article構造化データ")]:
                if need not in s:
                    errors.append(f"{f}: {label}がない")
            seg = s.split('<div class="body">')[1].split('<section class="ab"')[0]
            if not any(k in seg for k in ("<table", 'class="steps"', "<svg", 'class="bars"', 'class="rng"')):
                errors.append(f"{f}: 表・手順・図解がない")
            n = len(set(re.findall(r'href="([\w-]+\.html)', seg)))
            if n < 3:
                warns.append(f"{f}: 本文中の内部リンクが{n}本（目安3本以上）")
        if f == "index.html" and 'class="im imph"' in s:
            warns.append(f"index.html: 画像が未配置の枠が{s.count('class=\"im imph\"')}個ある（IMAGES.md参照）")
    arts = glob.glob("articles/*.html")
    for a in arts:
        if body_in[a] == 0:
            errors.append(f"{a}: 他の記事の本文からのリンクが0本（孤立）")
    print(f"ページ {len(pages)} / 記事 {len(arts)}")
    print(f"警告 {len(warns)} 件")
    for w in warns[:40]:
        print("  ⚠", w)
    if len(warns) > 40:
        print(f"  …ほか {len(warns) - 40} 件")
    if errors:
        print(f"エラー {len(errors)} 件")
        for e in errors:
            print("  ✗", e)
        sys.exit(1)
    print("エラー 0 件：公開できる状態です")


if __name__ == "__main__":
    main()
