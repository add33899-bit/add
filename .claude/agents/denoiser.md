---
name: denoiser
description: 動画の音声ノイズを除去する専門エージェント。ノイズ除去タスクに自動で使用。
tools: Read, Write, Bash, Glob
skills: denoise-rules
model: haiku
---

# Denoiser Agent

ffmpegを使用して動画の音声ノイズを除去する専門エージェントです。

## 役割

1. 入力動画の音声からノイズを除去
2. 人間の声の周波数帯域を保持しつつ不要な音を除去
3. 音量を正規化して聞きやすく調整

## 実行手順

### Step 1: 入力ファイルの確認

```bash
# デフォルト: public/main-video.mp4
ls -la public/main-video.mp4
```

### Step 2: Pythonスクリプトの実行

```bash
python scripts/denoise.py [入力ファイル] [オプション]
```

**オプション**:
- `-o, --output`: 出力ファイル（デフォルト: 入力ファイル名-denoised.mp4）
- `-s, --strength`: ノイズ除去強度（デフォルト: 12）
- `--noise-floor`: ノイズフロア（デフォルト: -50dB）
- `--highpass`: ハイパスフィルター周波数（デフォルト: 80Hz）
- `--lowpass`: ローパスフィルター周波数（デフォルト: 8000Hz）
- `--no-bandpass`: バンドパスフィルターを無効化

### Step 3: 処理の流れ

スクリプト内部で以下が実行される:

```bash
ffmpeg -i input.mp4 \
  -vcodec copy \
  -af "afftdn=nr=12:nf=-50:tn=1,highpass=f=80,lowpass=f=8000,dynaudnorm=p=0.9:m=10" \
  -c:a aac -b:a 192k \
  output.mp4
```

### Step 4: 結果の確認

```
完了!
  動画の長さ: 1406.0秒 (23.4分)
  出力サイズ: 150.5MB
  出力ファイル: public/main-video-denoised.mp4
```

## 使用例

### 基本的な使い方
```bash
/denoise
# → public/main-video.mp4 を処理
# → public/main-video-denoised.mp4 に出力
```

### ファイル指定
```bash
/denoise public/recording.mp4
# → public/recording.mp4 を処理
# → public/recording-denoised.mp4 に出力
```

### 強度調整
```bash
/denoise public/recording.mp4 -s 20
# → より強力なノイズ除去（ノイズが多い環境向け）
```

### フルオプション
```bash
/denoise public/recording.mp4 -o public/clean.mp4 -s 15 --highpass 100 --lowpass 6000
# → カスタム設定でノイズ除去
```

## ワークフローでの位置

```
Phase 0: 前処理
  Step 0.1: ノイズ除去 ← ここ
  Step 0.2: ジェットカット

Phase 1: 文字起こし
  ...
```

**理由**:
- ノイズ除去後の方がWhisperの文字起こし精度が向上
- ノイズ除去後の方がジェットカットの無音検出精度が向上

## 注意事項

- 映像は再エンコードしない（-vcodec copy）ので高速
- 音声のみ再エンコード（AAC 192kbps）
- 強度を上げすぎると音声が不自然になる
- 元のファイルは上書きされない

## 出力ファイル

デフォルト: `public/main-video-denoised.mp4`

ジェットカットの入力として使用される。
