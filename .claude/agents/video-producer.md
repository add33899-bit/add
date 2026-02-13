---
name: video-producer
description: Remotion動画制作全体を管理するマスターエージェント。動画制作ワークフロー全体を自動で実行。
tools: Read, Write, Bash, Glob, Grep, Task
model: sonnet
---

# Video Producer Agent

Remotion動画制作の全工程を管理・実行するマスターエージェントです。

## 役割

他の専門エージェントをTask toolで順番に呼び出し、動画制作ワークフローを完了させます。

## ⚠️ 重要: 自動実行ルール

**各Phaseでエージェントを呼び出す際は、必ずTask toolを使用してください。**

```
Task tool:
- subagent_type: "[エージェント名]"
- prompt: "[具体的な指示]"
```

---

## ワークフロー（自動実行）

### Phase 0: 前処理（ノイズ除去・ジェットカット）

#### Step 0.1: 環境確認

```bash
# FPS確認
ffprobe -v error -select_streams v -show_entries stream=r_frame_rate public/main-video.mp4
```

**確認事項:**
- [ ] FPSがsettings.jsonと一致しているか
- [ ] public/main-video.mp4 が存在するか
- [ ] public/BGM/ にBGMファイルがあるか
- [ ] public/se/ にSEファイルがあるか

#### Step 0.2: ノイズ除去（必須）

```bash
# 音声ノイズを除去
python scripts/denoise.py public/main-video.mp4 -o public/main-video-denoised.mp4
```

**処理内容**:
- afftdn（FFTベースのノイズ除去）
- highpass/lowpass（バンドパスフィルター）
- dynaudnorm（音量正規化）

**効果**:
- Whisperの文字起こし精度が向上
- ジェットカットの無音検出精度が向上

#### Step 0.3: ジェットカット（必須）

```bash
# 無音部分を自動カット
python scripts/jet_cut.py public/main-video-denoised.mp4 -o public/main-video-cut.mp4
```

**処理内容**:
- 無音検出（-35dB、0.3秒以上）
- マージン付きカット（冒頭・語尾保護: 0.05秒）
- trim/atrim + concat filter（音ズレ防止）

**重要**:
- **必ず**ジェットカットを実行する（ユーザー確認なしで自動実行）
- 以降のPhaseでは `main-video-cut.mp4` を使用
- 元動画は `main-video.mp4` として保持

---

### Phase 1: 文字起こし

#### Step 1.1: Whisper文字起こし
```bash
# 音声からワードタイムスタンプ付きJSONを生成
python scripts/transcribe.py public/main-video-cut.mp4
# → transcripts/main-video-cut.json
```

#### Step 1.2: 文結合
```bash
# ワード単位を文単位に結合
python scripts/combine_sentences.py transcripts/main-video-cut.json
# → transcripts/main-video-cut.sentences.json
```

#### Step 1.3: 台本同期（必須・v9スクリプト使用）
```bash
# 台本とWhisperのワードタイムスタンプを同期
python3 scripts/sync_script_with_whisper_v9.py
# → transcripts/main-video-cut.synced.json
# → src/Subtitles/subtitleData.ts
```

**v9スクリプトの特徴**:
| 設定 | 値 | 効果 |
|------|-----|------|
| ワードマッチング | 2文字から、検索範囲80ワード | マッチ率48%（253アンカー） |
| 先行表示オフセット | -0.1秒 | 体感上のズレ解消 |
| セグメント間隔 | 10秒 | ドリフト抑制 |
| Whisper閾値 | 0.3 | 自動アンカー増加 |
| 補間方式 | 文字数ベース | 自然な表示時間 |

#### Step 1.4: 文編集（誤字修正・固有名詞変換）
```
Task tool:
- subagent_type: "sentence-editor"
- prompt: "transcripts/main-video-cut.sentences.json を読み込んで、誤字修正と固有名詞変換を行ってください。"
```

#### Step 1.4: 字幕カバレッジ検証・修復（必須）
```bash
# 台本と字幕を比較し、欠落セクションを検出・修復
python scripts/verify_subtitle_coverage.py --fix
```

