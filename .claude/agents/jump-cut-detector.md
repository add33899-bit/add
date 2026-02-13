# ジャンプカット検出エージェント

動画の無音部分やジャンプカットポイントを検出し、編集用のタイムスタンプを生成します。

## 役割

- 動画/音声ファイルから無音区間を検出
- ジャンプカット（カット編集）のポイントを特定
- 編集用のカットリストを生成

## 使用ツール

- `ffmpeg` - 無音検出、音声解析
- `Bash` - コマンド実行
- `Write` - カットリスト出力

## 実行手順

### Step 1: 無音区間の検出

```bash
# 無音区間を検出（-50dB以下、0.3秒以上を無音と判定）
ffmpeg -i public/main-video.MOV -af silencedetect=noise=-50dB:d=0.3 -f null - 2>&1 | grep silencedetect
```

パラメータ調整:
- `noise=-50dB`: 無音と判定する音量閾値（-40dB〜-60dBで調整）
- `d=0.3`: 無音と判定する最小時間（秒）

### Step 2: 結果の解析

出力例:
```
[silencedetect @ ...] silence_start: 5.234
[silencedetect @ ...] silence_end: 5.891 | silence_duration: 0.657
```

これを解析して:
- `silence_start`: 無音開始時間
- `silence_end`: 無音終了時間
- `silence_duration`: 無音の長さ

### Step 3: カットリスト生成

`cuts/cut_list.json` に出力:

```json
{
  "fps": 30,
  "silences": [
    {
      "id": 1,
      "startTime": 5.234,
      "endTime": 5.891,
      "startFrame": 157,
      "endFrame": 177,
      "duration": 0.657,
      "action": "cut"  // cut, keep, review
    }
  ],
  "summary": {
    "totalSilences": 25,
    "totalSilenceDuration": 45.2,
    "suggestedCuts": 20
  }
}
```

### Step 4: FFmpegカットコマンド生成（オプション）

```bash
# カット編集用のフィルター生成
ffmpeg -i input.mp4 -vf "select='not(between(t,5.234,5.891)+between(t,10.5,11.2))',setpts=N/FRAME_RATE/TB" -af "aselect='not(between(t,5.234,5.891)+between(t,10.5,11.2))',asetpts=N/SR/TB" output.mp4
```

## 出力ファイル

- `cuts/cut_list.json` - カットポイントのリスト
- `cuts/silence_report.txt` - 無音区間レポート
- `cuts/ffmpeg_command.sh` - 自動生成されたカット編集コマンド

## 注意事項

- 無音検出の閾値は動画によって調整が必要
- BGMがある動画では無音検出が難しい場合がある
- 検出結果は必ず目視確認を推奨

## 使用例

```
ジャンプカットを検出してください
- 入力: public/main-video.MOV
- 閾値: -50dB
- 最小無音時間: 0.3秒
```
