---
description: Remotion動画制作ワークフロー
---

# Remotion動画制作ワークフロー

`video-producer` エージェントを起動して、動画制作の全工程を自動実行します。

## 入力
- 動画ファイルパス: $ARGUMENTS（デフォルト: public/main-video.mp4）

## 実行

```
Task tool:
- subagent_type: "video-producer"
- prompt: "$ARGUMENTS を使って動画制作ワークフローを実行してください"
```

## 品質基準（デフォルト設定）

### 字幕
- **sentences.jsonから直接変換**（SRT経由しない）
- **先行表示**: `SUBTITLE_OFFSET_SEC = -0.1`（音声より0.1秒先に表示）
- 改行（\n）は使用しない
- 台本テキスト（public/script.txt）を正として使用

### 字幕品質基準
- **最大文字数: 15文字**（ワードタイムスタンプで分割）
- **最低表示時間: 0.5秒**
- **平均文字数: 10-12文字**
- **同期精度: ±1秒以内**

### 字幕分割ルール（重要）
| 条件 | 閾値 | 説明 |
|------|------|------|
| 句読点 | 。！？ | 文末で分割 |
| ギャップ | 0.3秒 | 単語間の間で分割 |
| 文字数 | 12文字 | 超えたら分割 |

### 字幕の色ルール

#### プリセット1: 標準（デフォルト）
| 色 | スタイル | 用途 | 割合 |
|----|---------|------|------|
| 赤 | `red` | 危険、重要、注意、警告 | 15-20% |
| 青 | `blue` | 失敗、避けたい未来、ネガティブ体験 | 15-20% |
| 金 | `gold` | 得たい未来、メリット、ベネフィット | 10-15% |
| 白 | `normal` | 基本テロップ | 50-60% |

#### プリセット2: 共感重視
| 色 | スタイル | 用途 | 例 |
|----|---------|------|-----|
| 赤 | `red` | **他ビジネスの問題点** | 「赤字」「段ボールだらけ」「飽和してる」「利益が薄い」 |
| 青 | `blue` | **共感・問題提起** | 「在庫抱えるのは怖い」「無理そう」「しんどい」 |
| 金 | `gold` | **この副業のメリット** | 「在庫リスクゼロ」「自動で届く」「月5万円」 |
| 白 | `normal` | 基本テロップ、説明、挨拶 | その他すべて |

#### スタイル選択の文脈ルール
- **共感・問題提起**（blue）: 視聴者の不安を代弁、誤解の引用（後で覆す内容）
- **他ビジネス問題**（red）: メルカリ転売、せどりなど競合の問題点
- **この副業メリット**（gold）: 紹介するビジネスの利点
- **実際の警告**（red/プリセット1のみ）: 著作権侵害、規約違反など

### 前処理設定

#### ノイズ除去（denoise.py）
| パラメータ | 値 | 説明 |
|-----------|-----|------|
| 強度 | 12 | ノイズ除去量（dB） |
| ノイズフロア | -50dB | これ以下をノイズと判定 |
| ハイパス | 80Hz | 低周波ノイズ除去 |
| ローパス | 8000Hz | 高周波ノイズ除去 |

#### ジェットカット（jet_cut.py）
| パラメータ | 値 | 説明 |
|-----------|-----|------|
| 無音しきい値 | -25dB | これ以下を無音と判定（アグレッシブ） |
| 最小無音時間 | 0.08秒 | 短い間もカット |
| マージン | 0.02秒 | 冒頭・語尾保護（最小限） |

**効果**: 約30%の動画時間削減が期待できる

**音ズレ防止**: trim/atrim + concat filter 方式

---

## ワークフロー（順番に実行）

### Phase 0: 前処理（ノイズ除去・ジェットカット）

#### Step 0.1: 環境確認
- main-video.mp4 の存在確認
- FPS確認（settings.jsonと一致）
- BGM/, se/ の確認

#### Step 0.2: ノイズ除去（必須）
```bash
python scripts/denoise.py public/main-video.mp4 -o public/main-video-denoised.mp4
```
- Whisperの精度向上
- ジェットカットの無音検出精度向上

#### Step 0.3: ジェットカット（必須）
```bash
python scripts/jet_cut.py public/main-video-denoised.mp4 -o public/main-video-cut.mp4
```
- 無音部分を自動カット
- 以降は main-video-cut.mp4 を使用

### Phase 1: 文字起こし

#### Step 1.1: Whisper文字起こし
```bash
python scripts/transcribe.py public/main-video-cut.mp4
# → transcripts/main-video-cut.json
```

#### Step 1.2: 文分割（ワードタイムスタンプベース）
```bash
python scripts/combine_sentences.py transcripts/main-video-cut.json
# → transcripts/main-video-cut.sentences.json
```
**重要:** 以下の条件で自動分割
- 単語間ギャップ > 0.3秒
- 文字数 > 15文字
- 句読点（。！？）

#### Step 1.3: 台本同期（必須）
```bash
python3 scripts/sync_script_with_whisper_v16.py
# → transcripts/main-video-cut.synced.json
# → src/Subtitles/subtitleData.ts
```
**重要**: アンカー補正付き比例配置で台本テキストとWhisperタイムスタンプを同期
- 台本（public/script.txt）のテキストをそのまま使用
- 77個のアンカーパターンで確実な同期ポイントを確保
- アンカー間は文字数比例で配置（密集防止フィルタ付き）
- アンカー地点: ±0.0秒、補間地点: ±0.5秒以内の精度
- 台本と実際の発話の構造差により、±0.5秒が技術的限界