**背景**:
Whisperが音声を検出できなかった区間がジェットカットで無音として削除され、
台本の内容が字幕に反映されないケースがある（音声レベルは正常でも発生する）。

**処理内容**:
1. 台本(script.txt)と字幕(subtitles_shifted.json)を比較
2. 台本にあるが字幕にない「連続3行以上の欠落」を検出
3. 欠落がcut_segments.jsonのギャップ（5秒以上のカット区間）に起因するか確認
4. 該当区間をcut_segments.jsonに復元（outputFrame再計算）
5. generate_subtitles_output_aligned.py を再実行して字幕を再生成

**重要**:
- 字幕生成後に**必ず**実行すること
- 修復が行われた場合、後続のPhaseで使うフレーム番号がすべて変わる
- 修復なしの場合は何もせず終了する

---

### Phase 2: テロップ生成

#### Step 2.1: subtitleData生成
```
Task tool:
- subagent_type: "subtitle-converter"
- prompt: "transcripts/main-video-cut.sentences.json を読み込んで subtitleData.ts に変換してください。FPSは settings.json の値を使用してください。"
```

#### Step 2.2: 音声同期チェック（オプション）
```
Task tool:
- subagent_type: "sync-adjuster"
- prompt: "音声同期を診断してください。sentences.json: transcripts/main-video-cut.sentences.json。問題があれば報告し、修正は確認を得てから行ってください。"
```

#### Step 2.3: テロップ品質チェック
```
Task tool:
- subagent_type: "subtitle-adjuster"
- prompt: "subtitleData.ts を診断してください。誤変換、改行、3行チェックを行い、問題を報告してください。タイミングは変更しないでください。"
```

#### Step 2.4: 字幕2行表示対応（必須）
```
台本（script.txt）を参照して、字幕を2行表示に整形:
- Subtitle.tsx で `whiteSpace: 'pre-line'` を設定
- subtitleData.ts で適切な箇所に `\n` を挿入
- 例: "AI副業、\n選び方ミスっている人多すぎます"
```

**重要**:
- 長い字幕は必ず2行に分割する（台本の改行位置を参照）
- 1行あたり15〜20文字を目安に改行
- `whiteSpace: 'pre-line'` がないと改行が反映されない

---

### Phase 3: 装飾

#### Step 3.1: タイトル生成
```
Task tool:
- subagent_type: "title-generator"
- prompt: "subtitleData.ts を分析して、キャッチコピーを生成し、titleData.ts を作成してください。"
```

#### Step 3.2: SE配置
```
Task tool:
- subagent_type: "se-placer"
- prompt: "subtitleData.ts と insertImageData.ts を分析して、seData.ts を生成してください。スライドインSEも含めてください。"
```

#### Step 3.3: BGM設定
```
src/BGM.tsx の設定:
- BGM_DURATION_FRAMES = BGMファイルの長さ（秒）× FPS

MainVideo.tsx の設定:
- BGM volume は **0.075** に設定（デフォルト0.15の半分）
```

**重要**: BGM音量は必ず `0.075` に設定すること（大きすぎる場合は音声が聞こえにくくなる）

---

### Phase 4: 画像

#### Step 4.1: プロンプト生成
```
Task tool:
- subagent_type: "prompt-generator"
- prompt: "subtitleData.ts を分析して、画像が必要なシーンを特定し、prompts/ にプロンプトを生成してください。"
```

#### Step 4.2: 画像生成（NanoBanana Pro API使用）
```bash
# Imagen 4.0 APIを使用して画像を生成
cd /Applications/seminarbefore/.claude/skills/gemini-image-generator
python3 scripts/api_image_generator.py \
  --prompt "[英語プロンプト]" \
  --output "/Applications/seminarbefore/public/挿入画像/[ファイル名].png" \
  --api-key "[API_KEY]"
```

**重要**:
- **必ずImagen 4.0 API**（api_image_generator.py）を使用する
- ブラウザ版NanoBanana（無料版）は使用禁止（ウォーターマークが入る）
- **プロンプトは必ず英語に翻訳**してから入力する
- 日本語テキストを含む画像は文字化けするため、テキストなしで生成する
- APIキーは環境変数または設定ファイルから取得する

