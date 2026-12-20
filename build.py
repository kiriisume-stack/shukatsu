#!/usr/bin/env python3
"""終活新聞 静的サイトジェネレーター

使い方:  python3 build.py            → dist/ に全ページを書き出す
設定:    SITE_URL にドメインを入れると canonical / OGP / 構造化データが絶対URLになり、
         sitemap.xml と robots.txt も出力される（ドメイン未定のあいだは空のまま）。
記事:    content/articles/*.html  先頭の <!--META {...} --> にタイトル等をJSONで書く。
"""
import json, re, shutil, html, math
from pathlib import Path

SITE_URL = ""            # 例: "https://shukatsu-shinbun.jp"（末尾スラッシュなし）
SITE_NAME = "終活新聞"
PER_PAGE = 12
ROOT = Path(__file__).parent
SRC, CONTENT, DIST = ROOT / "src", ROOT / "content", ROOT / "dist"

CATEGORIES = [  # ナビ・カテゴリブロック・カテゴリページ共通の順序
    ("kazoku-shintaku", "家族信託・後見"),
    ("hakajimai", "墓じまい"),
    ("digital-ihin", "デジタル遺品"),
    ("seizen-ihin-seiri", "生前整理・遺品整理"),
    ("ending-note", "エンディングノート"),
    ("yuigonsho", "遺言書"),
]
CAT_NAME = dict(CATEGORIES)
AUTHOR = {
    "slug": "goto-tadahiro", "name": "後藤忠弘", "age": "37歳", "title": "終活アドバイザー",
    "cert": "終活ライフケアプランナー", "career": "終活・葬儀会社にてカウンセラーとして8年間従事",
}
FIXED = [("contact", "お問い合わせ"), ("advertising", "広告掲載について"), ("about", "運営者情報"),
         ("privacy", "プライバシーポリシー"), ("disclaimer", "免責事項")]

esc = lambda s: html.escape(str(s), quote=True)


def jdate(d):
    y, m, dd = d.split("-")
    return f"{int(y)}年{int(m)}月{int(dd)}日"


def dot(d):
    return d.replace("-", ".")


def abs_url(path):
    return (SITE_URL + "/" + path) if SITE_URL else path


# ---------- content loading ----------
def load_articles():
    arts = []
    for f in sorted((CONTENT / "articles").glob("*.html")):
        raw = f.read_text(encoding="utf-8")
        m = re.match(r"\s*<!--META\s*(\{.*?\})\s*-->\s*", raw, re.S)
        meta = json.loads(m.group(1))
        meta["slug"] = f.stem
        meta["body"] = raw[m.end():]
        meta["path"] = f"articles/{f.stem}.html"
        arts.append(meta)
    arts.sort(key=lambda a: (a["updated"], a["published"]), reverse=True)
    return arts


def load_cat_intros():
    return json.loads((CONTENT / "categories.json").read_text(encoding="utf-8"))


# ---------- partials ----------
def head(root, title, desc, path, ld=None, og_type="website"):
    full_title = title if title == SITE_NAME else f"{title}｜{SITE_NAME}"
    canon = f'<link rel="canonical" href="{esc(abs_url(path))}">' if SITE_URL else ""
    ld_html = "".join(f'<script type="application/ld+json">{json.dumps(x, ensure_ascii=False)}</script>' for x in (ld or []))
    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{esc(full_title)}</title>
<meta name="description" content="{esc(desc)}">
{canon}
<meta property="og:site_name" content="{SITE_NAME}">
<meta property="og:title" content="{esc(full_title)}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:type" content="{og_type}">
<meta property="og:locale" content="ja_JP">
{('<meta property="og:url" content="' + esc(abs_url(path)) + '">') if SITE_URL else ''}
<meta name="twitter:card" content="summary">
<meta name="theme-color" content="#1B2A4A">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Noto+Sans+JP:wght@400;500;700&display=swap">
<link rel="stylesheet" href="{root}assets/style.css">
<link rel="icon" href="{root}assets/favicon.png">
{ld_html}
</head>
<body>
<a class="skip" href="#main">本文へスキップ</a>"""


def header(root, current=None):
    nav = "".join(
        f'<li><a href="{root}category/{s}.html"{" aria-current=\"page\"" if s == current else ""}>{n}</a></li>'
        for s, n in CATEGORIES)
    return f"""<header class="hd">
