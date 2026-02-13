#!/usr/bin/env python3
"""
字幕の同期ズレを修正するスクリプト（v6: セグメント+ワードハイブリッド）

アプローチ：
1. v3のセグメントベース分配を基盤
2. 各セグメント内でワードマッチを試み、マッチした場合は実際のタイムスタンプを使用
3. マッチしない場合は文字数比率で分配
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
    # 表記揺れを統一（より広範囲）
    text = text.replace('溶ける', '解ける').replace('溶け', '解け').replace('溶か', '解か')
    text = text.replace('5選', '5000').replace('５選', '5000')
    text = text.replace('ai', 'ai').replace('AI', 'ai').replace('ＡＩ', 'ai')
    text = text.replace('お金', 'おかね').replace('金', 'かね')
    # 記号除去
    text = re.sub(r'[「」『』""\'！？!?、。…・：；\s　【】（）()・\-ー→]', '', text)
    return text

def load_whisper_data():
    """Whisperデータを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = data.get('segments', [])
    duration = data.get('duration', 0)

    # ワードも抽出
    words = []
    for seg in segments:
        for w in seg.get('words', []):
            words.append({
                'word': w['word'],
                'start': w['start'],
                'end': w['end'],
                'seg_idx': segments.index(seg)
            })

    return segments, words, duration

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

def assign_sentences_to_segments(sentences, segments):
    """台本の文をWhisperセグメントに割り当て"""
    script_full = ''.join(sentences)
    whisper_full = ''.join(seg['text'] for seg in segments)

    norm_script = normalize(script_full)
    norm_whisper = normalize(whisper_full)

    # 文字比率でセグメントを割り当て
    script_chars = [len(s) for s in sentences]
    total_script_chars = sum(script_chars)

    seg_chars = [len(seg['text']) for seg in segments]
    total_seg_chars = sum(seg_chars)

    assignments = []
    script_pos = 0

    for i, sent in enumerate(sentences):
        # この文の相対位置（0-1）
        sent_mid = (script_pos + len(sent) / 2) / total_script_chars

        # 対応するセグメントを見つける
        seg_pos = 0
        seg_idx = 0
        for j, seg_char in enumerate(seg_chars):
            seg_mid = (seg_pos + seg_char / 2) / total_seg_chars
            if seg_mid >= sent_mid:
                seg_idx = j
                break
            seg_pos += seg_char
            seg_idx = j

        assignments.append(seg_idx)
        script_pos += len(sent)

    return assignments

def find_word_timing_in_segment(sentence, words, seg_start, seg_end):
    """
    セグメント内でワードマッチを試みる
    """
    norm_sent = normalize(sentence)
    if len(norm_sent) < 3:
        return None

    # このセグメント内のワード
    seg_words = [w for w in words if seg_start <= w['start'] < seg_end]
    if not seg_words:
        return None

    # セグメント内のテキストを連結
    seg_text = ''.join(w['word'] for w in seg_words)
    norm_seg_text = normalize(seg_text)

    # 完全一致
    idx = norm_seg_text.find(norm_sent)
    if idx != -1:
        # マッチ位置からワードを特定
        char_pos = 0
        start_word = None
        end_word = None

        for w in seg_words:
            word_len = len(normalize(w['word']))
            if char_pos <= idx < char_pos + word_len and start_word is None:
                start_word = w
            if char_pos < idx + len(norm_sent) <= char_pos + word_len:
                end_word = w
                break
            char_pos += word_len

        if start_word:
            return {
                'start': start_word['start'],
                'end': end_word['end'] if end_word else start_word['end'],
                'matched': True
            }

    # 先頭部分マッチ
    for match_len in [6, 4]:
        if len(norm_sent) < match_len:
            continue
        partial = norm_sent[:match_len]
        idx = norm_seg_text.find(partial)
        if idx != -1:
            char_pos = 0
            for w in seg_words:
                word_len = len(normalize(w['word']))
                if char_pos <= idx < char_pos + word_len:
                    return {
                        'start': w['start'],
                        'end': None,  # 終了は推定
                        'matched': 'partial'
                    }
                char_pos += word_len

    return None

def sync_subtitles(sentences, segments, words, duration, assignments):
    """字幕を同期"""
    synced = []

    # セグメントごとに文をグループ化
    seg_sentences = {}
    for i, seg_idx in enumerate(assignments):
        if seg_idx not in seg_sentences:
            seg_sentences[seg_idx] = []
        seg_sentences[seg_idx].append(i)

    matched_count = 0
    partial_count = 0

    for seg_idx, sent_indices in seg_sentences.items():
        if seg_idx >= len(segments):
            seg_idx = len(segments) - 1

        seg = segments[seg_idx]
        seg_start = seg['start']
        seg_end = seg['end']
        seg_duration = seg_end - seg_start

        # このセグメント内の文の総文字数
        total_chars = sum(len(sentences[i]) for i in sent_indices)
        if total_chars == 0:
            total_chars = 1

        current_time = seg_start

        for sent_idx in sent_indices:
            sentence = sentences[sent_idx]
            char_ratio = len(sentence) / total_chars

            # まずワードマッチを試みる
            word_timing = find_word_timing_in_segment(sentence, words, seg_start, seg_end)

            if word_timing and word_timing['matched'] == True:
                start_time = word_timing['start']
                end_time = word_timing['end']
                matched_count += 1
            elif word_timing and word_timing['matched'] == 'partial':
                start_time = word_timing['start']
                estimated_duration = len(sentence) * 0.08
                end_time = start_time + max(0.5, min(2.5, estimated_duration))
                partial_count += 1
            else:
                # 文字数比率で分配
                estimated_duration = seg_duration * char_ratio
                start_time = current_time
                end_time = start_time + estimated_duration

            # 表示時間の制限
            display_duration = end_time - start_time
            if display_duration > 2.5:
                end_time = start_time + 2.5
            if display_duration < 0.3:
                end_time = start_time + 0.5

            # セグメント内に収める
            start_time = max(seg_start, min(start_time, seg_end - 0.3))
            end_time = min(seg_end, max(end_time, start_time + 0.3))

            synced.append({
                'id': sent_idx + 1,
                'text': sentence,
                'start': round(start_time, 3),
                'end': round(end_time, 3)
            })

            current_time = end_time

    # IDでソート
    synced = sorted(synced, key=lambda x: x['id'])

    # 時間順にソートして重複を解消
    synced = sorted(synced, key=lambda x: x['start'])

    # ID順に戻してstart順を維持
    for i, s in enumerate(synced):
        pass  # startでソート済み

    print(f"   ワードマッチ: {matched_count}件, 部分マッチ: {partial_count}件")

    return synced

