#!/usr/bin/env python3
"""
字幕の同期ズレを修正するスクリプト（v4: ワードレベル精密同期）

アプローチ：
1. Whisperのワードタイムスタンプを連結してフルテキストを構築
2. 台本の各文をWhisperテキスト内で検索
3. マッチした位置のワードタイムスタンプを使用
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

def normalize(text):
    """検索用に正規化"""
    text = text.lower()
    # 表記揺れを統一
    text = text.replace('溶ける', '解ける').replace('溶け', '解け').replace('溶か', '解か')
    text = text.replace('5選', '5000').replace('５選', '5000')
    text = text.replace('ai', 'ai').replace('AI', 'ai').replace('ＡＩ', 'ai')
    # 記号除去
    text = re.sub(r'[「」『』""\'！？!?、。…・：；\s　【】（）()・]', '', text)
    return text

def load_whisper_words():
    """Whisperのワードタイムスタンプを読み込み"""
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

    # 連結テキストを構築
    full_text = ''.join(w['word'] for w in words)
    norm_text = normalize(full_text)

    # 各文字の位置→ワードインデックスのマッピング
    char_to_word = []
    for i, w in enumerate(words):
        for _ in w['word']:
            char_to_word.append(i)

    return words, full_text, norm_text, char_to_word, data.get('duration', 0)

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

def find_sentence_timing(sentence, words, full_text, norm_text, char_to_word, search_start=0):
    """
    台本の文に対応するWhisperのタイムスタンプを見つける
    """
    norm_sent = normalize(sentence)
    if len(norm_sent) < 2:
        return None, search_start

    # 検索開始位置からの正規化テキスト
    search_text = norm_text[search_start:]

    # 完全一致を試す
    idx = search_text.find(norm_sent)
    if idx != -1:
        actual_pos = search_start + idx
        # 正規化位置から元の位置を推定
        orig_start = norm_to_orig_pos(actual_pos, full_text, norm_text)
        orig_end = norm_to_orig_pos(actual_pos + len(norm_sent), full_text, norm_text)

        if orig_start < len(char_to_word) and orig_end <= len(char_to_word):
            start_word_idx = char_to_word[orig_start]
            end_word_idx = char_to_word[min(orig_end - 1, len(char_to_word) - 1)]

            start_time = words[start_word_idx]['start']
            end_time = words[end_word_idx]['end']

            return (start_time, end_time), actual_pos + len(norm_sent)

    # 先頭5文字で部分一致
    partial = norm_sent[:min(5, len(norm_sent))]
    idx = search_text.find(partial)
    if idx != -1:
        actual_pos = search_start + idx
        orig_start = norm_to_orig_pos(actual_pos, full_text, norm_text)

        if orig_start < len(char_to_word):
            start_word_idx = char_to_word[orig_start]
            start_time = words[start_word_idx]['start']

            # 終了時刻は文の長さから推定
            estimated_duration = len(sentence) * 0.1  # 1文字0.1秒
            end_time = start_time + max(0.5, min(2.5, estimated_duration))

            return (start_time, end_time), actual_pos + len(partial)

    return None, search_start

def norm_to_orig_pos(norm_pos, full_text, norm_text):
    """正規化後の位置から元のテキストの位置を推定"""
    if len(norm_text) == 0:
        return 0

    # 正規化と元テキストの対応を構築
    orig_pos = 0
    norm_idx = 0

    for i, char in enumerate(full_text):
        norm_char = normalize(char)
        if norm_char:
            if norm_idx >= norm_pos:
                return i
            norm_idx += len(norm_char)

    return len(full_text) - 1

def sync_subtitles(sentences, words, full_text, norm_text, char_to_word, duration):
    """字幕を同期"""
    synced = []
    search_start = 0
    last_end_time = 0

    for i, sentence in enumerate(sentences):
        timing, new_search_start = find_sentence_timing(
            sentence, words, full_text, norm_text, char_to_word, search_start
        )

        if timing:
            start_time, end_time = timing
            search_start = new_search_start

            # 前の字幕と重複しないように
            if start_time < last_end_time:
                start_time = last_end_time

            # 表示時間の制限
            if end_time - start_time > 2.5:
                end_time = start_time + 2.5
            if end_time - start_time < 0.3:
                end_time = start_time + 0.5

            synced.append({
                'id': i + 1,
                'text': sentence,
                'start': round(start_time, 3),
                'end': round(end_time, 3),
                'matched': True
            })

            last_end_time = end_time
        else:
            # マッチしない場合、前の字幕の直後に配置
            estimated_duration = len(sentence) * 0.1
            start_time = last_end_time
            end_time = start_time + max(0.5, min(2.5, estimated_duration))

            synced.append({
                'id': i + 1,
                'text': sentence,
                'start': round(start_time, 3),
                'end': round(end_time, 3),
                'matched': False
            })

            last_end_time = end_time

    return synced

def fill_gaps(synced, duration):
    """隙間を埋める"""
    for i in range(len(synced) - 1):
        gap = synced[i + 1]['start'] - synced[i]['end']

        if gap > 0.01:
            current_duration = synced[i]['end'] - synced[i]['start']
            max_extend = 2.5 - current_duration
            extend = min(gap, max_extend)

            if extend > 0:
                synced[i]['end'] = round(synced[i]['end'] + extend, 3)

            remaining = synced[i + 1]['start'] - synced[i]['end']
            if remaining > 0:
                next_duration = synced[i + 1]['end'] - synced[i + 1]['start']
                synced[i + 1]['start'] = synced[i]['end']
                synced[i + 1]['end'] = round(synced[i + 1]['start'] + next_duration, 3)

    # 最後の字幕
    if synced and synced[-1]['end'] < duration:
        synced[-1]['end'] = round(duration, 3)

    return synced

def generate_subtitle_ts(synced, output_path):
    """subtitleData.tsを生成"""
    FPS = 30

    lines = ['export const subtitleData = [']
    for s in synced:
        start_frame = int(s['start'] * FPS)
        end_frame = int(s['end'] * FPS)
        text = s['text'].replace('`', '\\`').replace('$', '\\$')
        lines.append(f'  {{ id: {s["id"]}, startFrame: {start_frame}, endFrame: {end_frame}, text: `{text}`, style: "normal" }},')
    lines.append('];')

    with open(output_path, 'w', encoding='utf-8') as f:
        f.write('\n'.join(lines))

def main():
    print("=" * 60)
    print("字幕同期修正スクリプト v4（ワードレベル精密同期）")
    print("=" * 60)

    print("\n1. データ読み込み中...")
    words, full_text, norm_text, char_to_word, duration = load_whisper_words()
    print(f"   Whisperワード: {len(words)}個")
    print(f"   動画長さ: {duration:.1f}秒")

    sentences = load_script()
    print(f"   台本: {len(sentences)}文")

    print("\n2. 同期処理中...")
    synced = sync_subtitles(sentences, words, full_text, norm_text, char_to_word, duration)

    matched_count = sum(1 for s in synced if s.get('matched'))
    print(f"   マッチ: {matched_count}/{len(synced)} ({matched_count/len(synced)*100:.1f}%)")

    print("\n3. 隙間埋め処理中...")
    synced = fill_gaps(synced, duration)

    # matched フラグを削除
    for s in synced:
        s.pop('matched', None)

    # 品質チェック
    gaps = []
    long_displays = []

    for i, s in enumerate(synced):
        display_time = s['end'] - s['start']
        if display_time > 2.5:
            long_displays.append((s['id'], display_time))
        if i > 0:
            gap = s['start'] - synced[i - 1]['end']
            if gap > 0.1:
                gaps.append((s['id'], gap))

    print(f"\n4. 品質チェック:")
    print(f"   カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")
    print(f"   2.5秒超過: {len(long_displays)}件")
    print(f"   0.1秒以上の隙間: {len(gaps)}箇所")

    # 保存
    print("\n5. 保存中...")
    result = {
        'language': 'japanese',
        'duration': duration,
        'sentence_count': len(synced),
        'sentences': synced
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"   JSON: {OUTPUT_PATH}")

    generate_subtitle_ts(synced, SUBTITLE_TS_PATH)
    print(f"   TS: {SUBTITLE_TS_PATH}")

    # サンプル出力（Whisperと比較）
    print("\n" + "=" * 60)
    print("サンプル（最初の10文）:")
    print("=" * 60)
    for s in synced[:10]:
        dur = s['end'] - s['start']
        print(f"[{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:35]}")

    # Whisperとの比較
    print("\n" + "=" * 60)
    print("Whisperワードとの比較（冒頭）:")
    print("=" * 60)
    print("Whisper:")
    for w in words[:20]:
        print(f"  [{w['start']:5.2f}-{w['end']:5.2f}] {w['word']}", end='')
    print()

    print("\n" + "=" * 60)
    print("完了")
    print("=" * 60)

if __name__ == '__main__':
    main()