<div class="wrap hd-top">
<a class="logo" href="{root}index.html" aria-label="{SITE_NAME} トップへ"><img class="ll" src="{root}assets/logo.png" width="640" height="138" alt="{SITE_NAME}"><img class="ld" src="{root}assets/logo-dark.png" width="640" height="138" alt="{SITE_NAME}"></a>
<p class="hd-tag">終活・遺言・相続を、<br>比べて選ぶための解説</p>
</div>
<nav class="nav" aria-label="カテゴリ"><ul>{nav}</ul></nav>
<div class="band" aria-hidden="true"></div>
</header>"""


def breadcrumb(root, items):
    """items: list of (label, href or None)"""
    lis = []
    for i, (label, href) in enumerate(items):
        if href and i < len(items) - 1:
            lis.append(f'<li><a href="{href}">{esc(label)}</a></li>')
        else:
            lis.append(f'<li aria-current="page">{esc(label)}</li>')
    return f'<nav class="bc" aria-label="パンくずリスト"><ol>{"".join(lis)}</ol></nav>'


def bc_ld(items):
    return {"@context": "https://schema.org", "@type": "BreadcrumbList",
            "itemListElement": [{"@type": "ListItem", "position": i + 1, "name": n,
                                 **({"item": abs_url(p)} if p is not None else {})}
                                for i, (n, p) in enumerate(items)]}


def footer(root):
    col = lambda title, items: f'<nav class="fcol" aria-label="{title}"><h2>{title}</h2><ul>' + "".join(f'<li><a href="{root}{h}">{n}</a></li>' for h, n in items) + '</ul></nav>'
    cats = col("カテゴリ", [(f"category/{s}.html", n) for s, n in CATEGORIES])
    guides = col("役立つ資料", [("guide/kigen.html", "手続きの期限一覧"), ("guide/hiyou.html", "費用の目安まとめ"), ("guide/soudan.html", "相談先の早見表"), ("new.html", "新着記事一覧")])
    info = col("サイトについて", [("about.html", "運営者情報"), (f"author/{AUTHOR['slug']}.html", "著者プロフィール"), ("advertising.html", "広告掲載について"), ("privacy.html", "プライバシーポリシー"), ("disclaimer.html", "免責事項"), ("contact.html", "お問い合わせ")])
    return f"""<footer class="ft">
<div class="wrap ft-in">
<div class="fbrand">
<a href="{root}index.html" class="flogo" aria-label="{SITE_NAME} トップへ"><img src="{root}assets/logo-dark.png" width="640" height="138" alt="{SITE_NAME}" loading="lazy"></a>
<p>終活・遺言・相続の制度と手続きを、業者紹介のない中立の立場で解説するメディアです。特定の事業者に有利な書き方をしないことを編集方針としています。</p>
<p class="fnote">記事は一般的な情報です。個別の判断は専門家にご相談ください。</p>
</div>
{cats}{guides}{info}
</div>
<div class="fbar"><div class="wrap fbar-in"><small>© 2026 {SITE_NAME}</small><a href="#main" class="ftop">ページの先頭へ ↑</a></div></div>
</footer>
</body>
</html>"""


def list_items(root, arts):
    out = []
    for a in arts:
        out.append(f"""<li><a class="t" href="{root}{a['path']}">{esc(a['title'])}</a>
<div class="meta"><a class="tag" href="{root}category/{a['category']}.html">{CAT_NAME[a['category']]}</a><time datetime="{a['updated']}">{dot(a['updated'])} 更新</time></div></li>""")
    return f'<ul class="list">{"".join(out)}</ul>'


def pager(root, base, page, pages):
    if pages <= 1:
        return ""
    def href(n):
        return f"{root}{base}.html" if n == 1 else f"{root}{base}-page{n}.html"
    parts = []
    if page > 1:
        parts.append(f'<a href="{href(page-1)}" rel="prev">前へ</a>')
    for n in range(1, pages + 1):
        parts.append(f'<span aria-current="page">{n}</span>' if n == page else f'<a href="{href(n)}">{n}</a>')
    if page < pages:
        parts.append(f'<a href="{href(page+1)}" rel="next">次へ</a>')
    return f'<nav class="pager" aria-label="ページ送り">{"".join(parts)}</nav>'


def profile_block(root, arts_count, heading=True):
    h = '<h2 class="sh">著者プロフィール</h2>' if heading else ""
    return f"""{h}<div class="prof">
