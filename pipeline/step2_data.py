import os
import json
import argparse
import urllib.request
import urllib.error
import time
from pathlib import Path

API_KEY = os.environ.get("GEMINI_API_KEY")
if not API_KEY:
    print("エラー: 環境変数 GEMINI_API_KEY が設定されていません。")
    print("  $env:GEMINI_API_KEY = 'your-key-here'  を実行してから再試行してください。")
    exit(1)

URL = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={API_KEY}"

BATCH_SIZE = 15  # 1回のAPIリクエストで生成する件数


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


def build_prompt(schema, batch_size, already_titles):
    fields = [f for f in schema["fields"]]
    categories = schema["categories"]
    filter_field = schema["filter_field"]

    # step3用の制約（detail_sectionsキーを含む）は除外し、データ生成用の制約だけ使う
    section_keys = {s["key"] for s in schema.get("detail_sections", [])}
    data_constraints = [
        c for c in schema.get("data_constraints", [])
        if not any(k in c for k in section_keys)
    ]

    fields_json = json.dumps(
        [{"name": f["name"], "label": f["label"], "type": f["type"]} for f in fields],
        ensure_ascii=False, indent=2
    )
    categories_json = json.dumps(categories, ensure_ascii=False)
    constraints_text = "\n".join(f"- {c}" for c in data_constraints)

    exclude_note = ""
    if already_titles:
        titles_str = "、".join(already_titles)
        exclude_note = f"\n- 以下の作品は既に生成済みなので含めないこと: {titles_str}"

    return f"""以下の仕様に従って、{schema['domain']}のデータをちょうど{batch_size}件、JSON配列形式で出力してください。

# 各アイテムのフィールド定義
{fields_json}

# {filter_field} の選択肢（この中から1つ選ぶこと）
{categories_json}

# 制約事項
{constraints_text}{exclude_note}

出力はJSON配列のみ。説明文は不要。"""


def main():
    ap = argparse.ArgumentParser(description="Step 2: データ生成 -> data.js")
    ap.add_argument("--outdir", required=True, help="出力先フォルダ（schema.json があること）")
    args = ap.parse_args()

    outdir = Path(args.outdir)
    schema_path = outdir / "schema.json"
    if not schema_path.exists():
        print(f"エラー: schema.json が見つかりません: {schema_path}")
        print("先に step1_schema.py を実行してください。")
        exit(1)

    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    total = schema["count"]
    domain = schema["domain"]

    data_js_path = outdir / "data.js"
    if data_js_path.exists():
        print(f"data.js は既に存在します: {data_js_path}")
        print("上書きする場合は削除してから再実行してください。")
        return

    print(f"[Step 2] '{domain}' のデータを {total} 件生成します（{BATCH_SIZE}件 x {-(-total // BATCH_SIZE)} バッチ）...")

    all_items = []
    remaining = total

    while remaining > 0:
        batch_size = min(BATCH_SIZE, remaining)
        batch_num = (total - remaining) // BATCH_SIZE + 1
        print(f"  バッチ {batch_num}: {batch_size}件を生成中...")

        already = [item.get("title") or item.get(next(
            (f["name"] for f in schema["fields"] if f.get("is_primary")), ""
        )) for item in all_items]

        prompt = build_prompt(schema, batch_size, already)

        try:
            batch = call_gemini(prompt)
            all_items.extend(batch)
            print(f"    -> {len(batch)}件 取得成功（累計: {len(all_items)}件）")
            remaining -= batch_size
            if remaining > 0:
                time.sleep(3)
        except Exception as e:
            print(f"    -> エラー: {e}")
            break

    js_content = f"const DATA = {json.dumps(all_items, ensure_ascii=False, indent=2)};"
    data_js_path.write_text(js_content, encoding="utf-8")
    print(f"完了: {len(all_items)}件を {data_js_path} に保存しました。")


if __name__ == "__main__":
    main()
