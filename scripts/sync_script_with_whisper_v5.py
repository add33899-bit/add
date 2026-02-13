#!/usr/bin/env python3
"""
台本テキストにWhisperのタイムスタンプを割り当てる（v5: 順次マッチング方式）

アプローチ：
1. Whisperワードを順番に処理（位置を進めながら）
2. 台本の各文字/単語をWhisperワードと順次照合
3. マッチした位置でタイムスタンプを取得
4. マッチしない部分は前後から補間

【重要】一度マッチしたWhisper位置より前には戻らない
→ 同じ単語が複数回出現しても正しくマッチ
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
MIN_DISPLAY_TIME = 0.4  # 最小表示時間
MAX_DISPLAY_TIME = 2.5  # 最大表示時間


def load_whisper_words():
    """Whisperの全ワードを時間順に取得"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            word_text = w['word'].strip()
            if word_text:  # 空でないワードのみ
                words.append({
                    'word': word_text,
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


def normalize_for_matching(text):
    """マッチング用にテキストを正規化"""
    # 句読点・記号を除去
    text = re.sub(r'[、。！？!?「」『』（）\s・…]', '', text)
    # 全角数字→半角
    text = text.translate(str.maketrans('０１２３４５６７８９', '0123456789'))
    return text


def build_whisper_sequence(words):
    """Whisperワードから文字シーケンスを構築"""
    sequence = []  # [(char, start_time, end_time, word_index), ...]

    for word_idx, w in enumerate(words):
        word_text = w['word']
        word_start = w['start']
        word_end = w['end']

        if len(word_text) == 0:
            continue

        time_per_char = (word_end - word_start) / len(word_text)

        for i, char in enumerate(word_text):
            char_start = word_start + time_per_char * i
            char_end = word_start + time_per_char * (i + 1)
            sequence.append({
                'char': char,
                'start': char_start,
                'end': char_end,
                'word_idx': word_idx
            })

    return sequence


def sequential_match(script_sentences, whisper_sequence, duration):
    """
    台本とWhisperシーケンスを順次マッチング

    【核心アルゴリズム】
    - 台本を1文字ずつ処理
    - Whisperシーケンスも順番に進める（戻らない）
    - マッチしたらタイムスタンプを記録
    - マッチしなかったら次のWhisper文字へ進む
    """
    # 台本を連結してマッチング用テキストを作成
    script_text = "".join(script_sentences)
    script_normalized = normalize_for_matching(script_text)

    # Whisperシーケンスのテキストも正規化
    whisper_text = "".join([s['char'] for s in whisper_sequence])
    whisper_normalized = normalize_for_matching(whisper_text)

    print(f"\n  台本文字数: {len(script_text)} (正規化後: {len(script_normalized)})")
    print(f"  Whisper文字数: {len(whisper_text)} (正規化後: {len(whisper_normalized)})")

    # 正規化文字から元の位置へのマッピング
    script_norm_to_orig = []
    for i, char in enumerate(script_text):
        norm_char = normalize_for_matching(char)
        if norm_char:
            script_norm_to_orig.append(i)

    whisper_norm_to_orig = []
    for i, char in enumerate(whisper_text):
        norm_char = normalize_for_matching(char)
        if norm_char:
            whisper_norm_to_orig.append(i)

    # 順次マッチング（正規化テキスト同士）
    matches = []  # [(script_orig_pos, whisper_orig_pos, timestamp), ...]

    whisper_pos = 0
    match_count = 0

    for script_norm_pos, script_char in enumerate(script_normalized):
        # Whisperシーケンス内でこの文字を探す
        # 現在位置から前方のみ検索（最大100文字先まで）
        search_limit = min(whisper_pos + 100, len(whisper_normalized))

        found = False
        for w_pos in range(whisper_pos, search_limit):
            if whisper_normalized[w_pos] == script_char:
                # マッチ！
                script_orig_pos = script_norm_to_orig[script_norm_pos]
                whisper_orig_pos = whisper_norm_to_orig[w_pos]

                if whisper_orig_pos < len(whisper_sequence):
                    timestamp = whisper_sequence[whisper_orig_pos]['start']
                    matches.append({
                        'script_pos': script_orig_pos,
                        'whisper_pos': whisper_orig_pos,
                        'timestamp': timestamp
                    })
                    match_count += 1

                whisper_pos = w_pos + 1  # 次の検索開始位置を更新
                found = True
                break

        if not found:
            # マッチしなかった場合、whisper_posを少し進める
            whisper_pos = min(whisper_pos + 1, len(whisper_normalized) - 1)

    print(f"  マッチした文字: {match_count}/{len(script_normalized)} ({100*match_count/len(script_normalized):.1f}%)")

    return matches, script_text


def assign_timestamps_to_sentences(sentences, matches, script_text, duration):
    """
    マッチ結果から各文にタイムスタンプを割り当て
    """
    synced = []

    # 各文の開始位置を計算
    sentence_positions = []
    pos = 0
    for s in sentences:
        sentence_positions.append({'start': pos, 'end': pos + len(s)})
        pos += len(s)

    # マッチをソート
    matches = sorted(matches, key=lambda x: x['script_pos'])

    # 各文に対してタイムスタンプを割り当て
    for i, sentence in enumerate(sentences):
        sent_start = sentence_positions[i]['start']
        sent_end = sentence_positions[i]['end']

        # この文の範囲内にあるマッチを探す
        start_matches = [m for m in matches if sent_start <= m['script_pos'] < sent_end]

        if start_matches:
            # マッチがある場合、最初と最後のマッチからタイムスタンプを取得
            start_time = start_matches[0]['timestamp']
            end_time = start_matches[-1]['timestamp'] + 0.1  # 少し余裕を持たせる
        else:
            # マッチがない場合、前後のマッチから補間
            prev_matches = [m for m in matches if m['script_pos'] < sent_start]
            next_matches = [m for m in matches if m['script_pos'] >= sent_end]

            if prev_matches and next_matches:
                # 前後から補間
                prev_match = prev_matches[-1]
                next_match = next_matches[0]

                total_chars = next_match['script_pos'] - prev_match['script_pos']
                time_span = next_match['timestamp'] - prev_match['timestamp']

                if total_chars > 0:
                    start_offset = sent_start - prev_match['script_pos']
                    end_offset = sent_end - prev_match['script_pos']

                    start_time = prev_match['timestamp'] + (start_offset / total_chars) * time_span
                    end_time = prev_match['timestamp'] + (end_offset / total_chars) * time_span
                else:
                    start_time = prev_match['timestamp']
                    end_time = next_match['timestamp']
            elif prev_matches:
                # 前のマッチのみ
                start_time = prev_matches[-1]['timestamp']
                end_time = start_time + len(sentence) * 0.1
            elif next_matches:
                # 後のマッチのみ
                end_time = next_matches[0]['timestamp']
                start_time = max(0, end_time - len(sentence) * 0.1)
            else:
                # マッチがない（異常ケース）
                ratio = sent_start / len(script_text) if len(script_text) > 0 else 0
                start_time = ratio * duration
                end_time = start_time + 1.0

        # 表示時間の制限
        display_time = end_time - start_time
        if display_time < MIN_DISPLAY_TIME:
            end_time = start_time + MIN_DISPLAY_TIME
        elif display_time > MAX_DISPLAY_TIME:
            end_time = start_time + MAX_DISPLAY_TIME

        # 動画の長さを超えないように
        if end_time > duration:
            end_time = duration
        if start_time >= duration:
            start_time = duration - MIN_DISPLAY_TIME
            end_time = duration

        # 前の字幕との連続性
        if synced:
            prev_end = synced[-1]['end']
            if start_time < prev_end:
                start_time = prev_end
            elif start_time > prev_end + 0.02:
                # 隙間を埋める（前の字幕を延長）
                synced[-1]['end'] = round(min(start_time, synced[-1]['start'] + MAX_DISPLAY_TIME), 3)

            if end_time <= start_time:
                end_time = start_time + MIN_DISPLAY_TIME

        synced.append({
            'id': i + 1,
            'text': sentence,
            'start': round(start_time, 3),
            'end': round(end_time, 3)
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
    print("台本同期 v5: 順次マッチング方式")
    print("=" * 60)

    print("\nWhisperデータを読み込み中...")
    words, duration = load_whisper_words()
    print(f"  ワード数: {len(words)}")
    print(f"  動画長さ: {duration:.1f}秒")

    print("\n台本を読み込み中...")
    sentences = load_script()
    print(f"  文数: {len(sentences)}")
    print(f"  総文字数: {sum(len(s) for s in sentences)}")

    print("\nWhisperシーケンスを構築中...")
    whisper_sequence = build_whisper_sequence(words)
    print(f"  シーケンス長: {len(whisper_sequence)}文字")

    print("\n順次マッチング中...")
    matches, script_text = sequential_match(sentences, whisper_sequence, duration)

    print("\nタイムスタンプを割り当て中...")
    synced = assign_timestamps_to_sentences(sentences, matches, script_text, duration)

    # 結果を保存
    result = {
        'language': 'japanese',
        'duration': duration,
        'sentence_count': len(synced),
        'match_count': len(matches),
        'sentences': synced
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n結果:")
    print(f"  総文数: {len(synced)}")
    print(f"  マッチ数: {len(matches)}")
    print(f"  カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")

    # 品質チェック
    gaps = []
    long_displays = []
    short_displays = []
    for i, s in enumerate(synced):
        display_time = s['end'] - s['start']
        if display_time > MAX_DISPLAY_TIME:
            long_displays.append((i+1, display_time, s['text'][:20]))
        if display_time < MIN_DISPLAY_TIME:
            short_displays.append((i+1, display_time, s['text'][:20]))
        if i > 0:
            gap = s['start'] - synced[i-1]['end']
            if gap > 0.1:
                gaps.append((i+1, gap))

    print(f"\n品質チェック:")
    print(f"  {MAX_DISPLAY_TIME}秒以上の表示: {len(long_displays)}件")
    print(f"  {MIN_DISPLAY_TIME}秒未満の表示: {len(short_displays)}件")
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
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:30]}")

    print("\n【中間地点】")
    mid = len(synced) // 2
    for s in synced[mid-2:mid+3]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:30]}")

    print("\n【最後の5文】")
    for s in synced[-5:]:
        dur = s['end'] - s['start']
        print(f"  [{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:30]}")


if __name__ == '__main__':
    main()
