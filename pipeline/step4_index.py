import os
import json
import re
import html as html_module
import argparse
from pathlib import Path

# このスクリプトは API 不要（schema.json と data.js から生成）


def slugify(s):
    s = s.lower()
    s = re.sub(r"[^a-z0-9]+", "-", s)
    return re.sub(r"^-+|-+$", "", s)


def esc(s):
    return html_module.escape(str(s), quote=True)


def build_index(schema, items):
    domain = schema["domain"]
    item_label = schema["item_label"]
    categories = schema["categories"]
    filter_field = schema["filter_field"]

    primary_field = next(f for f in schema["fields"] if f.get("is_primary"))
    slug_field = next((f for f in schema["fields"] if f.get("is_slug")), None)

    # サブタイトルに使うフィールド（スラッグフィールド = 原題など）
    subtitle_field = slug_field

    # カードに表示するメタ情報フィールド（主キー・スラッグ・フィルター・キャスト除く）
    meta_fields = [
        f for f in schema["fields"]
        if not f.get("is_primary")
        and not f.get("is_slug")
        and not f.get("is_filter")
        and f["name"] not in ("main_cast",)
    ]

    # filter_field の label
    filter_label = next(
        (f["label"] for f in schema["fields"] if f["name"] == filter_field), filter_field
    )

    # スラッグフィールド名
    slug_field_name = slug_field["name"] if slug_field else primary_field["name"]
    primary_field_name = primary_field["name"]
    subtitle_field_name = subtitle_field["name"] if subtitle_field else ""

    # カードのメタ情報フィールド名リスト（JS埋め込み用）
    meta_fields_js = json.dumps(
        [{"name": f["name"], "label": f["label"]} for f in meta_fields],
        ensure_ascii=False
    )

    categories_js = json.dumps(categories, ensure_ascii=False)

    return f"""<!DOCTYPE html>
<html lang="ja">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1.0">
<title>{esc(domain)}</title>
<link rel="stylesheet" href="style.css?v=1">
</head>
<body>
<header>
  <h1>{esc(domain)}</h1>
  <p class="lead">{esc(filter_label)}で絞り込めます。カードをクリックすると詳細ページへ移動します。</p>
</header>

<div class="panel">
  <div class="controls" id="controls"></div>
  <div class="count" id="count"></div>
</div>

<div class="results" id="results"></div>

<footer>
  <div class="footer-links">
    <a href="index.html">トップへ</a>
  </div>
</footer>

<script src="data.js"></script>
<script>
const $ = id => document.getElementById(id);

// schema から取得した定数
const FILTER_FIELD   = {json.dumps(filter_field)};
const PRIMARY_FIELD  = {json.dumps(primary_field_name)};
const SUBTITLE_FIELD = {json.dumps(subtitle_field_name)};
const SLUG_FIELD     = {json.dumps(slug_field_name)};
const META_FIELDS    = {meta_fields_js};
const CATEGORIES     = {categories_js};

let selectedGenre = null;  // null = 全て表示

function slugify(s) {{
  return s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '');
}}

function renderControls() {{
  const chips = ['<span class="chip ' + (selectedGenre === null ? 'on' : '') + '" data-val="">すべて</span>'];
  CATEGORIES.forEach(cat => {{
    chips.push('<span class="chip ' + (selectedGenre === cat ? 'on' : '') + '" data-val="' + cat + '">' + cat + '</span>');
  }});

  $('controls').innerHTML = `
    <div class="field">
      <label><span>{esc(filter_label)}で絞り込む</span></label>
      <div class="chips" id="genre-chips">${{chips.join('')}}</div>
    </div>
  `;

  $('genre-chips').onclick = e => {{
    const chip = e.target.closest('.chip');
    if (!chip) return;
    selectedGenre = chip.dataset.val || null;
    renderControls();
    search();
  }};
}}

function search() {{
  const hits = DATA.filter(item => {{
    if (selectedGenre === null) return true;
    return item[FILTER_FIELD] === selectedGenre;
  }});
  render(hits);
}}

function renderCard(item) {{
  const title    = item[PRIMARY_FIELD]  || '';
  const subtitle = item[SUBTITLE_FIELD] || '';
  const genre    = item[FILTER_FIELD]   || '';
  const slug     = slugify(item[SLUG_FIELD] || title);

  // メタ情報タグ
  let tags = '<span class="tag">' + genre + '</span>';
  META_FIELDS.forEach(f => {{
    const val = item[f.name];
    if (val !== undefined && val !== null && val !== '') {{
      tags += '<span class="tag">' + f.label + ': ' + val + '</span>';
    }}
  }});

  const card = document.createElement('div');
  card.className = 'card';
  card.innerHTML = `
    <div class="leftcol">
      <div class="name">${{title}}</div>
      <div class="en">${{subtitle}}</div>
      <div class="tags">${{tags}}</div>
    </div>
  `;
  card.onclick = () => {{ window.location.href = 'pages/' + slug + '.html'; }};
  return card;
}}

function render(list) {{
  $('count').textContent = list.length + ' 件';
  const box = $('results');
  if (!list.length) {{
    box.innerHTML = '<div class="empty">該当する{esc(item_label)}が見つかりませんでした。</div>';
    return;
  }}
  box.innerHTML = '';
  list.forEach(item => box.appendChild(renderCard(item)));
}}

// 初期化
renderControls();
search();
</script>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser(description="Step 4: index.html 生成")
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()

    outdir = Path(args.outdir)
    schema = json.loads((outdir / "schema.json").read_text(encoding="utf-8"))

    data_js = (outdir / "data.js").read_text(encoding="utf-8")
    start = data_js.index("[")
    end = data_js.rindex("]") + 1
    items = json.loads(data_js[start:end])

    index_path = outdir / "index.html"
    if index_path.exists():
        print(f"index.html は既に存在します: {index_path}")
        print("上書きする場合は削除してから再実行してください。")
        return

    print(f"[Step 4] '{schema['domain']}' の index.html を生成します...")
    html = build_index(schema, items)
    index_path.write_text(html, encoding="utf-8")
    print(f"完了: {index_path}")


if __name__ == "__main__":
    main()
