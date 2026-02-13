---
description: Remotion動画制作ワークフロー
---

# Remotion動画制作ワークフロー

`video-producer` エージェントを起動して、動画制作の全工程を自動実行します。

## 入力
- 音声/動画ファイルパス: $ARGUMENTS（デフォルト: public/main-video.mp4）

## 重要ルール

### 字幕
- **sentences.jsonから直接変換**（SRT経由しない）
- **1文 = 1行**（改行なし、テンポ重視）
- **15文字以上の字幕は分割を検討**
- 台本（public/script.txt）と照合して誤認識を修正

### 字幕の色ルール
| 色 | スタイル | 用途 | 割合 |
|----|---------|------|------|
| 赤 | `warning` | 危険、重要、注意、警告 | 15-20% |
| 青 | `blue` | 失敗、避けたい未来、ネガティブ体験 | 15-20% |
| 金 | `success` | 得たい未来、メリット、ベネフィット | 10-15% |
| 白 | `normal` | 基本テロップ | 50-60% |

### 字幕色の統一ルール
- **3つセットでテンポよく発言している部分は同じ色に統一**
- 例: 「とりあえず煽る」「とりあえず夢を見せる」「とりあえず再生が取れる」→ 全部赤

### 左上タイトル
- **サイズ: 1.5倍（fontSize: 48px）**
- padding: 27px 54px
- borderRadius: 18px
- 背景: rgba(0, 0, 0, 0.7)
- 色: 白（#FFFFFF）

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
| 無音しきい値 | -35dB | これ以下を無音と判定（キツめ） |
| 最小無音時間 | 0.3秒 | これ以上続く無音をカット |
| マージン | 0.05秒 | 冒頭・語尾保護 |

**音ズレ防止**: trim/atrim + concat filter 方式

### SE（効果音）
- **全セグメントの20-30%に効果音を配置**
- テロップの内容に合わせて適切な効果音を選択

## 実行

```
Task tool:
- subagent_type: "video-producer"
- prompt: "$ARGUMENTS を使って動画制作ワークフローを実行してください"
```

## ワークフロー（順番に実行）

### Phase 0: 前処理（ノイズ除去・ジェットカット）

#### Step 0.1: 環境確認
- main-video.mp4, BGM/, se/ を確認
- FPS確認（settings.jsonと一致）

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
- 無音部分を自動カット（音ズレなし）
- 以降は main-video-cut.mp4 を使用

### Phase 1: 文字起こし（ワードタイムスタンプ形式）

#### Step 1.1: Whisper文字起こし
```bash
python scripts/transcribe.py public/main-video-cut.mp4
# → transcripts/main-video-cut.json
```

#### Step 1.2: 文結合
```bash
python scripts/combine_sentences.py transcripts/main-video-cut.json
# → transcripts/main-video-cut.sentences.json
```

#### Step 1.3: 文編集
```
Task tool:
- subagent_type: "sentence-editor"
- prompt: "transcripts/main-video-cut.sentences.json を読み込んで、誤字修正と固有名詞変換を行ってください。"
```

### Phase 2: テロップ生成

#### Step 2.1: subtitleData生成
```
Task tool:
- subagent_type: "subtitle-converter"
- prompt: "transcripts/main-video-cut.sentences.json を読み込んで subtitleData.ts に変換してください。FPSは settings.json の値を使用してください。"
```

#### Step 2.2: テロップ調整
```
Task tool:
- subagent_type: "subtitle-adjuster"
- prompt: "subtitleData.ts を診断してください。誤変換、highlight確認を行ってください。"
```

#### Step 2.3: 強調テンプレート適用
- **warning**: 警告、危険、ネガティブ（15-20%）
- **success**: 重要ポイント、ポジティブ（10-15%）
- **normal**: 基本テロップ（60-70%）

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
- prompt: "subtitleData.ts を分析して、seData.ts を生成してください。全セグメントの20-30%に配置。"
```

#### Step 3.3: BGM設定
- BGM_DURATION_FRAMES設定
- BGM volume は **0.075** に設定

### Phase 4: 画像（Gemini Pro）

#### Step 4.1: プロンプト生成（日本語テキスト抽出）
```
Task tool:
- subagent_type: "prompt-generator"
- prompt: "subtitleData.ts を分析して、画像プロンプトを生成してください。

