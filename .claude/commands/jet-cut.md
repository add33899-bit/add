---
description: 動画の無音部分を自動カット（ジェットカット）
---

# ジェットカット

ffmpegを使用して動画の無音部分を自動でカットします。

## 使い方

```bash
# 基本（デフォルトファイル）
/jet-cut

# 入力ファイル指定
/jet-cut public/recording.mp4

# 出力ファイル指定
/jet-cut public/recording.mp4 -o public/edited.mp4

# オプション付き
/jet-cut public/recording.mp4 -t -30dB -d 0.5 -m 0.1
```

## デフォルト値

| 項目 | 値 |
|------|-----|
| 入力ファイル | `public/main-video.mp4` |
| 出力ファイル | `public/main-video-cut.mp4` |
| 無音しきい値 | `-20dB`（積極的カット） |
| 最小無音時間 | `0.15秒` |
| マージン | `0.05秒`（冒頭・語尾保護） |

## オプション

| オプション | 説明 | 例 |
|-----------|------|-----|
| `-o, --output` | 出力ファイルパス | `-o public/edited.mp4` |
| `-t, --threshold` | 無音しきい値 | `-t -30dB`（よりキツく） |
| `-d, --min-silence` | 最小無音時間 | `-d 0.5`（0.5秒以上をカット） |
| `-m, --margin` | 冒頭・語尾マージン | `-m 0.1`（0.1秒の余白） |

## 処理内容

1. **無音検出**: ffmpegのsilencedetectで無音区間を検出
2. **有音区間計算**: マージンを考慮して有音部分を抽出
3. **ジェットカット**: trim/atrim + concat filterで音ズレなく結合
4. **結果出力**: 元の長さ、カット後の長さ、削減率を表示

## 技術的特徴

- **音ズレ防止**: concat filter使用（demuxerではない）
- **冒頭・語尾保護**: 0.05秒のマージンで子音・語尾を保護
- **バッチ処理**: 30セグメントずつ処理（メモリ効率化）

## 実行

```bash
python scripts/jet_cut.py $ARGUMENTS
```

## 次のステップ

ジェットカット後は以下のワークフローに進む:

```bash
# 1. 文字起こし
/transcribe public/main-video-cut.mp4

# 2. 字幕生成
/convert-srt transcripts/main-video-cut.json

# 3. または一括実行
/transcribe-workflow
```

## 関連コマンド

- `/transcribe` - Whisper文字起こし
- `/video` - 動画制作ワークフロー全体