<img src="{root}assets/author_goto.jpg" width="320" height="312" alt="後藤忠弘の顔写真" loading="lazy">
<div><p class="nm">{AUTHOR['name']}</p>
<p class="role">{AUTHOR['title']}／{AUTHOR['cert']}</p>
<p class="bio">{AUTHOR['career']}。葬儀・墓じまい・相続手続きの相談を受けてきた経験をもとに、制度の仕組みと選び方を中立の立場で解説しています。</p>
<a class="more" href="{root}author/{AUTHOR['slug']}.html">プロフィールと執筆記事（{arts_count}本）›</a></div>
</div>"""


def write(path, text):
    p = DIST / path
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, encoding="utf-8")


# ---------- pages ----------
# ---------- images (placeholder until a file is put in assets/img/) ----------
IMAGE_NEEDS = {}
ART_SPEC = "1600×1000"
IMG_SMALL = {**{k: (800, 600) for k in ["theme-ninchisho","theme-ohaka","theme-katazuke","theme-shibougo","theme-souzoku","theme-sumaho"]}, **{k: (800, 500) for k in ["torikumi-bias","torikumi-source","torikumi-update","torikumi-zukai"]}}


def img(root, key, label, ratio="3/2", spec="1200×800", eager=False):
    for ext in ("webp", "jpg", "png"):
        f = ROOT / "assets" / "img" / f"{key}.{ext}"
        if f.exists():
            w, h = ((1600, 1000) if key not in IMG_SMALL else IMG_SMALL[key])
            return f'<img class="im" src="{root}assets/img/{key}.{ext}" alt="" width="{w}" height="{h}" loading="{"eager" if eager else "lazy"}" decoding="async" style="aspect-ratio:{ratio}">'
    IMAGE_NEEDS.setdefault(key, (label, spec))
    return f'<span class="im imph" style="aspect-ratio:{ratio}" aria-hidden="true"><span>{esc(label)}<br>{spec}</span></span>'


THEMES_PURPOSE = [
    ("theme-ninchisho", "親の認知症に備えたい", "実家や預金が動かせなくなる前に", "category/kazoku-shintaku.html"),
    ("theme-ohaka", "遠方のお墓を整理したい", "改葬の手続きと費用", "category/hakajimai.html"),
    ("theme-katazuke", "親の家を片付けたい", "生前整理・遺品整理の進め方", "category/seizen-ihin-seiri.html"),
]
THEMES_SITUATION = [
    ("theme-shibougo", "家族が亡くなった直後", "期限のある手続きを先に", "guide/kigen.html"),
    ("theme-souzoku", "相続でもめないか心配", "遺言書の方式と選び方", "articles/jihitsu-kousei-yuigon-chigai.html"),
    ("theme-sumaho", "スマホの中身が分からない", "デジタル遺品の調べ方", "articles/digital-ihin-password.html"),
]
TORIKUMI = [
    ("torikumi-bias", "紹介バイアスのない編集", "業者への送客をせず、選択肢を同じ基準で比べます。", "about.html"),
    ("torikumi-source", "公的情報で確かめる", "法令・省庁・自治体の資料を確認し、記事末に記載します。", "about.html"),
    ("torikumi-update", "改正に合わせて更新", "制度改正や手数料改定があれば記事を直し、更新日を表示します。", "about.html"),
    ("torikumi-zukai", "図解と比較表で整理", "1記事に1つ以上、仕組み図・比較表・費用表を入れています。", "about.html"),
]
NOW_TABS = [
    ("seido", "制度改正", [
        ("2026.06", "民法等の改正法が成立。自筆証書遺言の押印が任意に、パソコンで作れる保管証書遺言も新設へ", "articles/jihitsu-kousei-yuigon-chigai.html#kaisei"),
        ("2026.06", "成年後見制度を見直し。法定後見は「補助」に一本化（公布から2年6か月以内に施行）", "articles/kazoku-shintaku-ninni-kouken-chigai.html#kaisei"),
        ("2026.04", "不動産の住所・氏名の変更登記が義務に。変更から2年以内", "guide/kigen.html"),
        ("2026.02", "所有不動産記録証明制度が開始。亡くなった親名義の不動産を一覧で確認できるように", "guide/kigen.html"),
        ("2026.01", "墓地の管理者が埋蔵証明書を出さない場合の代替書面について、厚労省がQ&Aを周知", "articles/kaisou-kyokasho-torikata.html#tsumazuki"),
        ("2025.10", "公正証書の作成がデジタル化。ウェブ会議での遺言作成も可能に", "articles/jihitsu-kousei-yuigon-chigai.html#kousei"),
    ]),
    ("kigen", "手続きの期限", [
        ("7日", "死亡届・火葬許可申請", "guide/kigen.html"),
        ("14日", "年金の停止（国民年金）・健康保険の資格喪失", "guide/kigen.html"),
        ("3か月", "相続放棄・限定承認の申述", "guide/kigen.html"),
        ("4か月", "準確定申告", "guide/kigen.html"),
        ("10か月", "相続税の申告・納付", "guide/kigen.html"),
        ("3年", "相続登記（2024年4月から義務）", "guide/kigen.html"),
    ]),
    ("soudan", "相談先", [
        ("188", "消費者ホットライン：遺品整理・墓石撤去などの金銭トラブル", "guide/soudan.html"),
        ("法テラス", "0570-078374：条件を満たせば無料の法律相談", "guide/soudan.html"),
        ("公証役場", "遺言・任意後見・家族信託の公正証書（相談無料）", "guide/soudan.html"),
        ("法務局", "自筆証書遺言の保管・相続登記の手続案内（予約制）", "guide/soudan.html"),
        ("家庭裁判所", "相続放棄・後見の申立て・検認の手続案内", "guide/soudan.html"),
        ("地域包括", "親の介護・認知症の心配ごと全般", "guide/soudan.html"),
    ]),
]
GUIDES = [("kigen", "手続きの期限一覧", "亡くなった後の手続きを期限順に。死亡届から相続登記まで", "7日〜5年"),
          ("hiyou", "費用の目安まとめ", "家族信託・遺言・遺品整理などの費用を一覧で比較", "3,900円〜"),
          ("soudan", "相談先の早見表", "困りごとから、無料で相談できる窓口と専門家を探す", "無料窓口")]
UPDATED_LABEL = "12/20 更新"


def tile(root, a, big=False):
    cat = CAT_NAME[a["category"]]
    if big:
        return f"""<a class="hb" href="{root}{a['path']}">{img(root, a['slug'], f"記事画像：{a['title'][:14]}…", "16/9", ART_SPEC, eager=True)}
