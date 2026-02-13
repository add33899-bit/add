#!/usr/bin/env python3
"""
字幕の同期ズレを修正するスクリプト（v7: ワードマッチ優先）

アプローチ：
1. 全文に対してワードマッチを試みる（セグメント順に検索）
2. マッチした文はWhisperのタイミングをそのまま使用
3. マッチしない文は前後の文の間に補間配置
4. 最後に重複を解消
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
    text = text.replace('溶ける', '解ける').replace('溶け', '解け').replace('溶か', '解か')
    text = text.replace('5選', '5000').replace('５選', '5000')
    text = text.replace('ai', 'ai').replace('AI', 'ai').replace('ＡＩ', 'ai')
    # 「お金」と「金」を統一（順序重要：先に「お金」を処理）
    text = text.replace('お金', 'かね').replace('金', 'かね')
    text = re.sub(r'[「」『』""\'！？!?、。…・：；\s　【】（）()・\-ー→]', '', text)
    return text

def load_whisper_data():
    """Whisperデータを読み込み"""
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

    # 元テキスト位置→正規化テキスト位置マッピング
    orig_to_norm = []
    norm_idx = 0
    for char in full_text:
        orig_to_norm.append(norm_idx)
        norm_char = normalize(char)
        norm_idx += len(norm_char)

    # 元テキスト位置→ワードインデックス
    char_to_word = []
    for i, w in enumerate(words):
        for _ in w['word']:
            char_to_word.append(i)

    return words, full_text, norm_text, orig_to_norm, char_to_word, data.get('duration', 0)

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

def find_word_timing(sentence, words, full_text, norm_text, orig_to_norm, char_to_word, search_start=0):
    """
    文に対応するWhisperのワードタイムスタンプを見つける
    """
    norm_sent = normalize(sentence)
    if len(norm_sent) < 3:
        return None, search_start

    search_text = norm_text[search_start:]

    # 完全一致を試す
    idx = search_text.find(norm_sent)
    if idx != -1:
        norm_pos = search_start + idx

        # 正規化位置から元の位置を探す
        orig_start = None
        orig_end = None
        for j, nm in enumerate(orig_to_norm):
            if nm >= norm_pos and orig_start is None:
                orig_start = j
            if nm >= norm_pos + len(norm_sent) and orig_end is None:
                orig_end = j
                break

        if orig_start is None:
            orig_start = 0
        if orig_end is None:
            orig_end = len(full_text) - 1

        if orig_start < len(char_to_word) and orig_end <= len(char_to_word):
            start_word_idx = char_to_word[orig_start]
            end_word_idx = char_to_word[min(orig_end - 1, len(char_to_word) - 1)]

            return {
                'start': words[start_word_idx]['start'],
                'end': words[end_word_idx]['end'],
                'matched': 'full'
            }, norm_pos + len(norm_sent)

    # 先頭部分マッチ
    for match_len in [8, 6, 4]:
        if len(norm_sent) < match_len:
            continue
        partial = norm_sent[:match_len]
        idx = search_text.find(partial)
        if idx != -1:
            norm_pos = search_start + idx

            orig_start = None
            for j, nm in enumerate(orig_to_norm):
                if nm >= norm_pos:
                    orig_start = j
                    break

            if orig_start is None:
                orig_start = 0

            if orig_start < len(char_to_word):
                start_word_idx = char_to_word[orig_start]
                estimated_duration = len(sentence) * 0.08
                end_time = words[start_word_idx]['start'] + max(0.5, min(2.5, estimated_duration))

                return {
                    'start': words[start_word_idx]['start'],
                    'end': end_time,
                    'matched': 'partial'
                }, norm_pos + match_len

    return None, search_start

def sync_all_sentences(sentences, words, full_text, norm_text, orig_to_norm, char_to_word, duration):
    """全文を同期"""
    synced = []
    search_start = 0
    matched_count = 0
    partial_count = 0

    # Phase 1: 全文でワードマッチを試みる
    for i, sentence in enumerate(sentences):
        timing, new_search_start = find_word_timing(
            sentence, words, full_text, norm_text, orig_to_norm, char_to_word, search_start
        )

        if timing:
            synced.append({
                'id': i + 1,
                'text': sentence,
                'start': timing['start'],
                'end': timing['end'],
                'matched': timing['matched']
            })
            search_start = new_search_start
            if timing['matched'] == 'full':
                matched_count += 1
            else:
                partial_count += 1
        else:
            # マッチしない場合はプレースホルダー
            synced.append({
                'id': i + 1,
                'text': sentence,
                'start': None,
                'end': None,
                'matched': False
            })

    print(f"   完全マッチ: {matched_count}件, 部分マッチ: {partial_count}件")

    # Phase 2: マッチしない文を補間
    # 前後のマッチした文の間に配置
    for i, s in enumerate(synced):
        if s['start'] is not None:
            continue

        # 前のマッチした文を探す
        prev_end = 0
        prev_idx = -1
        for j in range(i - 1, -1, -1):
            if synced[j]['start'] is not None:
                prev_end = synced[j]['end']
                prev_idx = j
                break

        # 次のマッチした文を探す
        next_start = duration
        next_idx = len(synced)
        for j in range(i + 1, len(synced)):
            if synced[j]['start'] is not None:
                next_start = synced[j]['start']
                next_idx = j
                break

        # この区間のマッチしない文の数
        unmatched_in_range = []
        for j in range(prev_idx + 1, next_idx):
            if synced[j]['start'] is None:
                unmatched_in_range.append(j)

        if not unmatched_in_range:
            continue

        # 時間幅
        time_range = next_start - prev_end
        if time_range <= 0:
            time_range = 0.5

        # 文字数比率で分配
        total_chars = sum(len(synced[j]['text']) for j in unmatched_in_range)
        if total_chars == 0:
            total_chars = 1

        current_time = prev_end
        for j in unmatched_in_range:
            char_ratio = len(synced[j]['text']) / total_chars
            sent_duration = time_range * char_ratio
            sent_duration = max(0.3, min(2.5, sent_duration))

            synced[j]['start'] = current_time
            synced[j]['end'] = current_time + sent_duration
            current_time += sent_duration

    return synced

def fix_timing(synced, duration):
    """タイミングを修正"""
    # まず動画長を超えないように調整
    for s in synced:
        if s['start'] >= duration:
            s['start'] = duration - 0.5
        if s['end'] > duration:
            s['end'] = duration
        if s['start'] < 0:
            s['start'] = 0

    # 時間順にソート
    synced = sorted(synced, key=lambda x: (x['start'], x['id']))

    # 重複を解消（複数回実行）
    for _ in range(3):
        for i in range(len(synced) - 1):
            if synced[i]['end'] > synced[i + 1]['start']:
                # 後の文がマッチしている場合、前の文を短くする
                if synced[i + 1].get('matched') and not synced[i].get('matched'):
                    synced[i]['end'] = synced[i + 1]['start']
                elif synced[i].get('matched') and not synced[i + 1].get('matched'):
                    synced[i + 1]['start'] = synced[i]['end']
                else:
                    # 両方マッチまたは両方非マッチの場合、前の文を短くする
                    synced[i]['end'] = synced[i + 1]['start']

            # 表示時間が短すぎる場合は調整
            if synced[i]['end'] - synced[i]['start'] < 0.1:
                synced[i]['end'] = synced[i]['start'] + 0.3

    # 隙間を埋める
    for i in range(len(synced) - 1):
        gap = synced[i + 1]['start'] - synced[i]['end']
        if gap > 0.01:
            current_duration = synced[i]['end'] - synced[i]['start']
            max_extend = 2.5 - current_duration
            extend = min(gap, max_extend)
            if extend > 0:
                synced[i]['end'] = synced[i]['end'] + extend

            remaining = synced[i + 1]['start'] - synced[i]['end']
            if remaining > 0:
                synced[i + 1]['start'] = synced[i]['end']

    # 最小表示時間の保証（次の文と重複しないように）
    for i, s in enumerate(synced):
        if s['end'] - s['start'] < 0.3:
            max_end = synced[i + 1]['start'] if i < len(synced) - 1 else duration
            s['end'] = min(s['start'] + 0.3, max_end)

    # 最後の字幕を動画終了まで延長
    if synced and synced[-1]['end'] < duration:
        extend = min(duration - synced[-1]['end'], 2.5 - (synced[-1]['end'] - synced[-1]['start']))
        if extend > 0:
            synced[-1]['end'] = min(synced[-1]['end'] + extend, duration)

    # round
    for s in synced:
        s['start'] = round(s['start'], 3)
        s['end'] = round(min(s['end'], duration), 3)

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
    print("字幕同期修正スクリプト v7（ワードマッチ優先）")
    print("=" * 60)

    print("\n1. データ読み込み中...")
    words, full_text, norm_text, orig_to_norm, char_to_word, duration = load_whisper_data()
    print(f"   Whisperワード: {len(words)}個")
    print(f"   動画長さ: {duration:.1f}秒")

    sentences = load_script()
    print(f"   台本: {len(sentences)}文")

    print("\n2. 同期処理中...")
    synced = sync_all_sentences(sentences, words, full_text, norm_text, orig_to_norm, char_to_word, duration)

    print("\n3. タイミング修正中...")
    synced = fix_timing(synced, duration)

    # matched フラグを削除
    for s in synced:
        s.pop('matched', None)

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

    print(f"\n4. 品質チェック:")
    print(f"   カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")
    print(f"   2.5秒超過: {len(long_displays)}件")
    print(f"   0.3秒未満: {len(short_displays)}件")
    print(f"   0.1秒以上の隙間: {len(gaps)}箇所")
    print(f"   重複: {len(overlaps)}箇所")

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

    # 同期精度チェック
    print("\n" + "=" * 60)
    print("同期精度チェック:")
    print("=" * 60)
    check_phrases = [
        ("炎上覚悟で言います", 4.10),
        ("AI副業、", 5.46),
        ("時間もお金も溶ける", 11.14),
        ("マジで溶けます", 12.96)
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