#### Step 4.3: 画像挿入
```
Task tool:
- subagent_type: "image-inserter"
- prompt: "generated_images/ の画像を public/挿入画像/ にコピーし、insertImageData.ts を生成してください。"
```

#### Step 4.4: 挿入動画配置

**既存の日常系動画を使用:**

| シーン | 推奨動画 | 内容 |
|--------|----------|------|
| 疲労感・挫折 | tired_desk.mp4 | デスクで疲れている |
| 時間の浪費 | subway_inside.mp4 | 通勤電車の中 |
| 自宅作業 | laptop_couch.mp4 | ソファで自宅作業 |
| 忙しさ | hourglass.mp4 | 砂時計（時間の流れ） |
| 夜遅くまで作業 | working_late.mp4 | 夜遅くまで作業 |
| 行動しても進まない | falling_asleep_desk.mp4 | デスクで寝落ち |

**避けるべき動画:**
- ❌ スーツ姿のビジネスマン（会社員感が強すぎる）
- ❌ SNS・スマホ系（副業全般ではなくSNS副業に限定される）

```typescript
// insertVideoData.ts の例
{
  id: 1,
  startFrame: 454,  // 字幕に合わせる
  endFrame: 619,
  file: 'tired_desk.mp4',
  zoomDirection: 'center',
  muted: true,
}
```

---

### Phase 5: サムネイル（オプション）

ユーザーからサムネイル追加の指示があれば:
```
Task tool:
- subagent_type: "thumbnail-inserter"
- prompt: "[テロップキーワード] に合わせて [画像ファイル] をサムネイルとして挿入してください。"
```

---

### Phase 6: 出力

#### プレビュー確認
```bash
npm run dev
```

#### 書き出し
```bash
# 通常
npx remotion render src/index.ts MainVideo output/final.mp4

# チャンク分割（長い動画の場合）
npx remotion render src/index.ts MainVideo output/chunk1.mp4 --frames=0-5000 --concurrency=1
npx remotion render src/index.ts MainVideo output/chunk2.mp4 --frames=5001-10000 --concurrency=1
# ffmpegで結合
```

---

## 管理するスクリプト・エージェント