<span class="hb-cap"><span class="chip">{cat}</span><span class="hb-t">{esc(a['title'])}</span><span class="hb-l">{esc(a.get('hero_line', ''))}</span></span></a>"""
    return f"""<a class="ht" href="{root}{a['path']}">{img(root, a['slug'], f"記事画像：{a['title'][:10]}…", "3/2", ART_SPEC, eager=True)}
<span class="ht-cap"><span class="chip">{cat}</span><span class="ht-t">{esc(a['title'])}</span></span></a>"""


def theme_cards(root, items):
    return "".join(f'<a class="tc" href="{root}{href}">{img(root, key, "テーマ画像：" + t, "4/3", "800×600")}<b>{t}</b><span>{s}</span></a>'
                   for key, t, s, href in items)


def build_top(arts):
    root = ""
    by = {a["slug"]: a for a in arts}
    hero_big = by["kazoku-shintaku-ninni-kouken-chigai"]
    hero_big["hero_line"] = "契約した日から動くか、判断能力が落ちてから動くか"
    hero_tiles = [by[s] for s in ["jihitsu-kousei-yuigon-chigai", "kaisou-kyokasho-torikata", "digital-ihin-password", "ihin-seiri-hiyou"]]
    basics = [by[s] for s in ["kazoku-shintaku-toha", "ending-note-yuigonsho-chigai", "kaisou-kyokasho-torikata"]]
    # 最新情報 tabs
    tabs = "".join(f'<button type="button" role="tab" id="tab-{k}" aria-controls="pan-{k}" aria-selected="{"true" if i == 0 else "false"}">{n}</button>' for i, (k, n, _) in enumerate(NOW_TABS))
    panels = "".join(
        f'<div class="pan" role="tabpanel" id="pan-{k}" aria-labelledby="tab-{k}"><ul class="nowl">' +
        "".join(f'<li><a href="{root}{h}"><b>{esc(d)}</b><span>{esc(t)}</span></a></li>' for d, t, h in items) +
        f'</ul><a class="more" href="{root}{"guide/kigen.html" if k != "soudan" else "guide/soudan.html"}">{"手続きの期限一覧を見る" if k != "soudan" else "相談先の早見表を見る"} ›</a></div>'
        for k, n, items in NOW_TABS)
    newest = arts[:10]
    news_list = "".join(f'<li><a href="{root}{a["path"]}">{esc(a["title"])}</a></li>' for a in newest)
    feat = arts[0]
    basics_html = "".join(
        f"""<a class="rk" href="{root}{a['path']}">{img(root, a['slug'], "記事画像", "1/1", ART_SPEC)}<span class="rk-b"><b class="rk-n">{i+1}</b><span class="rk-c">{CAT_NAME[a['category']]}</span><span class="rk-t">{esc(a['title'])}</span><span class="rk-d">{esc(a['type'])}</span></span></a>"""
        for i, a in enumerate(basics))
    guides_html = "".join(f'<a class="gb gb{i}" href="{root}guide/{k}.html"><span class="gb-k">役立つ資料</span><b>{t}</b><span class="gb-s">{s}</span><span class="gb-n">{n}</span></a>' for i, (k, t, s, n) in enumerate(GUIDES))
    cat_cards = []
    for s, n in CATEGORIES:
        in_cat = [a for a in arts if a["category"] == s]
        if in_cat:
            with_img = [a for a in in_cat if any((ROOT / "assets" / "img" / f"{a['slug']}.{e}").exists() for e in ("jpg", "webp", "png"))]
            top = with_img[0] if with_img else in_cat[0]
            rest = "".join(f'<li><a href="{root}{a["path"]}">{esc(a["title"])}</a></li>' for a in [x for x in in_cat if x is not top][:4])
            body = f'<a class="cc-f" href="{root}{top["path"]}">{img(root, top["slug"], "記事画像", "3/2", ART_SPEC)}<b>{esc(top["title"])}</b></a>' + (f'<ul class="cc-l">{rest}</ul>' if rest else "")
        else:
            body = "<p>記事を準備中です。</p>"
        cat_cards.append(f'<section class="cc"><div class="cc-h"><h3><a href="{root}category/{s}.html">{n}</a></h3><a class="cc-m" href="{root}category/{s}.html">{len(in_cat)}本の記事 ›</a></div>{body}</section>')
    torikumi = "".join(f'<a class="tk" href="{root}{h}">{img(root, k, "取り組み画像：" + t, "16/10", "800×500")}<b>{t}</b><span>{d}</span></a>' for k, t, d, h in TORIKUMI)
    torikumi += f'<a class="tk tk-a" href="{root}author/{AUTHOR["slug"]}.html"><img class="im" src="{root}assets/author_goto.jpg" alt="後藤忠弘の顔写真" style="aspect-ratio:16/10;object-position:50% 25%"><b>著者：{AUTHOR["name"]}</b><span>{AUTHOR["title"]}。{AUTHOR["career"]}。</span></a>'
    quick = "".join(f'<a href="{root}category/{s}.html">{n} ›</a>' for s, n in CATEGORIES[:4])
    desc = "終活・遺言・相続の情報を、業者紹介のない中立の立場で解説するメディア。家族信託・任意後見、墓じまい、デジタル遺品、遺品整理、エンディングノート、遺言書の制度・費用・手順と、手続きの期限・相談先・費用の目安を図解と比較表で整理しています。"
    ld = [{"@context": "https://schema.org", "@type": "WebSite", "name": SITE_NAME, "description": desc,
           **({"url": SITE_URL + "/"} if SITE_URL else {})}, bc_ld([("TOP", "index.html")])]
    body = f"""{head(root, SITE_NAME, desc, "index.html", ld)}
{header(root)}
<main id="main" class="top">
<h1 class="sr">{SITE_NAME}｜終活・遺言・相続の解説メディア</h1>
<section class="hero" aria-label="注目の記事">
{tile(root, hero_big, big=True)}
<div class="hts">{"".join(tile(root, a) for a in hero_tiles)}</div>
</section>
<p class="wrap statement2"><b>紹介バイアスのない解説記事。</b>業者への送客は行っていません。制度・費用・手順を比較表と図解で整理しています。</p>

