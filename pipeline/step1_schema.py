import os
import json
import argparse
import urllib.request
import urllib.error
from pathlib import Path

API_KEY = os.environ.get("GEMINI_API_KEY")
if not API_KEY:
    print("エラー: 環境変数 GEMINI_API_KEY が設定されていません。")
    print("  $env:GEMINI_API_KEY = 'your-key-here'  を実行してから再試行してください。")
    exit(1)

URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={API_KEY}"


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


def build_prompt(domain, count):
    return f"""あなたはWebサイトのデータ設計者です。
「{domain}」を題材にしたデータベースサイトを自動生成するために、適切なデータスキーマを設計してください。

# 要件
- 合計 {count} 件のアイテムをデータベースに収録する
- 各アイテムの詳細ページをHTMLで自動生成する
- トップページにはフィルター検索UIを設ける

# 出力するJSONのスキーマ定義

以下の形式で、{domain}に最適なスキーマをJSONで出力してください。

{{
  "domain": "{domain}",
  "item_label": "（アイテムの単称。例: 映画、料理、本）",
  "count": {count},
  "fields": [
    {{
      "name": "フィールド名（英語スネークケース）",
      "label": "表示名（日本語）",
      "type": "string または number",
      "is_primary": true または false（メインタイトルとなるフィールドは true。1つだけ）,
      "is_slug": true または false（URLスラッグに使う英語フィールドは true。1つだけ）,
      "is_filter": true または false（絞り込みUIに使うフィールドは true）
    }}
  ],
  "categories": ["フィルター用カテゴリ値1", "フィルター用カテゴリ値2"],
  "filter_field": "is_filter: true のフィールドのうちメインフィルターに使うフィールド名",
  "detail_sections": [
    {{
      "key": "セクションキー（英語）",
      "label": "セクション表示名（日本語）",
      "type": "paragraph（文章）または list（箇条書き）"
    }}
  ],
  "data_constraints": [
    "データ生成時にGeminiへ伝える制約・注意事項"
  ]
}}

# 設計の指針
- fields は {domain} を適切に表現できる必要十分な項目にすること（多すぎず少なすぎず）
- is_filter: true にするのは 1〜2 フィールドまで
- categories はメインフィルターの選択肢（4〜6個程度）
- detail_sections は詳細ページに表示するコンテンツセクション（2〜4個）
- data_constraints は後工程のデータ生成プロンプトにそのまま使える具体的な文言にすること

出力はJSONのみ。前後に説明文は不要。"""


def main():
    ap = argparse.ArgumentParser(description="Step 1: スキーマ設計")
    ap.add_argument("--domain", required=True, help="題材の分野名（例: 名作映画）")
    ap.add_argument("--count", type=int, default=30, help="生成件数")
    ap.add_argument("--outdir", required=True, help="出力先フォルダ")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    outdir.mkdir(parents=True, exist_ok=True)

    schema_path = outdir / "schema.json"
    if schema_path.exists():
        print(f"schema.json は既に存在します: {schema_path}")
        print("上書きする場合は削除してから再実行してください。")
        return

    print(f"[Step 1] '{args.domain}' のスキーマを Gemini に設計させています...")

    schema = call_gemini(build_prompt(args.domain, args.count))

    schema_path.write_text(json.dumps(schema, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"完了: schema.json を生成しました: {schema_path}")
    print()
    print(json.dumps(schema, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