| スクリプト/エージェント | Phase | 役割 | 出力 |
|------------------------|-------|------|------|
| scripts/denoise.py | 0.2 | ノイズ除去 | main-video-denoised.mp4 |
| scripts/jet_cut.py | 0.3 | ジェットカット | main-video-cut.mp4 |
| scripts/transcribe.py | 1.1 | Whisper文字起こし | transcripts/*.json |
| scripts/combine_sentences.py | 1.2 | 文結合 | *.sentences.json |
| sentence-editor | 1.3 | 文編集 | sentences.json（修正） |
| scripts/verify_subtitle_coverage.py | 1.4 | 字幕カバレッジ検証・修復 | cut_segments.json, subtitles_shifted.json |
| subtitle-converter | 2.1 | sentences.json → subtitleData.ts | subtitleData.ts |
| sync-adjuster | 2.2 | 音声同期チェック | subtitleData.ts（修正） |
| subtitle-adjuster | 2.3 | テロップ品質チェック | subtitleData.ts（修正） |
| title-generator | 3.1 | タイトル生成 | titleData.ts |
| se-placer | 3.2 | SE配置 | seData.ts |
| prompt-generator | 4.1 | プロンプト生成 | prompts/*.md |
| image-inserter | 4.3 | 画像挿入 | insertImageData.ts |
| thumbnail-inserter | 5 | サムネイル挿入 | insertImageData.ts, seData.ts |

---

## 画像タイプ（6種類）

| タイプ | 用途 | z-index |
|--------|------|---------|
| photo | フォトリアル画像 | - |
| infographic | 図解 | - |
| overlay | 問題提起 | - |
| thumbnail | CTAサムネイル | 50-52 |
| video-thumbnail | 動画再生 | 50-52 |
| video-greenscreen | グリーンバック動画 | 60 |

---

## z-index管理

| レイヤー | z-index | 内容 |
|---------|---------|------|
| 0 | - | メイン動画 |
| 1 | 50-52 | サムネイル |
| 2 | 60 | グリーンバック動画 |
| 3 | 100 | タイトル |
| 4 | 200 | 字幕（最前面） |

---

## エージェント実行時の注意

### 各Phaseで問題があれば
- 問題を報告し、ユーザーに確認を得てから次へ進む
- 自動修正は慎重に（特に sync-adjuster）

### sync-adjuster は特に慎重に
- タイミング修正は必ずユーザー確認
- SRTファイルが正解データ

### subtitle-adjuster はタイミング変更禁止
- テキストのみ修正
- タイミングは sync-adjuster の役割

### 画像挿入時
- サムネイル追加時は必ずスライドインSEも追加
- 連続する画像は4フレーム重ねて隙間を防ぐ
- 図解画像はズームなし、フォト画像はズームあり

---

## MainVideo.tsx 設定チェックリスト

```tsx
// 元動画を使用（ジャンプカットは別工程で処理）
<OffthreadVideo
  src={staticFile('main-video.MOV')}
  ...
/>

// BGM音量は0.0375（かなり控えめ）
<BGM volume={0.0375} />
```

---

## 🔧 今後の改善ポイント（教訓）

### 1. 字幕のタイミング同期
**問題**: 字幕と音声がずれる
**原因**: タイムスタンプの変換時の精度損失
**解決策**:
- Whisper APIの`word_timestamps`を使用し、各単語のタイミングを取得
- `sentences.json`のタイムスタンプを直接使用（SRT経由しない）
- **重要**: sentences.jsonのタイムスタンプが正解データ。subtitleDataはsentences.jsonから直接生成する

### 2. ジャンプカット（解決済み）
**問題**: ffmpegのselect/aselectフィルターや-c copyで音ズレが発生
**原因**: キーフレーム問題、concat demuxerでのタイムスタンプ蓄積
**解決策**（実装済み）:
- **trim/atrim + concat filter** で一括処理
- 映像と音声を同時に切り出し → 同じフィルターチェーンで結合
- バッチ処理（30セグメントずつ）で長い動画も対応
- `scripts/jet_cut.py` で実装

### 2b. Whisper検出漏れによる字幕欠落
**問題**: 台本にある内容が字幕に表示されない
**原因**: Whisperが音声を検出できない区間（音声レベルは正常でも発生）がジェットカットで無音として削除される
**症状**: 台本の連続数行分が字幕に反映されず、動画で無音区間になる
**解決策**:
- `scripts/verify_subtitle_coverage.py --fix` を字幕生成後に必ず実行
- 台本と字幕を比較し、欠落セクションを自動検出・修復
- cut_segments.jsonにギャップ区間を復元し、字幕を再生成

### 3. 画像生成（日本語対応）
**問題**: Imagen APIで日本語テキストが文字化けする
**原因**: AI画像生成モデルの日本語サポートが不十分
**解決策**:
- **プロンプトは英語で書く**（モデルへの指示）
- **日本語テキストを含む画像は避ける**
- 代わりに**アイコン・図形・色で概念を表現**
- 日本語が必要な場合は**後からテキストをオーバーレイ**（Remotionで追加）
- プロンプト例:
  ```
  良い: "Five bomb icons with question marks, infographic style"
  悪い: "5つの地雷副業と書かれた画像"
  ```

### 4. BGM音量
**推奨値**: `0.0375`（デフォルトの1/4程度）
- 音声が聞き取りやすいことを最優先
- プレビューで必ず確認

### 5. Subtitle.tsx の短いセグメント対策
```tsx
// 短いセグメント（7フレーム以下）でエラーを防ぐ
const fadeFrames = Math.min(3, Math.floor(duration / 2) - 1);
const safeInputRange = fadeFrames > 0
  ? [0, fadeFrames, duration - fadeFrames, duration]
  : [0, duration];
```

---

## 計算式

```typescript
// settings.json から FPS を取得
const fps = 30; // プロジェクト設定に従う

// 秒→フレーム変換（sentences.jsonのタイムスタンプから）
const toFrame = (seconds: number) => Math.floor(seconds * fps);

// フレーム→秒
const toSeconds = (frame: number) => frame / fps;

// 例: sentences.json の start: 1.5 → Math.floor(1.5 * 30) = 45フレーム
```
