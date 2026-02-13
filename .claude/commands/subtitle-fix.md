# 台本強制適用・字幕JSON生成

台本テキストを正として、出力タイムラインに同期した字幕データを生成します。

## タイムライン構造

| タイムライン | ソース | 時間 |
|---|---|---|
| ソース | `main-video.mp4` | ~2672s |
| **出力（最終）** | Remotion composition | **~988s** |

字幕のstartFrame/endFrameは**出力タイムライン**のフレーム数。

## 実行手順

### 1. Whisperでタイムスタンプ抽出（未実行の場合）

`main-video.mp4`（フルソース動画）に対してWhisperを実行。

```bash
ffmpeg -i public/main-video.mp4 -vn -acodec pcm_s16le -ar 16000 -ac 1 temp_whisper/main-video.wav -y
whisper temp_whisper/main-video.wav --model base --language ja --word_timestamps True --output_format json --output_dir temp_whisper/
```

**重要**: 必ず`main-video.mp4`に対して実行。`main-video-cut.mp4`ではない。

### 2. 字幕生成

```bash
python3 scripts/generate_subtitles_output_aligned.py
```

このスクリプトが行うこと:
1. `temp_whisper/main-video.json` のWhisperワードを読み込み
2. `src/cuts/cut_segments.json` で出力ワードストリーム構築
3. SequenceMatcherで台本↔Whisperのアンカー生成
4. カットコンテンツ自動除去（ジェットカットで削除された台本行）
5. アンカー間補間で時間割当
6. 出力: `src/Subtitles/subtitles_shifted.json`

### 3. 長い字幕の分割

```bash
python3 scripts/split_long_subtitles.py
```

### 4. プレビュー確認

```bash
npx remotion studio
```

## 入力ファイル

- 動画: `public/main-video.mp4`
- 台本: `public/script.txt`
- カット定義: `src/cuts/cut_segments.json`

## 出力ファイル

- `src/Subtitles/subtitles_shifted.json`

## 品質基準

| 項目 | 基準 |
|---|---|
| カバレッジ | 出力全体（0s〜988s） |
| ギャップ | 2秒超 = 0 |
| 重複 | 0 |
| 最短字幕 | 0.3秒以上 |
| 同期精度 | ±1秒以内 |
| 16文字超 | 分割済み（【】見出し25文字まで許容） |

## 完了報告

処理完了時に以下を報告:
- 生成セグメント数
- カット除去数
- 最終フレーム範囲
- プレビューURL（http://localhost:3000）