<div class="wrap two">
<section class="blk">
<div class="blk-h"><h2>最新情報</h2><div class="tabs" role="tablist" aria-label="最新情報の種類">{tabs}</div></div>
<div class="box"><span class="pill">{UPDATED_LABEL}</span>{panels}</div>
</section>
<section class="blk">
<div class="blk-h"><h2>新着記事</h2><nav class="sub" aria-label="記事の種類">{quick}</nav></div>
<div class="box news"><span class="pill">{dot(feat['updated'])[5:]} 更新</span>
<ul class="dots">{news_list}</ul>
<a class="more nmore" href="{root}new.html">新着記事一覧 ›</a>
</div>
</section>
</div>

<section class="wrap sec">
<div class="sec-h"><h2>はじめての方へ</h2><p>まず読みたい基本の3本</p></div>
<div class="rks">{basics_html}</div>
</section>

<div class="wrap two themes">
<section><h2 class="h2s">目的から探す</h2><div class="tcs">{theme_cards(root, THEMES_PURPOSE)}</div></section>
<section><h2 class="h2s">状況から探す</h2><div class="tcs">{theme_cards(root, THEMES_SITUATION)}</div></section>
</div>

<section class="wrap sec">
<div class="sec-h"><h2>役立つ資料</h2><p>保存して使える一覧表</p></div>
<div class="gbs">{guides_html}</div>
</section>

<section class="wrap sec">
<div class="sec-h"><h2>カテゴリから探す</h2></div>
<div class="ccs">{"".join(cat_cards)}</div>
</section>

