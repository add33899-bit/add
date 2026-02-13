#!/usr/bin/env python3
"""
台本テキストにWhisperのタイムスタンプを割り当てる（v4: アンカーワード同期）

アプローチ：
1. 台本とWhisperワードから共通キーワードを抽出（アンカー）
2. アンカーポイントで正確なタイムスタンプを取得
3. アンカー間は文字数比例で補間
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher

# パス設定
BASE_DIR = Path(__file__).parent.parent
WHISPER_PATH = BASE_DIR / "transcripts" / "main-video-cut.json"
SCRIPT_PATH = BASE_DIR / "public" / "script.txt"
OUTPUT_PATH = BASE_DIR / "transcripts" / "main-video-cut.synced.json"
SUBTITLE_TS_PATH = BASE_DIR / "src" / "Subtitles" / "subtitleData.ts"

# 設定
FPS = 30
MIN_DISPLAY_TIME = 0.4  # 最小表示時間
MAX_DISPLAY_TIME = 2.5  # 最大表示時間


def load_whisper_words():
    """Whisperの全ワードを時間順に取得"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            words.append({
                'word': w['word'].strip(),
                'start': w['start'],
                'end': w['end']
            })

    return words, data.get('duration', 0)


def load_script():
    """台本を読み込み、文のリストを返す"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        lines = f.readlines()

    sentences = []
    for line in lines:
        line = line.strip()
        if not line:
            continue

        # 見出し行のスキップ判定
        if line.startswith("【") and line.endswith("】"):
            inner = line[1:-1]
            if re.match(r'^[0-9０-９①-⑩]+$', inner):
                continue
            if "｜" in inner or "|" in inner:
                continue
            sentences.append(inner)
            continue

        sentences.append(line)

    return sentences


def normalize_text(text):
    """テキストを正規化（比較用）"""
    # 全角→半角、ひらがな→カタカナなどの正規化
    text = text.lower()
    # 記号を除去
    text = re.sub(r'[、。！？「」『』（）\s]', '', text)
    return text


def build_whisper_text_timeline(words):
    """Whisperワードから連続テキストとタイムラインを構築"""
    text = ""
    timeline = []  # [(char_index, start_time, end_time), ...]

    for w in words:
        word_text = w['word']
        word_start = w['start']
        word_end = w['end']

        if len(word_text) == 0:
            continue

        time_per_char = (word_end - word_start) / len(word_text)

        for i, char in enumerate(word_text):
            char_start = word_start + time_per_char * i
            char_end = word_start + time_per_char * (i + 1)
            timeline.append({
                'index': len(text),
                'char': char,
                'start': char_start,
                'end': char_end
            })
            text += char

    return text, timeline


def find_anchor_points(script_sentences, whisper_text, timeline):
    """
    台本とWhisperテキスト間のアンカーポイントを見つける

    アンカー条件:
    - 3文字以上の一致するフレーズ
    - 数字、固有名詞、特徴的な単語を優先
    - 【重要】台本位置とタイムスタンプが両方とも単調増加すること
    """
    anchors = []  # [(script_char_pos, whisper_char_pos, timestamp), ...]

    # 台本を連結
    script_text = "".join(script_sentences)
    script_positions = []  # 各文の開始位置
    pos = 0
    for s in script_sentences:
        script_positions.append(pos)
        pos += len(s)

    # 台本とWhisperの文字数比率
    total_script_len = len(script_text)
    total_whisper_len = len(whisper_text)
    ratio = total_whisper_len / total_script_len if total_script_len > 0 else 1

    # 強力なアンカーパターン（数字、固有名詞など）
    anchor_patterns = [
        # 数字を含むフレーズ（より具体的なパターン）
        r'\d+万円', r'\d+,\d+円', r'\d+円', r'\d+ドル', r'\d+%',
        r'\d+人', r'\d+件', r'\d+日', r'\d+週間', r'\d+ヶ月',
        r'\d+分', r'\d+秒', r'\d+時間', r'\d+つ目', r'\d+個',
        r'\d+回', r'\d+年',
        # 特徴的な単語（ユニークなもの優先）
        r'馬井', r'ウマい副業', r'チャンネル登録',
        r'ChatGPT', r'Gemini', r'ココナラ', r'クラウドワークス',
        r'代行型', r'文章型', r'画像型', r'ショート動画型', r'メディア運営型',
        r'公式LINE', r'概要欄',
    ]

    # パターンマッチングでアンカーを探す
    for pattern in anchor_patterns:
        for match in re.finditer(pattern, script_text):
            search_text = match.group()
            script_pos = match.start()

            # Whisperテキスト内で同じテキストを探す
            # 期待される位置を計算（比率ベース）
            expected_whisper_pos = int(script_pos * ratio)

            # 検索範囲を期待位置の前後に限定（より狭く）
            search_margin = 200  # 前後200文字
            search_start = max(0, expected_whisper_pos - search_margin)
            search_end = min(len(whisper_text), expected_whisper_pos + search_margin)

            search_area = whisper_text[search_start:search_end]
            idx = search_area.find(search_text)

            if idx >= 0:
                whisper_pos = search_start + idx
                # タイムラインから時刻を取得
                if whisper_pos < len(timeline):
                    timestamp = timeline[whisper_pos]['start']
                    anchors.append({
                        'script_pos': script_pos,
                        'whisper_pos': whisper_pos,
                        'timestamp': timestamp,
                        'text': search_text
                    })

    # script_posでソート
    anchors = sorted(anchors, key=lambda x: x['script_pos'])

    # 【重要】単調増加制約を適用
    # 台本位置が増加するとき、タイムスタンプも増加しなければならない
    monotonic_anchors = []
    last_timestamp = 0
    last_script_pos = 0

    for a in anchors:
        # タイムスタンプが前のアンカーより大きい場合のみ採用
        if a['timestamp'] > last_timestamp and a['script_pos'] > last_script_pos:
            monotonic_anchors.append(a)
            last_timestamp = a['timestamp']
            last_script_pos = a['script_pos']

    # 近すぎるアンカーを間引く（最低100文字間隔）
    MIN_ANCHOR_DISTANCE = 100
    filtered_anchors = []
    last_pos = -MIN_ANCHOR_DISTANCE

    for a in monotonic_anchors:
        if a['script_pos'] - last_pos >= MIN_ANCHOR_DISTANCE:
            filtered_anchors.append(a)
            last_pos = a['script_pos']

    unique_anchors = filtered_anchors

    # 開始と終了のアンカーを追加
    start_anchor = {
        'script_pos': 0,
        'whisper_pos': 0,
        'timestamp': timeline[0]['start'] if timeline else 0,
        'text': '[START]'
    }

    end_anchor = {
        'script_pos': len(script_text),
        'whisper_pos': len(whisper_text),
        'timestamp': timeline[-1]['end'] if timeline else 0,
        'text': '[END]'
    }

    # 開始アンカーを先頭に
    if not unique_anchors or unique_anchors[0]['script_pos'] > 10:
        unique_anchors.insert(0, start_anchor)

    # 終了アンカーを末尾に
    if not unique_anchors or unique_anchors[-1]['script_pos'] < len(script_text) - 10:
        unique_anchors.append(end_anchor)

    return unique_anchors, script_positions


def interpolate_timestamps(sentences, anchors, script_positions, duration):
    """
    アンカーポイント間を補間して各文のタイムスタンプを計算
    """
    synced = []
    script_text_len = sum(len(s) for s in sentences)

    for i, sentence in enumerate(sentences):
        sentence_start_pos = script_positions[i]
        sentence_end_pos = sentence_start_pos + len(sentence)

        # この文を囲むアンカーを見つける
        prev_anchor = anchors[0]
        next_anchor = anchors[-1]

        for j, anchor in enumerate(anchors):
            if anchor['script_pos'] <= sentence_start_pos:
                prev_anchor = anchor
            if anchor['script_pos'] >= sentence_end_pos:
                next_anchor = anchor
                break

        # アンカー間で線形補間
        anchor_span = next_anchor['script_pos'] - prev_anchor['script_pos']
        time_span = next_anchor['timestamp'] - prev_anchor['timestamp']

        if anchor_span > 0 and time_span > 0:
            # 開始位置の補間
            start_offset = sentence_start_pos - prev_anchor['script_pos']
            start_time = prev_anchor['timestamp'] + (start_offset / anchor_span) * time_span

            # 終了位置の補間
            end_offset = sentence_end_pos - prev_anchor['script_pos']
            end_time = prev_anchor['timestamp'] + (end_offset / anchor_span) * time_span
        else:
            start_time = prev_anchor['timestamp']
            end_time = prev_anchor['timestamp'] + 1.0

        # 表示時間の制限
        display_time = end_time - start_time
        if display_time < MIN_DISPLAY_TIME:
            end_time = start_time + MIN_DISPLAY_TIME
        elif display_time > MAX_DISPLAY_TIME:
            end_time = start_time + MAX_DISPLAY_TIME

        # 動画の長さを超えないように
        if end_time > duration:
            end_time = duration
        if start_time > duration - 0.1:
            start_time = duration - 0.5
            end_time = duration

        # 前の字幕との連続性を確保（隙間を作らない）
        if synced:
            prev_end = synced[-1]['end']
            # 隙間がある場合は前の字幕を延長するか、現在の字幕を早める
            if start_time > prev_end + 0.05:  # 0.05秒以上の隙間
                # 前の字幕を延長（最大2.5秒まで）
                prev_start = synced[-1]['start']
                if prev_end - prev_start < MAX_DISPLAY_TIME:
                    extend_to = min(start_time, prev_start + MAX_DISPLAY_TIME)
                    synced[-1]['end'] = round(extend_to, 3)

            # 重複している場合は現在の字幕を後ろにずらす
            if start_time < synced[-1]['end']:
                start_time = synced[-1]['end']
                if end_time <= start_time:
                    end_time = start_time + MIN_DISPLAY_TIME

        synced.append({
            'id': i + 1,
            'text': sentence,
            'start': round(start_time, 3),
            'end': round(end_time, 3)
        })

    # 最後に隙間を埋める処理
    synced = fill_remaining_gaps(synced, duration)

    return synced


def fill_remaining_gaps(synced, duration):
    """残りの隙間を埋める"""
    for i in range(len(synced) - 1):
        current_end = synced[i]['end']
        next_start = synced[i + 1]['start']
        gap = next_start - current_end

        if gap > 0.02:  # 0.02秒以上の隙間
            # 次の字幕の開始を早める
            synced[i + 1]['start'] = current_end

    return synced


def generate_subtitle_ts(synced_sentences, output_path):
    """subtitleData.tsを生成"""
    lines = ['export const subtitleData = [']
    for s in synced_sentences:
        start_frame = int(s['start'] * FPS)
        end_frame = int(s['end'] * FPS)
        text = s['text'].replace('`', '\\`').replace('$', '\\$')
        lines.append(f'  {{ id: {s["id"]}, startFrame: {start_frame}, endFrame: {end_frame}, text: `{text}`, style: "normal" }},')
    lines.append('];')

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))


def main():
    print("=" * 60)
    print("台本同期 v4: アンカーワード方式")
    print("=" * 60)

    print("\nWhisperデータを読み込み中...")
    words, duration = load_whisper_words()
    print(f"  ワード数: {len(words)}")
    print(f"  動画長さ: {duration:.1f}秒")

    print("\n台本を読み込み中...")
    sentences = load_script()
    print(f"  文数: {len(sentences)}")
    print(f"  総文字数: {sum(len(s) for s in sentences)}")

    print("\nWhisperテキストタイムラインを構築中...")
    whisper_text, timeline = build_whisper_text_timeline(words)
    print(f"  Whisperテキスト長: {len(whisper_text)}文字")

    print("\nアンカーポイントを検出中...")
    anchors, script_positions = find_anchor_points(sentences, whisper_text, timeline)
    print(f"  検出されたアンカー: {len(anchors)}個")

    # アンカーのサンプル表示
    print("\n  アンカーサンプル（最初の10個）:")
    for a in anchors[:10]:
        print(f"    [{a['timestamp']:6.2f}s] pos={a['script_pos']:4d} '{a['text'][:15]}'")

    print("\n補間処理中...")
    synced = interpolate_timestamps(sentences, anchors, script_positions, duration)

    # 結果を保存
    result = {
        'language': 'japanese',
        'duration': duration,
        'sentence_count': len(synced),
        'anchor_count': len(anchors),
        'sentences': synced
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n結果:")
    print(f"  総文数: {len(synced)}")
    print(f"  アンカー数: {len(anchors)}")
    print(f"  カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")

    # 品質チェック
    gaps = []
    long_displays = []
    for i, s in enumerate(synced):
        display_time = s['end'] - s['start']
        if display_time > MAX_DISPLAY_TIME:
            long_displays.append((i+1, display_time, s['text'][:20]))
        if i > 0:
            gap = s['start'] - synced[i-1]['end']
            if gap > 0.5:
                gaps.append((i+1, gap))

    print(f"\n品質チェック:")
    print(f"  {MAX_DISPLAY_TIME}秒以上の表示: {len(long_displays)}件")
    print(f"  0.5秒以上の隙間: {len(gaps)}箇所")

    # subtitleData.tsを生成
    print(f"\nsubtitleData.tsを生成中...")
    generate_subtitle_ts(synced, SUBTITLE_TS_PATH)
    print(f"  出力: {SUBTITLE_TS_PATH}")

    # サンプル出力
    print("\n最初の15文:")
    for s in synced[:15]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:30]}...")

    print("\n最後の5文:")
    for s in synced[-5:]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:30]}...")

    # 中間地点のサンプル（ドリフト確認用）
    mid = len(synced) // 2
    print(f"\n中間地点（{mid}番目付近）:")
    for s in synced[mid-2:mid+3]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:30]}...")


if __name__ == '__main__':
    main()
