#!/usr/bin/env python3
"""
字幕の同期ズレを修正するスクリプト（v5: アンカーポイント補間）

アプローチ：
1. Whisperのワードタイムスタンプでマッチする文をアンカーとして使用
2. マッチしない文はアンカー間で線形補間
3. これにより、マッチ率が低くても累積ドリフトを防止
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
    text = text.replace('お金', 'おかね').replace('金', 'かね')
    text = text.replace('1つ', 'ひとつ').replace('2つ', 'ふたつ').replace('3つ', 'みっつ')
    text = text.replace('１つ', 'ひとつ').replace('２つ', 'ふたつ').replace('３つ', 'みっつ')
    # 記号除去
    text = re.sub(r'[「」『』""\'！？!?、。…・：；\s　【】（）()・\-ー]', '', text)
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

def build_orig_to_norm_mapping(full_text):
    """元のテキスト位置から正規化テキスト位置へのマッピング"""
    mapping = []
    norm_idx = 0
    for char in full_text:
        norm_char = normalize(char)
        mapping.append(norm_idx)
        norm_idx += len(norm_char)
    return mapping

def find_anchors(sentences, words, full_text, norm_text, char_to_word):
    """
    マッチする文をアンカーポイントとして抽出
    """
    anchors = []  # (sentence_idx, start_time, end_time)
    search_start = 0

    # 元テキスト位置→正規化位置のマッピング
    orig_to_norm = build_orig_to_norm_mapping(full_text)

    for i, sentence in enumerate(sentences):
        norm_sent = normalize(sentence)
        if len(norm_sent) < 3:  # 短すぎる文はスキップ
            continue

        # 検索開始位置からの正規化テキスト
        search_text = norm_text[search_start:]

        # 完全一致を試す
        idx = search_text.find(norm_sent)
        if idx != -1:
            actual_pos = search_start + idx

            # 正規化位置から元の位置を探す
            orig_start = None
            orig_end = None
            for j, norm_idx in enumerate(orig_to_norm):
                if norm_idx >= actual_pos and orig_start is None:
                    orig_start = j
                if norm_idx >= actual_pos + len(norm_sent) and orig_end is None:
                    orig_end = j
                    break

            if orig_start is None:
                orig_start = 0
            if orig_end is None:
                orig_end = len(full_text) - 1

            if orig_start < len(char_to_word) and orig_end <= len(char_to_word):
                start_word_idx = char_to_word[orig_start]
                end_word_idx = char_to_word[min(orig_end - 1, len(char_to_word) - 1)]

                start_time = words[start_word_idx]['start']
                end_time = words[end_word_idx]['end']

                anchors.append({
                    'sent_idx': i,
                    'start': start_time,
                    'end': end_time,
                    'text': sentence[:30]
                })

                search_start = actual_pos + len(norm_sent)
                continue

        # 先頭部分でマッチを試す（より短い文字数で）
        for match_len in [8, 6, 4]:
            if len(norm_sent) < match_len:
                continue
            partial = norm_sent[:match_len]
            idx = search_text.find(partial)
            if idx != -1:
                actual_pos = search_start + idx

                # 正規化位置から元の位置を探す
                orig_start = None
                for j, norm_idx in enumerate(orig_to_norm):
                    if norm_idx >= actual_pos:
                        orig_start = j
                        break

                if orig_start is None:
                    orig_start = 0

                if orig_start < len(char_to_word):
                    start_word_idx = char_to_word[orig_start]
                    start_time = words[start_word_idx]['start']

                    # 終了時刻は文の長さから推定
                    estimated_duration = len(sentence) * 0.08
                    end_time = start_time + max(0.5, min(2.5, estimated_duration))

                    anchors.append({
                        'sent_idx': i,
                        'start': start_time,
                        'end': end_time,
                        'text': sentence[:30],
                        'partial': True
                    })

                    search_start = actual_pos + match_len
                    break

    return anchors

def interpolate_timing(sentences, anchors, duration):
    """
    アンカーポイント間を線形補間して全文のタイミングを決定
    """
    n = len(sentences)
    synced = []

    # アンカーを辞書化
    anchor_dict = {a['sent_idx']: a for a in anchors}

    # 先頭と末尾に仮想アンカーを追加
    if 0 not in anchor_dict:
        anchors.insert(0, {'sent_idx': -1, 'start': 0, 'end': 0})
    if n - 1 not in anchor_dict:
        anchors.append({'sent_idx': n, 'start': duration, 'end': duration})

    # アンカーをソート
    anchors = sorted(anchors, key=lambda x: x['sent_idx'])

    # 各アンカー間を補間
    for anchor_idx in range(len(anchors) - 1):
        prev_anchor = anchors[anchor_idx]
        next_anchor = anchors[anchor_idx + 1]

        prev_idx = prev_anchor['sent_idx']
        next_idx = next_anchor['sent_idx']
        prev_time = prev_anchor['end'] if prev_idx >= 0 else prev_anchor['start']
        next_time = next_anchor['start']

        # この区間の文（アンカー間）
        start_sent_idx = max(0, prev_idx + 1)
        end_sent_idx = min(n, next_idx)

        if start_sent_idx >= end_sent_idx:
            continue

        # 区間内の文の総文字数
        total_chars = sum(len(sentences[j]) for j in range(start_sent_idx, end_sent_idx))
        if total_chars == 0:
            total_chars = 1

        # 時間幅
        time_range = next_time - prev_time

        # 文字数比率で時間を分配
        current_time = prev_time
        for j in range(start_sent_idx, end_sent_idx):
            char_ratio = len(sentences[j]) / total_chars
            sent_duration = time_range * char_ratio

            # 表示時間の制限
            sent_duration = max(0.3, min(2.5, sent_duration))

            end_time = min(current_time + sent_duration, next_time)

            synced.append({
                'id': j + 1,
                'text': sentences[j],
                'start': round(current_time, 3),
                'end': round(end_time, 3),
                'anchored': j in anchor_dict
            })

            current_time = end_time

    # IDでソート
    synced = sorted(synced, key=lambda x: x['id'])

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
        extend = min(duration - synced[-1]['end'], 2.5 - (synced[-1]['end'] - synced[-1]['start']))
        if extend > 0:
            synced[-1]['end'] = round(synced[-1]['end'] + extend, 3)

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
    print("字幕同期修正スクリプト v5（アンカーポイント補間）")
    print("=" * 60)

    print("\n1. データ読み込み中...")
    words, full_text, norm_text, char_to_word, duration = load_whisper_words()
    print(f"   Whisperワード: {len(words)}個")
    print(f"   動画長さ: {duration:.1f}秒")

    sentences = load_script()
    print(f"   台本: {len(sentences)}文")

    print("\n2. アンカーポイント抽出中...")
    anchors = find_anchors(sentences, words, full_text, norm_text, char_to_word)
    print(f"   アンカー: {len(anchors)}個 ({len(anchors)/len(sentences)*100:.1f}%)")

    # アンカーの分布を表示
    anchor_indices = [a['sent_idx'] for a in anchors]
    print(f"   分布: 0-100: {sum(1 for i in anchor_indices if i < 100)}, "
          f"100-200: {sum(1 for i in anchor_indices if 100 <= i < 200)}, "
          f"200-300: {sum(1 for i in anchor_indices if 200 <= i < 300)}, "
          f"300+: {sum(1 for i in anchor_indices if i >= 300)}")

    print("\n3. 補間処理中...")
    synced = interpolate_timing(sentences, anchors.copy(), duration)
    print(f"   生成: {len(synced)}文")

    print("\n4. 隙間埋め処理中...")
    synced = fill_gaps(synced, duration)

    # anchored フラグを削除
    for s in synced:
        s.pop('anchored', None)

    # 品質チェック
    gaps = []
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

    print(f"\n5. 品質チェック:")
    print(f"   カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")
    print(f"   2.5秒超過: {len(long_displays)}件")
    print(f"   0.3秒未満: {len(short_displays)}件")
    print(f"   0.1秒以上の隙間: {len(gaps)}箇所")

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

    # アンカーのサンプル
    print("\n" + "=" * 60)
    print("アンカーポイント（最初の10個）:")
    print("=" * 60)
    for a in anchors[:10]:
        partial = " (部分)" if a.get('partial') else ""
        print(f"  文{a['sent_idx']+1}: [{a['start']:5.2f}-{a['end']:5.2f}] {a['text']}{partial}")

    print("\n" + "=" * 60)
    print("完了")
    print("=" * 60)

if __name__ == '__main__':
    main()