<section class="band2">
<div class="wrap sec">
<div class="sec-h"><h2>終活新聞の取り組み</h2><a class="more" href="{root}about.html">運営者情報・編集方針 ›</a></div>
<div class="tks">{torikumi}</div>
</div>
</section>
</main>
<script>{{const tl=document.querySelector('.tabs');if(tl){{const tb=[...tl.querySelectorAll('[role=tab]')];const show=t=>{{tb.forEach(b=>{{const on=b===t;b.setAttribute('aria-selected',on);b.tabIndex=on?0:-1;document.getElementById(b.getAttribute('aria-controls')).hidden=!on}})}};tb.forEach((b,i)=>{{b.addEventListener('click',()=>show(b));b.addEventListener('keydown',e=>{{const d=e.key==='ArrowRight'?1:e.key==='ArrowLeft'?-1:0;if(d){{const n=tb[(i+d+tb.length)%tb.length];n.focus();show(n)}}}})}});show(tb[0])}}}}</script>
{footer(root)}"""
    write("index.html", body)


def build_new(arts):
    pages = max(1, math.ceil(len(arts) / PER_PAGE))
    for page in range(1, pages + 1):
        path = "new.html" if page == 1 else f"new-page{page}.html"
        root = ""
        chunk = arts[(page - 1) * PER_PAGE: page * PER_PAGE]
        title = "新着記事一覧" if page == 1 else f"新着記事一覧（{page}ページ目）"
        ld = [bc_ld([("TOP", "index.html"), ("新着記事一覧", path)])]
        body = f"""{head(root, title, "終活新聞の新着記事一覧。家族信託・墓じまい・デジタル遺品・遺品整理・エンディングノート・遺言書の解説記事を新しい順に掲載しています。", path, ld)}
{header(root)}
<main id="main" class="wrap">
{breadcrumb(root, [("TOP", "index.html"), ("新着記事一覧", None)])}
<h1 class="ph">{title}</h1>
<div class="rel">{list_items(root, chunk)}</div>
{pager(root, "new", page, pages)}
</main>
{footer(root)}"""
        write(path, body)


def build_guides():
    for slug, name, _, _ in GUIDES:
        raw = (CONTENT / "guides" / f"{slug}.html").read_text(encoding="utf-8")
        m = re.match(r"\s*<!--META\s*(\{.*?\})\s*-->\s*", raw, re.S)
        meta = json.loads(m.group(1)); content = raw[m.end():]
        root = "../"
        path = f"guide/{slug}.html"
        ld = [bc_ld([("TOP", "index.html"), (meta["title"], path)]),
              {"@context": "https://schema.org", "@type": "Article", "headline": meta["title"], "description": meta["description"],
               "dateModified": meta["updated"], "author": {"@type": "Person", "name": AUTHOR["name"]}}]
        others = "".join(f'<li><a href="{s}.html">{n}</a></li>' for s, n, _, _ in GUIDES if s != slug)
        body = f"""{head(root, meta["title"], meta["description"], path, ld, "article")}
{header(root)}
<main id="main" class="wrap">
{breadcrumb(root, [("TOP", root + "index.html"), ("役立つ資料", None), (meta["title"], None)])}
<article class="art guide">
<h1 class="ph">{esc(meta["title"])}</h1>
<div class="meta pmeta"><span class="tag">役立つ資料</span><time datetime="{meta["updated"]}">{jdate(meta["updated"])} 更新</time><span>編集：<a href="{root}author/{AUTHOR['slug']}.html">{AUTHOR['name']}</a></span></div>
<div class="body">{content}</div>
<section class="ab"><p class="lbl">ほかの資料</p><ul class="list">{others}</ul></section>
</article>
</main>
{footer(root)}"""
        write(path, body)


def build_categories(arts, intros):
    for s, n in CATEGORIES:
        in_cat = [a for a in arts if a["category"] == s]
        pages = max(1, math.ceil(len(in_cat) / PER_PAGE))
        info = intros[s]
        for page in range(1, pages + 1):
            path = f"category/{s}.html" if page == 1 else f"category/{s}-page{page}.html"
            root = "../"
            chunk = in_cat[(page - 1) * PER_PAGE: page * PER_PAGE]
            crumbs = [("TOP", "index.html"), (n, None)]
            ld = [bc_ld([("TOP", "index.html"), (n, path)]),
                  {"@context": "https://schema.org", "@type": "CollectionPage", "name": info["h1"], "description": info["description"]}]
            listing = list_items(root, chunk) if chunk else '<p>このカテゴリの記事は準備中です。</p>'
            body = f"""{head(root, info["h1"], info["description"], path, ld)}
{header(root, s)}
<main id="main" class="wrap">
{breadcrumb(root, [("TOP", root + "index.html"), (n, None)])}
<h1 class="ph">{esc(info["h1"])}</h1>
<div class="intro">{info["intro_html"]}</div>
<h2 class="sh">{n}の記事一覧</h2>
{listing}
{pager(root, "category/" + s, page, pages)}
</main>
{footer(root)}"""
            write(path, body)


def toc_and_ids(body):
    h2s = re.findall(r'<h2 id="([^"]+)">(.*?)</h2>', body)
    if len(h2s) < 3:
        return ""
    lis = "".join(f'<li><a href="#{i}">{re.sub("<.*?>", "", t)}</a></li>' for i, t in h2s)
    return f'<nav class="toc" aria-label="目次"><p>この記事の内容</p><ol>{lis}</ol></nav>'


def build_articles(arts):
    by_slug = {a["slug"]: a for a in arts}
    for a in arts:
        root = "../"
        cat = a["category"]
        explicit = [by_slug[s] for s in a.get("related", []) if s in by_slug and s != a["slug"]][:3]
        same = [x for x in arts if x["category"] == cat and x["slug"] != a["slug"] and x not in explicit]
        rel = (explicit + same)[:6]
        ld = [{"@context": "https://schema.org", "@type": "Article", "headline": a["title"],
               "description": a["description"], "datePublished": a["published"], "dateModified": a["updated"],
               "articleSection": CAT_NAME[cat],
               "author": {"@type": "Person", "name": AUTHOR["name"], "jobTitle": AUTHOR["title"],
                          "url": abs_url(f"author/{AUTHOR['slug']}.html")},
               "publisher": {"@type": "Organization", "name": SITE_NAME,
                             "logo": {"@type": "ImageObject", "url": abs_url("assets/logo.png")}},
               **({"mainEntityOfPage": abs_url(a["path"])} if SITE_URL else {})},
              bc_ld([("TOP", "index.html"), (CAT_NAME[cat], f"category/{cat}.html"), (a["title"], a["path"])])]
        rel_html = (f'<section class="rel"><h2 class="sh">関連記事</h2>{list_items(root, rel)}</section>' if rel else "")
        body = f"""{head(root, a["title"], a["description"], a["path"], ld, "article")}
{header(root, cat)}
<main id="main" class="wrap">
{breadcrumb(root, [("TOP", root + "index.html"), (CAT_NAME[cat], f"{root}category/{cat}.html"), (a["title"], None)])}
<article class="art">
<h1 class="ph">{esc(a["title"])}</h1>
<div class="meta pmeta"><a class="tag" href="{root}category/{cat}.html">{CAT_NAME[cat]}</a><span>{esc(a["type"])}</span><time datetime="{a["updated"]}">{jdate(a["updated"])} 更新</time><span>執筆：<a href="{root}author/{AUTHOR['slug']}.html">{AUTHOR['name']}</a></span></div>
<p class="lead">{a["lead"]}</p>
{toc_and_ids(a["body"])}
<div class="body">
{a["body"]}
</div>
<section class="ab" aria-label="この記事の著者">
<p class="lbl">この記事を書いた人</p>
{profile_block(root, len(arts), heading=False)}
<p class="updated">公開日：<time datetime="{a["published"]}">{jdate(a["published"])}</time>　最終更新日：<time datetime="{a["updated"]}">{jdate(a["updated"])}</time></p>
</section>
</article>
{rel_html}
</main>
{footer(root)}"""
        write(a["path"], body)


def build_author(arts):
    root = "../"
    path = f"author/{AUTHOR['slug']}.html"
    desc = f"{SITE_NAME}の著者・{AUTHOR['name']}のプロフィール。{AUTHOR['title']}、{AUTHOR['cert']}。{AUTHOR['career']}。"
    ld = [bc_ld([("TOP", "index.html"), ("著者プロフィール", path)]),
          {"@context": "https://schema.org", "@type": "ProfilePage",
           "mainEntity": {"@type": "Person", "name": AUTHOR["name"], "jobTitle": AUTHOR["title"],
                          "image": abs_url("assets/author_goto.jpg"), "hasCredential": AUTHOR["cert"]}}]
    body = f"""{head(root, f"著者プロフィール：{AUTHOR['name']}", desc, path, ld, "profile")}
{header(root)}
<main id="main" class="wrap">
{breadcrumb(root, [("TOP", root + "index.html"), ("著者プロフィール", None)])}
<div class="doc">
<div class="authorhead"><img src="{root}assets/author_goto.jpg" width="320" height="312" alt="後藤忠弘の顔写真"><div><h1 class="ph">{AUTHOR['name']}</h1><p class="meta" style="margin:6px 0 0">{AUTHOR['title']}</p></div></div>
<dl class="dl">
<dt>氏名</dt><dd>{AUTHOR['name']}</dd>
<dt>年齢</dt><dd>{AUTHOR['age']}</dd>
<dt>肩書き</dt><dd>{AUTHOR['title']}</dd>
<dt>資格</dt><dd>{AUTHOR['cert']}</dd>
<dt>経歴</dt><dd>{AUTHOR['career']}</dd>
</dl>
<h2>執筆にあたって</h2>
<p>葬儀会社のカウンセラーとして、ご遺族や、ご自身の終活を考え始めた方の相談を8年間受けてきました。そこで繰り返し見てきたのは、「制度を知っていれば避けられた負担」と「業者の説明だけで決めてしまった後悔」です。</p>
<p>{SITE_NAME}では、特定の業者への送客を目的にせず、制度の仕組み・費用・手順を比べられる形で整理することを心がけています。法律や税金の個別の判断が必要な場面では、弁護士・司法書士・税理士などの専門家に相談するよう記事中でお伝えしています。</p>
</div>
<h2 class="sh">執筆記事一覧</h2>
<div class="rel">{list_items(root, arts)}</div>
</main>
{footer(root)}"""
    write(path, body)


def build_fixed():
    for slug, name in FIXED:
        f = CONTENT / "pages" / f"{slug}.html"
        content = f.read_text(encoding="utf-8")
        m = re.match(r"\s*<!--META\s*(\{.*?\})\s*-->\s*", content, re.S)
        meta = json.loads(m.group(1)); content = content[m.end():]
        root = ""
        path = f"{slug}.html"
        ld = [bc_ld([("TOP", "index.html"), (name, path)])]
        body = f"""{head(root, name, meta["description"], path, ld)}
{header(root)}
<main id="main" class="wrap">
{breadcrumb(root, [("TOP", "index.html"), (name, None)])}
<div class="doc"><h1 class="ph">{name}</h1>
{content}
</div>
</main>
{footer(root)}"""
        write(path, body)


def build_sitemap(arts):
    if not SITE_URL:
        return
    urls = ["index.html", "new.html"] + [f"guide/{s}.html" for s, *_ in GUIDES] + [f"category/{s}.html" for s, _ in CATEGORIES] + [a["path"] for a in arts] + \
           [f"author/{AUTHOR['slug']}.html"] + [f"{s}.html" for s, _ in FIXED]
    lastmod = {a["path"]: a["updated"] for a in arts}
    items = "".join(f"<url><loc>{SITE_URL}/{u}</loc>{('<lastmod>' + lastmod[u] + '</lastmod>') if u in lastmod else ''}</url>" for u in urls)
    write("sitemap.xml", f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{items}</urlset>')
    write("robots.txt", f"User-agent: *\nAllow: /\nSitemap: {SITE_URL}/sitemap.xml\n")


def main():
    if DIST.exists():
        shutil.rmtree(DIST)
    (DIST / "assets").mkdir(parents=True)
    for f in ["style.css"]:
        shutil.copy(SRC / f, DIST / "assets" / f)
    for f in ["logo.png", "logo-dark.png", "author_goto.jpg", "favicon.png"]:
        shutil.copy(ROOT / "assets" / f, DIST / "assets" / f)
    if (ROOT / "assets" / "img").exists():
        shutil.copytree(ROOT / "assets" / "img", DIST / "assets" / "img", ignore=shutil.ignore_patterns(".*"))
    arts = load_articles()
    intros = load_cat_intros()
    build_top(arts)
    build_new(arts)
    build_guides()
    build_categories(arts, intros)
    build_articles(arts)
    build_author(arts)
    build_fixed()
    build_sitemap(arts)
    lines = ["# 必要な画像の一覧", "", "assets/img/ に下記のファイル名（.jpg / .webp / .png）で置いて `python3 build.py` を実行すると、枠が画像に置き換わります。", "", "| ファイル名 | 用途 | 推奨サイズ |", "|---|---|---|"]
    titles = {a["slug"]: a["title"] for a in arts}
    lines += [f"| {k}.jpg | {('記事画像：' + titles[k]) if k in titles else v[0]} | {v[1]} |" for k, v in sorted(IMAGE_NEEDS.items())]
    (ROOT / "IMAGES.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(len(IMAGE_NEEDS), "images still needed")
    print(f"built {len(arts)} articles →", DIST)


if __name__ == "__main__":
    main()
