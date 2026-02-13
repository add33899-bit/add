#!/usr/bin/env python3
"""
台本テキストにWhisperのタイムスタンプを割り当てる（v7: 期待位置ベース + ワード補正）

アプローチ：
1. 台本の文字数比率から期待タイムスタンプを計算
2. 期待位置の近くにあるWhisperワードを探す
3. Whisperワードのタイムスタンプで補正
4. 補正がなくても比率ベースで合理的なタイミングを保証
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

# 設定
FPS = 30
MIN_DISPLAY_TIME = 0.4
MAX_DISPLAY_TIME = 2.5


def load_whisper_words():
    """Whisperの全ワードを時間順に取得"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            word_text = w['word'].strip()
            if word_text:
                words.append({
                    'word': word_text,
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


def build_time_index(words):
    """Whisperワードから時刻インデックスを構築"""
    # 時刻 -> ワードインデックス のマッピング
    time_to_word = []
    for i, w in enumerate(words):
        time_to_word.append({
            'start': w['start'],
            'end': w['end'],
            'word_idx': i,
            'word': w['word']
        })
    return time_to_word


def find_nearest_word_time(expected_time, time_index, search_range=2.0):
    """
    期待時刻に最も近いWhisperワードのタイムスタンプを見つける

    expected_time: 期待される時刻（秒）
    search_range: 検索範囲（前後何秒まで探すか）
    """
    best_word = None
    best_diff = float('inf')

    for tw in time_index:
        diff = abs(tw['start'] - expected_time)
        if diff < best_diff and diff <= search_range:
            best_diff = diff
            best_word = tw

    return best_word


def sync_by_proportion_with_word_correction(sentences, words, duration):
    """
    文字数比率ベースの同期 + Whisperワードによる補正
    """
    synced = []
    time_index = build_time_index(words)

    # 台本の総文字数
    total_chars = sum(len(s) for s in sentences)

    # 各文の開始文字位置を計算
    char_positions = []
    pos = 0
    for s in sentences:
        char_positions.append(pos)
        pos += len(s)

    # 話し始めと話し終わりの時刻
    if words:
        speech_start = words[0]['start']
        speech_end = words[-1]['end']
    else:
        speech_start = 0
        speech_end = duration

    speech_duration = speech_end - speech_start

    print(f"  発話範囲: {speech_start:.1f}秒 〜 {speech_end:.1f}秒 ({speech_duration:.1f}秒)")

    for i, sentence in enumerate(sentences):
        # 文字数比率から期待時刻を計算
        start_ratio = char_positions[i] / total_chars if total_chars > 0 else 0
        end_ratio = (char_positions[i] + len(sentence)) / total_chars if total_chars > 0 else 0

        expected_start = speech_start + start_ratio * speech_duration
        expected_end = speech_start + end_ratio * speech_duration

        # 期待時刻の近くにあるWhisperワードで補正
        start_word = find_nearest_word_time(expected_start, time_index, search_range=3.0)
        end_word = find_nearest_word_time(expected_end, time_index, search_range=3.0)

        if start_word:
            # Whisperワードが見つかった場合、そのタイムスタンプを使用
            # ただし、期待時刻から大きくずれていない場合のみ
            if abs(start_word['start'] - expected_start) <= 2.0:
                actual_start = start_word['start']
            else:
                actual_start = expected_start
        else:
            actual_start = expected_start

        if end_word:
            if abs(end_word['end'] - expected_end) <= 2.0:
                actual_end = end_word['end']
            else:
                actual_end = expected_end
        else:
            actual_end = expected_end

        # 表示時間の制限
        display_time = actual_end - actual_start
        if display_time < MIN_DISPLAY_TIME:
            actual_end = actual_start + MIN_DISPLAY_TIME
        elif display_time > MAX_DISPLAY_TIME:
            actual_end = actual_start + MAX_DISPLAY_TIME

        # 動画の長さを超えないように
        if actual_end > duration:
            actual_end = duration
        if actual_start >= duration:
            actual_start = max(0, duration - 1)
            actual_end = duration

        # 前の字幕との連続性
        if synced:
            prev_end = synced[-1]['end']
            if actual_start < prev_end:
                actual_start = prev_end
            elif actual_start > prev_end + 0.02:
                # 隙間を埋める
                synced[-1]['end'] = round(min(actual_start, synced[-1]['start'] + MAX_DISPLAY_TIME), 3)

            if actual_end <= actual_start:
                actual_end = actual_start + MIN_DISPLAY_TIME

        synced.append({
            'id': i + 1,
            'text': sentence,
            'start': round(actual_start, 3),
            'end': round(actual_end, 3),
            'expected_start': round(expected_start, 3)
        })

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
    print("台本同期 v7: 期待位置ベース + ワード補正")
    print("=" * 60)

    print("\nWhisperデータを読み込み中...")
    words, duration = load_whisper_words()
    print(f"  ワード数: {len(words)}")
    print(f"  動画長さ: {duration:.1f}秒")

    print("\n台本を読み込み中...")
    sentences = load_script()
    print(f"  文数: {len(sentences)}")
    print(f"  総文字数: {sum(len(s) for s in sentences)}")

    print("\n同期処理中...")
    synced = sync_by_proportion_with_word_correction(sentences, words, duration)

    # ドリフト分析
    drifts = []
    for s in synced:
        drift = s['start'] - s['expected_start']
        drifts.append(drift)

    avg_drift = sum(drifts) / len(drifts) if drifts else 0
    max_drift = max(abs(d) for d in drifts) if drifts else 0

    print(f"\n結果:")
    print(f"  総文数: {len(synced)}")
    print(f"  カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")
    print(f"  平均ドリフト: {avg_drift:.2f}秒")
    print(f"  最大ドリフト: {max_drift:.2f}秒")

    # 結果を保存
    result = {
        'language': 'japanese',
        'duration': duration,
        'sentence_count': len(synced),
        'sentences': synced
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    # 品質チェック
    gaps = []
    long_displays = []
    for i, s in enumerate(synced):
        display_time = s['end'] - s['start']
        if display_time > MAX_DISPLAY_TIME + 0.1:
            long_displays.append((i+1, display_time))
        if i > 0:
            gap = s['start'] - synced[i-1]['end']
            if gap > 0.1:
                gaps.append((i+1, gap))

    print(f"\n品質チェック:")
    print(f"  {MAX_DISPLAY_TIME}秒以上の表示: {len(long_displays)}件")
    print(f"  0.1秒以上の隙間: {len(gaps)}箇所")

    # subtitleData.tsを生成
    print(f"\nsubtitleData.tsを生成中...")
    generate_subtitle_ts(synced, SUBTITLE_TS_PATH)
    print(f"  出力: {SUBTITLE_TS_PATH}")

    # サンプル出力
    print("\n" + "=" * 60)
    print("サンプル出力")
    print("=" * 60)

    print("\n【最初の15文】")
    for s in synced[:15]:
        dur = s['end'] - s['start']
        drift = s['start'] - s['expected_start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) drift={drift:+.1f}s {s['text'][:22]}")

    print("\n【中間地点】")
    mid = len(synced) // 2
    for s in synced[mid-2:mid+3]:
        dur = s['end'] - s['start']
        drift = s['start'] - s['expected_start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) drift={drift:+.1f}s {s['text'][:22]}")

    print("\n【最後の5文】")
    for s in synced[-5:]:
        dur = s['end'] - s['start']
        drift = s['start'] - s['expected_start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) drift={drift:+.1f}s {s['text'][:22]}")


if __name__ == '__main__':
    main()