### Phase 2: テロップ装飾

#### Step 2.1: スタイル適用（必須）
```
Task tool:
- subagent_type: "general-purpose"
- prompt: "src/Subtitles/subtitleData.ts にスタイルを適用してください。

スタイルルール（共感重視プリセット）:
| スタイル | 条件 | 例 |
|---------|------|-----|
| red | 他ビジネスの問題点 | 赤字、段ボール、飽和、薄い、しんどい |
| blue | 共感・問題提起、引用符「」内 | 怖い、無理、嫌、引用 |
| gold | この副業のメリット | 自動、在庫持たない、売れ、ドル、万円 |
| normal | その他 | |

追加フィールド:
- highlight: []
- animation: gold/blueは'slideIn'、それ以外は'fadeOnly'

テキストとタイミングは変更せず、スタイルのみ適用。"
```

#### Step 2.2: テロップ品質チェック
```
Task tool:
- subagent_type: "subtitle-adjuster"
- prompt: "subtitleData.ts を診断してください。スタイル分布を確認し、問題を報告してください。"
```

#### Step 2.2: テロップ品質チェック
```
Task tool:
- subagent_type: "subtitle-adjuster"
- prompt: "subtitleData.ts を診断してください。誤変換、highlight確認を行い、問題を報告してください。"
```

### Phase 3: 装飾

#### Step 3.1: タイトル生成
```
Task tool:
- subagent_type: "title-generator"
- prompt: "subtitleData.ts を分析して、キャッチコピーを生成してください。"
```

#### Step 3.2: SE配置
```
Task tool:
- subagent_type: "se-placer"
- prompt: "subtitleData.ts を分析して、seData.ts を生成してください。"
```

#### Step 3.3: BGM設定
- BGM_DURATION_FRAMES = BGMファイルの長さ（秒）× FPS
- BGM volume は **0.075** に設定

### Phase 4: 画像・動画（全自動）

#### Step 4.1: プロンプト生成
```
Task tool:
- subagent_type: "prompt-generator"
- prompt: "subtitleData.ts を分析して、画像が必要なシーンを特定し、プロンプトを生成してください。"
```

#### Step 4.2: 画像生成（gemini-image-generatorスキル・ブラウザ自動化）

1. prompt-generatorが生成したプロンプトからjobs JSONを作成:
```json
[{"name": "01_image", "prompt": "...", "output": "public/挿入画像/01_image.png"}]
```

2. batch_generator.pyをバックグラウンドで実行:
```bash
export PYTHONUNBUFFERED=1
SKILL_DIR=".claude/skills/gemini-image-generator"
"$SKILL_DIR/.venv/bin/python" "$SKILL_DIR/scripts/batch_generator.py" \
  --jobs remaining_jobs.json --show-browser
```

- ブラウザが開き、Geminiで画像を順次生成（単一セッション）
- ログイン要求時はユーザーに手動ログインを依頼
- 完了まで待機（TaskOutputで進捗確認可能）
- 手動確認なしで自動生成・保存

#### Step 4.3: 画像挿入
```
Task tool:
- subagent_type: "image-inserter"
- prompt: "生成された画像を insertImageData.ts に追加してください。"
```

#### Step 4.4: 挿入動画配置
```
Task tool:
- subagent_type: "video-inserter"
- prompt: "subtitleData.ts と public/挿入動画/ を分析して、insertVideoData.ts を生成してください。画像挿入と重複しないように配置してください。"
```
- 既存の動画ファイルを使用
- 字幕タイミングに完全同期

### Phase 5: 出力

#### プレビュー
```bash
npm run dev
```

#### 書き出し
```bash
npx remotion render src/index.ts MainVideo output/final.mp4
```

---

## 使用するエージェント
- `sentence-editor` - 文編集（誤字修正・固有名詞変換）
- `subtitle-converter` - sentences.json → subtitleData.ts 変換
- `subtitle-adjuster` - テロップ品質チェック
- `title-generator` - 左上タイトル生成
- `se-placer` - 効果音配置
- `prompt-generator` - 画像プロンプト生成
- `image-generator` - 画像自動生成（Gemini API）
- `image-inserter` - 画像挿入
- `video-inserter` - 挿入動画配置

## 使用するスクリプト
- `scripts/denoise.py` - ノイズ除去
- `scripts/jet_cut.py` - ジェットカット（音ズレなし）
- `scripts/transcribe.py` - Whisper API文字起こし
- `scripts/combine_sentences.py` - ワード→文単位に結合
- `scripts/sync_script_with_whisper_v7.py` - 台本同期（アンカーワード方式）

## 使用するスキル
- `denoise-rules` - ノイズ除去ルール
- `jet-cut-rules` - ジェットカットルール
- `subtitle-convert-rules` - 字幕変換ルール
- `subtitle-rules` - テロップ調整ルール
- `title-rules` - タイトル生成ルール
- `se-rules` - SE配置ルール
- `prompt-rules` - プロンプト生成ルール
- `image-insert-rules` - 画像挿入ルール
- `insert-video-rules` - 挿入動画ルール

---

## 完了通知

```bash
say "すべての動画生成プロセスが完了しました。確認してください。"
```