def fix_overlaps_and_gaps(synced, duration):
    """重複と隙間を修正"""
    # 時間順にソート
    synced = sorted(synced, key=lambda x: x['start'])

    # 重複を解消
    for i in range(len(synced) - 1):
        if synced[i]['end'] > synced[i + 1]['start']:
            # 中間点で分割
            mid = (synced[i]['end'] + synced[i + 1]['start']) / 2
            synced[i]['end'] = round(mid, 3)
            synced[i + 1]['start'] = round(mid, 3)

    # 隙間を埋める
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
                synced[i + 1]['start'] = synced[i]['end']

    # 最後の字幕
    if synced and synced[-1]['end'] < duration:
        extend = min(duration - synced[-1]['end'], 2.5 - (synced[-1]['end'] - synced[-1]['start']))
        if extend > 0:
            synced[-1]['end'] = round(min(synced[-1]['end'] + extend, duration), 3)

    # 最小表示時間の保証
    for s in synced:
        if s['end'] - s['start'] < 0.3:
            s['end'] = round(s['start'] + 0.3, 3)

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
    print("字幕同期修正スクリプト v6（セグメント+ワードハイブリッド）")
    print("=" * 60)

    print("\n1. データ読み込み中...")
    segments, words, duration = load_whisper_data()
    print(f"   Whisperセグメント: {len(segments)}個")
    print(f"   Whisperワード: {len(words)}個")
    print(f"   動画長さ: {duration:.1f}秒")

    sentences = load_script()
    print(f"   台本: {len(sentences)}文")

    print("\n2. セグメント割り当て中...")
    assignments = assign_sentences_to_segments(sentences, segments)

    print("\n3. 同期処理中...")
    synced = sync_subtitles(sentences, segments, words, duration, assignments)

    print("\n4. 重複・隙間修正中...")
    synced = fix_overlaps_and_gaps(synced, duration)

    # 品質チェック
    gaps = []
    overlaps = []
    long_displays = []
    short_displays = []

    for i, s in enumerate(synced):
        display_time = s['end'] - s['start']
        if display_time > 2.5:
            long_displays.append((s['id'], display_time))
        if display_time < 0.3:
            short_displays.append((s['id'], display_time))
        if i > 0:
            gap = s['start'] - synced[i - 1]['end']
            if gap > 0.1:
                gaps.append((s['id'], gap))
            if gap < -0.01:
                overlaps.append((s['id'], gap))

    print(f"\n5. 品質チェック:")
    print(f"   カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")
    print(f"   2.5秒超過: {len(long_displays)}件")
    print(f"   0.3秒未満: {len(short_displays)}件")
    print(f"   0.1秒以上の隙間: {len(gaps)}箇所")
    print(f"   重複: {len(overlaps)}箇所")

    # 保存
    print("\n6. 保存中...")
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

    # サンプル出力
    print("\n" + "=" * 60)
    print("サンプル（最初の15文）:")
    print("=" * 60)
    for s in synced[:15]:
        dur = s['end'] - s['start']
        print(f"[{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:35]}")

    # Whisperとの比較
    print("\n" + "=" * 60)
    print("Whisperワードとの比較（冒頭）:")
    print("=" * 60)
    print("Whisper:")
    for w in words[:25]:
        print(f"  [{w['start']:5.2f}-{w['end']:5.2f}] {w['word']}", end='')
    print()

    # 同期精度チェック（特定のフレーズ）
    print("\n" + "=" * 60)
    print("同期精度チェック:")
    print("=" * 60)

    check_phrases = [
        ("炎上覚悟で言います", 4.10),
        ("AI副業、", 5.46),
        ("時間もお金も溶ける。", 11.14)
    ]

    for phrase, expected_start in check_phrases:
        for s in synced:
            if phrase in s['text']:
                diff = s['start'] - expected_start
                print(f"  「{phrase}」")
                print(f"    Whisper: {expected_start:.2f}秒, 字幕: {s['start']:.2f}秒, 差: {diff:+.2f}秒")
                break

    print("\n" + "=" * 60)
    print("完了")
    print("=" * 60)

if __name__ == '__main__':
    main()
