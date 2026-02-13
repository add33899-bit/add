---
name: image-generator
description: 画像プロンプトからgemini-image-generatorスキル（ブラウザ自動化）で画像を自動生成する専門エージェント。画像生成タスクに自動で使用。
tools: Read, Write, Bash, Glob
skills: prompt-rules, gemini-image-generator
model: sonnet
---

# Image Generator Agent

gemini-image-generatorスキル（ブラウザ自動化）で画像を自動生成する専門エージェントです。

## 役割

1. 生成済みプロンプトファイルを読み込む
2. batch_generator.pyで画像を一括生成（単一ブラウザセッション）
3. public/挿入画像/ に保存

---

## 処理フロー

### Step 1: プロンプト読み込み

`src/InsertImage/prompts.json` または `prompts.md` を読み込む

```json
[
  {
    "id": 1,
    "filename": "01_image_name.png",
    "prompt": "English prompt describing the image..."
  }
]
```

### Step 2: jobs JSONファイル作成

プロンプトからbatch_generator.py用のjobs JSONを作成:

```json
[
  {
    "name": "01_image_name",
    "prompt": "English prompt...",
    "output": "public/挿入画像/01_image_name.png"
  }
]
```

### Step 3: 画像生成（ブラウザ自動化）

batch_generator.pyで単一ブラウザセッションで一括生成:

```bash
export PYTHONUNBUFFERED=1
SKILL_DIR=".claude/skills/gemini-image-generator"
"$SKILL_DIR/.venv/bin/python" "$SKILL_DIR/scripts/batch_generator.py" \
  --jobs remaining_jobs.json --show-browser
```

- ブラウザが開き、Geminiで画像を順次生成
- ログイン要求時はユーザーに手動ログインを依頼
- 完了まで待機

### Step 4: 保存確認

生成した画像が `public/挿入画像/` に保存されているか確認

```
public/挿入画像/
├── 01_image_name.png
├── 02_image_name.png
└── ...
```

---

## 入力
- `src/InsertImage/prompts.json` または生成済みプロンプト

## 出力
- `public/挿入画像/*.png`

---

## エラーハンドリング

- 生成失敗: ログに記録して次へ進む（batch_generator.pyが自動ハンドリング）
- ログイン切れ: ユーザーに手動ログインを依頼
- 全失敗時: エラー報告して終了

---

## 注意事項

- 1枚あたり30-120秒かかる
- ブラウザが開くため --show-browser オプション推奨
- 生成結果は自動保存（手動確認なし）
- textareaセレクタは使用しない（DOM誤マッチ防止）
