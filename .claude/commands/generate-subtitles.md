---
description: 台本+Whisperから字幕を生成（推奨）
---

# 字幕生成（台本ベース）

**台本を正として**、Whisperのタイミング情報で時間を決定します。

## 重要: タイムライン構造の理解

このプロジェクトは3つのタイムラインが存在します:

| タイムライン | ソース | 時間 |
|---|---|---|
| ソース | `main-video.mp4` | ~2672s |
| 中間カット | `main-video-cut.mp4` | ~1338s |
| **出力（最終）** | Remotion composition | **~988s** |

**字幕のstartFrame/endFrameは出力タイムライン**のフレーム数です。`useCurrentFrame()`が返すのは出力フレームです。

## 推奨方式: 出力ワードストリーム + SequenceMatcher

### なぜこの方式か

| 方式 | 問題点 |
|---|---|
| 単純文字比率 | 話速の変動に追従できずドリフトする |
| anchor_alignment.py | テキストマッチ依存でWhisper誤認識時にずれる |
| main-video-cut.mp4ベース | 出力タイムラインと異なる（988s≠1338s） |
| **出力ワードストリーム+SM** | **✓ 正確** |

### 成功の3条件

1. **出力ワードストリーム**: Whisperワードを`cut_segments.json`経由で出力時間にマッピング
2. **SequenceMatcherで密なアンカー**: 台本と出力Whisperテキストを直接マッチ（619+アンカー）
3. **カットコンテンツ除去**: 台本にはあるがジェットカットで削除された行を検出・除去

### 失敗パターン（必ず回避すること）

- **カットコンテンツの圧縮**: 台本にあるがカットされた内容がアンカー間に存在すると、補間で0.1秒に圧縮される
  - 検出: `raw_duration / 文字数 < 0.04秒/文字` かつ `raw_duration < 0.5秒`
  - 対処: その字幕を除去する
- **ソースタイムライン混同**: `main-video.json`の時間をそのまま字幕に使うと988s出力に対してずれる
- **main-video-cut.mp4使用**: 中間カットのタイムライン（1338s）は出力（988s）と異なる

## 字幕生成手順

### 前提ファイル

- `temp_whisper/main-video.json` - Whisper（元動画2672s全体のワードタイムスタンプ）
- `src/cuts/cut_segments.json` - ジェットカット定義
- `public/script.txt` - 台本

### 1. 生成スクリプト実行

```bash
python3 scripts/generate_subtitles_output_aligned.py
```

このスクリプトが行うこと:
1. `main-video.json`のWhisperワード（5186語）を読み込み
2. `cut_segments.json`で各ワードのソース時間→出力時間変換
3. 出力ワードストリーム構築（4629語）
4. 文字ごとの時間マップ構築
5. SequenceMatcherで台本↔出力Whisperテキストのアンカー生成（619個）
6. アンカー間線形補間で全台本行に時間割当
7. カットコンテンツ検出・除去（raw_duration基準）
8. 重複・ギャップ修正

### 2. 長い字幕の分割

```bash
python3 scripts/split_long_subtitles.py
```

### 3. 検証

プレビューで確認:
```bash
npx remotion studio
```
- `JetCutLightPreview`で字幕+動画確認（軽量）
- `SubtitleOnlyPreview`で字幕のみ確認（最速）

## Whisperが存在しない場合

元動画からWhisperを実行:

```bash
# 音声抽出
ffmpeg -i public/main-video.mp4 -vn -acodec pcm_s16le -ar 16000 -ac 1 temp_whisper/main-video.wav -y

# Whisper実行（ワードタイムスタンプ付き）
whisper temp_whisper/main-video.wav --model base --language ja --word_timestamps True --output_format json --output_dir temp_whisper/
```

**注意**: 必ず`main-video.mp4`（フルソース動画）に対して実行すること。`main-video-cut.mp4`ではない。

## 出力

- `src/Subtitles/subtitles_shifted.json`

## 品質基準

| 項目 | 基準 |
|---|---|
| カバレッジ | 出力全体（0s〜988s）をカバー |
| ギャップ | 2秒超のギャップ = 0 |
| 重複 | 0 |
| 最短字幕 | 0.3秒以上 |
| 同期精度 | Whisperテキストと±1秒以内 |
| 16文字超 | 【】見出し以外は分割済み |

## 分割スクリプトの設定

`scripts/split_long_subtitles.py`:
- MAX_CHARS: 16文字（これを超えると分割）
- 【】見出しは25文字まで保持
- 「」内は分割しない
- 句読点（。、）で分割

## 使用禁止スクリプト

以下は問題があるため**使用禁止**:

- `anchor_alignment.py` - テキストマッチ依存でタイミングずれ
- `generate_subtitles_from_words.py` - ワードレベル分割で途中切れ
- `generate_subtitles_wordlevel.py`
- `generate_subtitles_v2.py`
- `generate_subtitles_v3.py`

## トラブルシューティング

### 字幕が発話とずれている

1. `temp_whisper/main-video.json`が存在するか確認
2. `python3 scripts/generate_subtitles_output_aligned.py`を再実行
3. チェックポイント表示で同期を確認

### 字幕が詰まって表示される（極端に短い字幕が連続）

**原因**: 台本にあるがジェットカットで削除された内容が、アンカー間補間で圧縮されている

**対処**: `generate_subtitles_output_aligned.py`の`remove_cut_content()`が正しく動作しているか確認。閾値調整が必要な場合は`MIN_SEC_PER_CHAR`を上げる（デフォルト: 0.04）

### 字幕が表示されない区間がある

出力ワードストリームにギャップがある可能性。`cut_segments.json`のセグメント間に大きなジャンプがないか確認。

### 字幕が長すぎる（2行になる）

```bash
python3 scripts/split_long_subtitles.py
```
