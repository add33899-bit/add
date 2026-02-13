---
description: 動画の音声ノイズを除去
---

# ノイズ除去

ffmpegのafftdnフィルターを使用して動画の音声ノイズを除去します。

## 使い方

```bash
# 基本（デフォルトファイル）
/denoise

# 入力ファイル指定
/denoise public/recording.mp4

# 出力ファイル指定
/denoise public/recording.mp4 -o public/clean.mp4

# 強度調整
/denoise public/recording.mp4 -s 20
```

## デフォルト値

| 項目 | 値 |
|------|-----|
| 入力ファイル | `public/main-video.mp4` |
| 出力ファイル | `public/main-video-denoised.mp4` |
| 強度 | `12`（中程度） |
| ノイズフロア | `-50dB` |
| ハイパス | `80Hz` |
| ローパス | `8000Hz` |

## オプション

| オプション | 説明 | 例 |
|-----------|------|-----|
| `-o, --output` | 出力ファイルパス | `-o public/clean.mp4` |
| `-s, --strength` | ノイズ除去強度（0-100） | `-s 20`（強め） |
| `--noise-floor` | ノイズフロア（dB） | `--noise-floor -40` |
| `--highpass` | ハイパス周波数（Hz） | `--highpass 100` |
| `--lowpass` | ローパス周波数（Hz） | `--lowpass 6000` |
| `--no-bandpass` | バンドパス無効化 | `--no-bandpass` |

## 強度の目安

| 環境 | 推奨強度 |
|------|---------|
| スタジオ録音 | 5-8 |
| 自宅録音 | 10-15 |
| 屋外・雑踏 | 15-25 |
| 非常にノイジー | 25-40 |

## 処理内容

1. **afftdn**: FFTベースのノイズ除去（メイン）
2. **highpass**: 低周波ノイズ除去（エアコン、振動）
3. **lowpass**: 高周波ノイズ除去（ヒスノイズ）
4. **dynaudnorm**: 音量正規化

## 実行

```bash
python scripts/denoise.py $ARGUMENTS
```

## 次のステップ

ノイズ除去後は以下のワークフローに進む:

```bash
# 1. ジェットカット
/jet-cut public/main-video-denoised.mp4 -o public/main-video-cut.mp4

# 2. 文字起こし
/transcribe public/main-video-cut.mp4

# 3. または一括実行
/video
```

## 関連コマンド

- `/jet-cut` - ジェットカット（無音カット）
- `/video` - 動画制作ワークフロー全体
