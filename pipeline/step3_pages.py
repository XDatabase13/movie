import os
import json
import re
import html as html_module
import argparse
import urllib.request
import time
import shutil
from pathlib import Path
from urllib.parse import quote

API_KEY = os.environ.get("GEMINI_API_KEY")
if not API_KEY:
    print("エラー: 環境変数 GEMINI_API_KEY が設定されていません。")
    print("  $env:GEMINI_API_KEY = 'your-key-here'  を実行してから再試行してください。")
    exit(1)

URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={API_KEY}"

# ryouri フォルダは movie/ の2つ上（Desktop 直下）にある
RYOURI_DIR = Path(__file__).parent.parent.parent / "ryouri"


def slugify(s):
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return re.sub(r"^-+|-+$", "", s)


def esc(s):
    return html_module.escape(str(s), quote=True)


def call_gemini(prompt):
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"responseMimeType": "application/json"},
    }
    req = urllib.request.Request(
        URL,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    with urllib.request.urlopen(req) as resp:
        result = json.loads(resp.read().decode("utf-8"))
        text = result["candidates"][0]["content"]["parts"][0]["text"]
        return json.loads(text)


def build_detail_prompt(schema, item):
    sections = schema["detail_sections"]

    # detail_sections のキーに言及している制約はステップ3用
    section_keys = {s["key"] for s in sections}
    detail_constraints = [
        c for c in schema.get("data_constraints", [])
        if any(k in c for k in section_keys)
    ]
    constraints_text = "\n".join(f"- {c}" for c in detail_constraints)
    if not constraints_text:
        constraints_text = "- 各セクション100〜200字程度"
    constraints_text += "\n- マークダウン記号（**、##、- など）を使わないこと"

    item_lines = "\n".join(
        f"- {f['label']}: {item.get(f['name'], '')}"
        for f in schema["fields"]
    )

    sections_desc = "\n".join(
        f'- {s["key"]}: {s["label"]}（{"文章" if s["type"] == "paragraph" else "箇条書き"}）'
        for s in sections
    )

    output_format = {s["key"]: f"（{s['label']}のテキスト）" for s in sections}

    return f"""以下の映画について、各セクションの内容を日本語で生成してください。

# 映画情報
{item_lines}

# 生成するセクション
{sections_desc}

# 制約
{constraints_text}

# 出力JSON形式
{json.dumps(output_format, ensure_ascii=False, indent=2)}

出力はJSONのみ。説明文は不要。"""


def render_section(section, content):
    label = esc(section["label"])
    key = section["key"]
    text = content.get(key, "")

    if section["type"] == "list":
        items_src = text if isinstance(text, list) else [text]
        items_html = "\n".join(f"      <li>{esc(t)}</li>" for t in items_src)
        return f"""
<div class="panel">
  <p class="section-title">{label}</p>
  <ul class="disclaimer-list">
{items_html}
  </ul>
</div>"""
    else:
        return f"""
<div class="panel">
  <p class="section-title">{label}</p>
  <p style="font-size:.92rem; line-height:1.8;">{esc(text)}</p>
</div>"""


def render_html(schema, item, content):
    primary_field = next((f for f in schema["fields"] if f.get("is_primary")), schema["fields"][0])
    slug_field = next((f for f in schema["fields"] if f.get("is_slug")), None)
    filter_field_name = schema["filter_field"]

    title = item.get(primary_field["name"], "")
    subtitle = item.get(slug_field["name"], "") if slug_field else ""
    domain = schema["domain"]

    # ジャンル（メインフィルター）を先頭タグに
    genre_val = item.get(filter_field_name, "")
    tags_html = f'<span class="tag">{esc(genre_val)}</span>'

    # 数値・その他フィールドをタグとして追加（主キー・スラッグ・監督・キャストは除く）
    skip_names = {primary_field["name"], "director", "main_cast"}
    if slug_field:
        skip_names.add(slug_field["name"])
    for f in schema["fields"]:
        if f["name"] in skip_names or f.get("is_filter"):
            continue
        val = item.get(f["name"])
        if val is not None and val != "":
            tags_html += f'<span class="tag">{esc(f["label"])}: {esc(val)}</span>'

    # 監督・キャスト情報行
    info_lines = ""
    for f in schema["fields"]:
        if f["name"] in ("director", "main_cast"):
            val = item.get(f["name"], "")
            if val:
                info_lines += f'  <p style="margin-top:8px; font-size:.9rem; color:var(--sub);">{esc(f["label"])}: {esc(val)}</p>\n'

    sections_html = "".join(render_section(s, content) for s in schema["detail_sections"])

    search_url = f"https://www.google.com/search?q={quote(title + ' ' + subtitle)}"

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(title)} - {esc(domain)}</title>
<link rel="stylesheet" href="../style.css?v=1">
</head>
<body>
<header>
  <h1>{esc(domain)}</h1>
  <p class="lead"><a href="../index.html" class="back-link">&larr; 一覧に戻る</a></p>
