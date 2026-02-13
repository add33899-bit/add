---
description: Remotion動画プロジェクト初期セットアップ
---

# 新規動画セットアップコマンド

動画素材を入れ替えた際に実行する「リセット＆土台作り」コマンドです。
**ノイズ除去 → Whisper → ジェットカット → 字幕生成 → 動画生成** のフルワークフローを実行します。

## 目的

YouTuberのように息継ぎの間が極限までカットされ、その速いテンポに字幕が1フレームの狂いもなく追従する状態を作る。

## ワークフロー

```
1. ノイズ除去 → 2. Whisper文字起こし → 3. ジェットカット計算 → 4. 字幕生成 → 5. 動画生成
```

## マシンガントーク仕様

```javascript
PRE_PADDING            = 0.20秒   // 話し始め保護（発話開始前のマージン）
POST_PADDING           = 0.15秒   // 話終わり保護（単語終了後の余韻）
MERGE_GAP              = 0.08秒   // これ以下の隙間は繋げる（不自然な途切れ防止）
MAX_WORD_DURATION      = 0.6秒    // 1ワードの最大長（Whisper誤検出対策）
MAX_SHORT_WORD_DURATION = 0.4秒   // 1-2文字のワードの最大長（より厳格）
FPS                    = 30
```

## 前提条件

- `public/main-video.mp4` に動画ファイルが配置されていること
- ffmpeg、Node.js、Python (mlx-whisper) 環境がインストールされていること

## 実行フロー

### Step 1: 環境リセット

```bash
rm -f public/main-video-denoised.mp4
rm -f public/main-video-cut.mp4
rm -f src/transcripts/whisper.json
rm -f src/cuts/cut_segments.json
rm -f src/Subtitles/subtitles_shifted.json
```

### Step 2: ノイズ除去

音声のノイズを除去してWhisperの精度を向上させる:

```bash
node scripts/denoise_audio.js -i public/main-video.mp4 -o public/main-video-denoised.mp4
```

ノイズ除去設定:
- ハイパスフィルタ: 80Hz以下をカット（ハム音除去）
- ローパスフィルタ: 12000Hz以上をカット（ヒスノイズ除去）
- FFTデノイズ: -20dB

### Step 3: Whisper実行（単語レベルタイムスタンプ必須）

**必ず `word_timestamps=True` でワードタイムスタンプ付きJSONを出力すること。**

```bash
source venv/bin/activate && python scripts/transcribe_local.py public/main-video-denoised.mp4 -o src/transcripts/whisper.json
```

出力形式の確認ポイント:
- `segments[].words[]` 配列が存在すること
- 各wordに `start`, `end` が含まれること

### Step 4: ジェットカット計算

```bash
node scripts/jetcut_calculator.js
```

このスクリプトが行う処理:
1. **ワード抽出**: whisper.json の segments > words を展開
2. **異常ワード検出**: 0.5秒以上のワードは切り詰め（Whisper誤検出対策）
3. **残す区間計算**: 各単語の前後にパディングを追加
4. **マージ処理**: 隙間0.05秒以下は結合（不自然な途切れ防止）
5. **字幕シフト**: 各字幕の手前で「合計何秒カットされたか」を計算
6. **出力**: `src/cuts/cut_segments.json`

### Step 5: 台本ベース字幕生成

```bash
source venv/bin/activate && python scripts/generate_subtitles_for_cuts.py
```

台本（`public/script.txt`）とWhisperタイムスタンプを照合して字幕を生成:
- 出力: `src/Subtitles/subtitles_shifted.json`

### Step 6: カット済み動画生成

```bash
node scripts/generate_ffmpeg_cuts.js
```

ffmpegで事前にカット済み動画を生成:
- 出力: `public/main-video-cut.mp4`

### Step 7: 完了通知

```bash
say "動画編集ワークフローが完了しました"
```

## 統合コマンド（フルワークフロー）

すべてのステップを一括実行:

```bash
node scripts/full_workflow.js
```

ノイズ除去をスキップする場合:

```bash
node scripts/full_workflow.js --skip-denoise
```

## 出力ファイル

| ファイル | 説明 |
|---------|------|
| `public/main-video-denoised.mp4` | ノイズ除去済み動画 |
| `src/transcripts/whisper.json` | Whisper出力（ワードタイムスタンプ付き） |
| `src/cuts/cut_segments.json` | ジェットカット用セグメント＋カット区間 |
| `src/Subtitles/subtitles_shifted.json` | カット後の時間軸に同期した字幕 |
| `public/main-video-cut.mp4` | カット済み動画（Remotion用） |

## Remotion側の設定

### jumpCutUtils.ts

```typescript
export const USE_PRECUT_VIDEO = true;  // カット済み動画を使用
export const VIDEO_SOURCE = 'main-video-cut.mp4';
```

### MainVideo.tsx

- `USE_PRECUT_VIDEO=true` の場合、`main-video-cut.mp4` を通常再生
- 字幕は `subtitles_shifted.json` を使用

## 使用例

```
ユーザー: /new-video
Claude: フルワークフローを実行します
        1. ノイズ除去...
        2. Whisper文字起こし...
        3. ジェットカット計算...
        4. 字幕生成...
        5. 動画生成...
        完了！
```

## 次のステップ

1. `npm run dev` でプレビュー確認
2. 息継ぎの間が極限までカットされていることを確認
3. 字幕が1フレームの狂いもなく追従していることを確認
