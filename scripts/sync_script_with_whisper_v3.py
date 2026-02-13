#!/usr/bin/env python3
"""
台本テキストにWhisperのタイムスタンプを割り当てる（v3: ワードレベル精密同期）

アプローチ：
1. Whisperのワードを連結してタイムライン作成
2. 台本の各文を順番にワードタイムラインにマッピング
3. 文字数比率でタイミングを補間
"""

import json
import re
from pathlib import Path

# パス設定
BASE_DIR = Path(__file__).parent.parent
WHISPER_PATH = BASE_DIR / "transcripts" / "main-video-cut.json"
SCRIPT_PATH = BASE_DIR / "public" / "script.txt"
OUTPUT_PATH = BASE_DIR / "transcripts" / "main-video-cut.synced.json"
SUBTITLE_TS_PATH = BASE_DIR / "src" / "Subtitles" / "subtitleData.ts"

def load_whisper_words():
    """Whisperの全ワードを時間順に取得"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            words.append({
                'word': w['word'],
                'start': w['start'],
                'end': w['end']
            })

    return words, data.get('duration', 0)

def load_script():
    """台本を読み込み"""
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

def build_word_timeline(words):
    """ワードからタイムラインを構築"""
    timeline = []
    for w in words:
        # 各文字にタイムスタンプを割り当て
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
                'char': char,
                'start': char_start,
                'end': char_end
            })

    return timeline

def distribute_sentences_over_timeline(sentences, timeline, duration):
    """
    台本の文をタイムラインに均等に分配

    Whisperとのマッチングではなく、以下のアプローチ：
    1. タイムラインの総文字数と台本の総文字数を比較
    2. 比率に基づいて各文の開始・終了時刻を決定
    """
    # 台本の総文字数
    total_script_chars = sum(len(s) for s in sentences)

    # タイムラインの総時間
    if timeline:
        total_time = timeline[-1]['end']
    else:
        total_time = duration

    # 各文に時間を割り当て
    time_per_char = total_time / total_script_chars if total_script_chars > 0 else 0

    synced = []
    current_time = 0

    for i, sentence in enumerate(sentences):
        # 文の長さに基づいて表示時間を計算
        char_count = len(sentence)
        sentence_duration = char_count * time_per_char

        # 表示時間を0.5〜2.5秒に制限
        sentence_duration = max(0.5, min(2.5, sentence_duration))

        start_time = current_time
        end_time = start_time + sentence_duration

        # 動画の長さを超えないように
        if end_time > duration:
            end_time = duration

        synced.append({
            'id': i + 1,
            'text': sentence,
            'start': round(start_time, 3),
            'end': round(end_time, 3)
        })

        current_time = end_time

    return synced

def align_with_word_timeline(sentences, timeline, duration):
    """
    台本の文をワードタイムラインに合わせる

    より賢いアプローチ：
    - 台本とWhisperの文字数比率を計算
    - タイムライン上の位置を推定して各文に割り当て
    """
    if not timeline:
        return distribute_sentences_over_timeline(sentences, timeline, duration)

    # タイムラインの総文字数
    timeline_chars = len(timeline)
    # 台本の総文字数
    script_chars = sum(len(s) for s in sentences)

    # 文字の比率
    ratio = timeline_chars / script_chars if script_chars > 0 else 1

    synced = []
    script_char_pos = 0  # 台本内での文字位置

    for i, sentence in enumerate(sentences):
        # タイムライン上での推定位置
        timeline_start_pos = int(script_char_pos * ratio)
        timeline_end_pos = int((script_char_pos + len(sentence)) * ratio)

        # 範囲内に収める
        timeline_start_pos = min(timeline_start_pos, len(timeline) - 1)
        timeline_end_pos = min(timeline_end_pos, len(timeline) - 1)

        # タイムスタンプを取得
        start_time = timeline[timeline_start_pos]['start']
        end_time = timeline[timeline_end_pos]['end']

        # 表示時間を制限
        if end_time - start_time > 2.5:
            end_time = start_time + 2.5
        if end_time - start_time < 0.3:
            end_time = start_time + 0.5

        # 前の字幕と重複しないように
        if synced and start_time < synced[-1]['end']:
            start_time = synced[-1]['end']
            if end_time <= start_time:
                end_time = start_time + 0.5

        synced.append({
            'id': i + 1,
            'text': sentence,
            'start': round(start_time, 3),
            'end': round(end_time, 3)
        })

        script_char_pos += len(sentence)

    # 隙間を埋める処理
    synced = fill_gaps(synced, duration)

    return synced

def fill_gaps(synced, duration):
    """字幕間の隙間を埋める"""
    if not synced:
        return synced

    # 隙間を検出して埋める
    for i in range(len(synced) - 1):
        current_end = synced[i]['end']
        next_start = synced[i + 1]['start']
        gap = next_start - current_end

        if gap > 0.1:  # 0.1秒以上の隙間がある場合
            current_duration = current_end - synced[i]['start']
            max_extend = max(0, 2.5 - current_duration)  # 2.5秒まで延長可能な量

            # 現在の字幕を延長（2.5秒を超えないように）
            extend_amount = min(gap, max_extend)
            synced[i]['end'] = round(current_end + extend_amount, 3)

            # 残りの隙間は次の字幕の開始を早める
            remaining_gap = next_start - synced[i]['end']
            if remaining_gap > 0:
                next_duration = synced[i + 1]['end'] - synced[i + 1]['start']
                # 次の字幕が0.3秒以上の表示時間を維持できるなら開始を早める
                max_early = next_duration - 0.3
                early_amount = min(remaining_gap, max_early)
                if early_amount > 0:
                    synced[i + 1]['start'] = round(synced[i + 1]['start'] - early_amount, 3)

    # 最後の字幕が動画終了まで続くように（2.5秒制限を守る）
    if synced[-1]['end'] < duration - 0.5:
        last_duration = synced[-1]['end'] - synced[-1]['start']
        max_extend = max(0, 2.5 - last_duration)
        synced[-1]['end'] = round(min(synced[-1]['end'] + max_extend, duration), 3)

    return synced

def generate_subtitle_ts(synced_sentences, output_path):
    """subtitleData.tsを生成"""
    FPS = 30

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
    print("Whisperデータを読み込み中...")
    words, duration = load_whisper_words()
    print(f"  ワード数: {len(words)}")
    print(f"  動画長さ: {duration:.1f}秒")

    print("台本を読み込み中...")
    sentences = load_script()
    print(f"  文数: {len(sentences)}")
    print(f"  総文字数: {sum(len(s) for s in sentences)}")

    print("タイムラインを構築中...")
    timeline = build_word_timeline(words)
    print(f"  タイムライン文字数: {len(timeline)}")

    print("同期処理中...")
    synced = align_with_word_timeline(sentences, timeline, duration)

    # 結果を保存
    result = {
        'language': 'japanese',
        'duration': duration,
        'sentence_count': len(synced),
        'sentences': synced
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n結果:")
    print(f"  総文数: {len(synced)}")
    print(f"  カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")

    # 品質チェック
    gaps = []
    long_displays = []
    for i, s in enumerate(synced):
        display_time = s['end'] - s['start']
        if display_time > 2.5:
            long_displays.append((i+1, display_time, s['text'][:20]))
        if i > 0:
            gap = s['start'] - synced[i-1]['end']
            if gap > 0.5:
                gaps.append((i+1, gap))

    print(f"\n品質チェック:")
    print(f"  2.5秒以上の表示: {len(long_displays)}件")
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

if __name__ == '__main__':
    main()