</header>

<div class="panel">
  <p class="page-heading">{esc(title)}</p>
  <p class="page-subtext">{esc(subtitle)}</p>
  <div class="tags">{tags_html}</div>
{info_lines}</div>
{sections_html}
<div class="panel">
  <div class="searchbtns">
    <a href="{search_url}" target="_blank" rel="noopener">Googleで詳しく調べる</a>
  </div>
  <div class="notice">ボタンを押すとGoogle検索結果が新しいタブで開きます。</div>
</div>

<footer>
  <div class="footer-links">
    <a href="../index.html">一覧に戻る</a>
  </div>
</footer>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description="Step 3: 個別詳細ページ生成")
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--limit", type=int, help="先頭N件のみ生成（動作確認用）")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    schema = json.loads((outdir / "schema.json").read_text(encoding="utf-8"))

    data_js = (outdir / "data.js").read_text(encoding="utf-8")
    start = data_js.index("[")
    end = data_js.rindex("]") + 1
    items = json.loads(data_js[start:end])

    # style.css を ryouri からコピー（なければ）
    css_dest = outdir / "style.css"
    if not css_dest.exists():
        css_src = RYOURI_DIR / "style.css"
        if css_src.exists():
            shutil.copy(css_src, css_dest)
            print(f"style.css をコピーしました: {css_dest}")
        else:
            print(f"警告: style.css が見つかりません: {css_src}")

    pages_dir = outdir / "pages"
    pages_dir.mkdir(exist_ok=True)

    slug_field = next((f for f in schema["fields"] if f.get("is_slug")), None)
    primary_field = next((f for f in schema["fields"] if f.get("is_primary")), schema["fields"][0])
    targets = items[:args.limit] if args.limit else items

    print(f"[Step 3] {len(targets)}件の詳細ページを生成します...")
    generated, failed = [], []

    for i, item in enumerate(targets, 1):
        slug_val = item.get(slug_field["name"], f"item-{i}") if slug_field else f"item-{i}"
        slug = slugify(slug_val)
        out_path = pages_dir / f"{slug}.html"

        if out_path.exists():
            print(f"  [{i}/{len(targets)}] スキップ（既存）: {slug}.html")
            continue

        title_val = item.get(primary_field["name"], slug)
        print(f"  [{i}/{len(targets)}] {title_val} ...")

        try:
            prompt = build_detail_prompt(schema, item)
            content = call_gemini(prompt)
            out_path.write_text(render_html(schema, item, content), encoding="utf-8")
            generated.append((slug, title_val))
            time.sleep(1.0)
        except Exception as e:
            print(f"    -> エラー: {e}")
            failed.append(title_val)

    print(f"\n完了: {len(generated)}件生成 / {len(failed)}件失敗")
    for slug, title in generated:
        print(f"  {pages_dir / (slug + '.html')}")


if __name__ == "__main__":
    main()
