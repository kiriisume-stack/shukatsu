# 終活新聞

仕様はすべて **SPEC.md** にあります（唯一の現行仕様）。

```
python3 tools/drafts2html.py && python3 build.py && python3 tools/check.py
```

公開するディレクトリは `dist/`。本番の前に `build.py` の `SITE_URL` を設定してください。