【重要】日本語テキスト抽出:
1. 各シーンの字幕からキーフレーズを抽出（6文字以内推奨）
2. プロンプトに 'Include large Japanese text: [フレーズ]' を含める
3. 例: 月10万円、3ステップ、注意！、答え＝受託

プロンプト形式:
- 図解: 'Japanese infographic with LARGE text: [日本語]'
- 写真: 'Photo with Japanese text overlay: [日本語]'"
```

**日本語テキスト抽出ルール**:
| 字幕内容 | 抽出フレーズ |
|---------|-------------|
| 「月10万円を目指す」 | 月10万円 |
| 「3つのステップで」 | 3ステップ |
| 「これが落とし穴」 | 注意！ |
| 「答えは受託です」 | 答え＝受託 |

#### Step 4.2: 画像生成（gemini-image-generatorスキル・ブラウザ自動化）
- batch_generator.py で単一ブラウザセッションで一括生成
- jobs JSONファイルを作成 → `batch_generator.py --jobs jobs.json --show-browser`
- **プロンプトに日本語テキスト指示を含める**
- ログイン要求時はユーザーに手動ログインを依頼
- 生成後、テキストが正しく表示されているか確認

#### Step 4.3: 画像挿入
```
Task tool:
- subagent_type: "image-inserter"
- prompt: "生成された画像を insertImageData.ts に追加してください。字幕タイミングに完全同期。"
```

#### Step 4.4: 挿入動画ダウンロード・配置（サムネイル確認付き）
```
Task tool:
- subagent_type: "video-inserter"
- prompt: "subtitleData.ts を分析して、挿入動画を配置してください。

【重要】サムネイル確認フロー:
1. Mixkitから動画をダウンロード
2. ffmpegでサムネイル抽出（3枚/動画）
3. Readツールでサムネイルを目視確認
4. 字幕内容と適合しているか判断
5. 不適切な場合は別の動画を検索・再ダウンロード
6. 確認済み動画のみinsertVideoData.tsに追加

サムネイル抽出コマンド:
mkdir -p public/挿入動画/thumbnails
ffmpeg -i '動画.mp4' -vf 'fps=1/3,scale=320:-1' -frames:v 3 'thumbnails/動画_%02d.jpg'

画像挿入と重複しないように配置。"
```

**挿入動画ルール**:
- Mixkitからフリー素材をダウンロード
- **サムネイルを目視確認してから採用**
- 字幕の内容に合わせた動画選定
- 日本語コンテンツとして違和感がないか確認
- 10-20%のシーンに配置
- 画像挿入箇所とは重複させない

### Phase 5: 出力

#### プレビュー
```bash
npm run dev
```

#### 書き出し
```bash
npx remotion render src/index.ts MainVideo output/final.mp4
```

## 使用するエージェント
- `sentence-editor` - 文編集（誤字修正・固有名詞変換）
- `subtitle-converter` - sentences.json → subtitleData.ts 変換
- `subtitle-adjuster` - テロップ品質チェック
- `title-generator` - 左上タイトル生成
- `se-placer` - 効果音配置（**20-30%ルール**）
- `prompt-generator` - 画像プロンプト生成
- `image-inserter` - 画像挿入
- `video-inserter` - 挿入動画ダウンロード・配置（Mixkit使用）

## 使用するスクリプト
- `scripts/denoise.py` - ノイズ除去（FFT + バンドパス）
- `scripts/jet_cut.py` - ジェットカット（音ズレなし）
- `scripts/transcribe.py` - Whisper API文字起こし（ワードタイムスタンプ）
- `scripts/combine_sentences.py` - ワード→文単位に結合

## 使用するスキル
- `denoise-rules` - ノイズ除去ルール
- `jet-cut-rules` - ジェットカットルール
- `subtitle-convert-rules` - 字幕変換ルール
- `subtitle-rules` - テロップ調整ルール
- `title-rules` - タイトル生成ルール
- `se-rules` - SE配置ルール（20-30%）
- `prompt-rules` - プロンプト生成ルール
- `image-insert-rules` - 画像挿入ルール
- `insert-video-rules` - 挿入動画ルール（Mixkitダウンロード含む）
- `gemini-image-generator` - 画像生成

---

## 完了通知

```bash
say "すべての動画生成プロセスが完了しました。確認してください。"
```
