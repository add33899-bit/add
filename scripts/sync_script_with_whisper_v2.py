#!/usr/bin/env python3
"""
台本テキストにWhisperのタイムスタンプを割り当てる（v2: あいまいマッチング）

アプローチ：
1. Whisperのセグメントを使用（ワードより安定）
2. 台本の各文をWhisperセグメントとあいまいマッチ
3. 音声の流れに沿って順次マッチング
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

def normalize_for_compare(text):
    """比較用に正規化"""
    text = text.lower()
    # 表記揺れを統一
    text = text.replace('溶ける', '解ける').replace('溶け', '解け')
    text = text.replace('5選', '5000').replace('５選', '5000')
    text = text.replace('ai', 'ai').replace('ＡＩ', 'ai').replace('AI', 'ai')
    text = text.replace('note', 'ノート').replace('ノート', 'ノート')
    text = text.replace('bgm', 'bgm').replace('BGM', 'bgm')
    text = text.replace('line', 'ライン').replace('LINE', 'ライン')
    text = text.replace('youtube', 'youtube').replace('YouTube', 'youtube')
    text = text.replace('sns', 'sns').replace('SNS', 'sns')
    text = text.replace('lp', 'lp').replace('LP', 'lp')
    text = text.replace('ok', 'ok').replace('OK', 'ok')
    # 記号除去
    text = re.sub(r'[「」『』""\'！？!?、。…・：；\s　【】]', '', text)
    return text

def load_whisper_segments():
    """Whisperのセグメントを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        segments.append({
            'text': seg['text'],
            'start': seg['start'],
            'end': seg['end'],
            'words': seg.get('words', [])
        })

    # セグメントを時間順にソート
    segments.sort(key=lambda x: x['start'])

    return segments, data.get('duration', 0)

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

def find_segment_match(script_text, segments, start_idx=0, look_ahead=10):
    """台本テキストにマッチするセグメントを探す"""
    norm_script = normalize_for_compare(script_text)

    if len(norm_script) < 2:
        return None

    best_match = None
    best_ratio = 0.5  # 最低50%の一致が必要

    # 現在位置から少し先まで探す
    for i in range(start_idx, min(start_idx + look_ahead, len(segments))):
        seg = segments[i]
        norm_seg = normalize_for_compare(seg['text'])

        # 完全一致チェック
        if norm_script in norm_seg or norm_seg in norm_script:
            return i, 1.0

        # 部分一致チェック（台本の最初の部分がセグメントに含まれる）
        check_len = min(len(norm_script), 10)
        if norm_script[:check_len] in norm_seg:
            return i, 0.9

        # あいまいマッチ
        ratio = SequenceMatcher(None, norm_script, norm_seg).ratio()
        if ratio > best_ratio:
            best_ratio = ratio
            best_match = i

    if best_match is not None:
        return best_match, best_ratio

    return None

def estimate_time_in_segment(script_text, segment, position='start'):
    """セグメント内での推定時刻を計算"""
    words = segment.get('words', [])
    if not words:
        if position == 'start':
            return segment['start']
        else:
            return segment['end']

    norm_script = normalize_for_compare(script_text)

    # ワードを連結して位置を探す
    word_text = ''
    for w in words:
        word_text += normalize_for_compare(w['word'])

    # 台本テキストの開始位置を探す
    idx = word_text.find(norm_script[:min(5, len(norm_script))])
    if idx == -1:
        return segment['start'] if position == 'start' else segment['end']

    # インデックスからワードを特定
    char_count = 0
    for w in words:
        norm_word = normalize_for_compare(w['word'])
        if char_count + len(norm_word) > idx:
            return w['start']
        char_count += len(norm_word)

    return segment['start'] if position == 'start' else segment['end']

def sync_script_with_whisper():
    """メイン処理"""
    print("Whisperデータを読み込み中...")
    segments, duration = load_whisper_segments()
    print(f"  セグメント数: {len(segments)}")

    print("台本を読み込み中...")
    script_sentences = load_script()
    print(f"  文数: {len(script_sentences)}")

    print("同期処理中...")

    synced_sentences = []
    current_seg_idx = 0
    last_end_time = 0
    matched_count = 0

    for i, sentence in enumerate(script_sentences):
        match = find_segment_match(sentence, segments, current_seg_idx)

        if match:
            seg_idx, ratio = match
            seg = segments[seg_idx]

            # より正確な開始時刻を推定
            start_time = estimate_time_in_segment(sentence, seg, 'start')

            # 終了時刻は次の文との関係で決める
            end_time = seg['end']

            # 時間の妥当性チェック
            if start_time < last_end_time:
                start_time = last_end_time

            # 最大表示時間を2.5秒に制限
            if end_time - start_time > 2.5:
                end_time = start_time + min(2.5, len(sentence) * 0.12)

            if end_time <= start_time:
                end_time = start_time + 0.5

            synced_sentences.append({
                'id': len(synced_sentences) + 1,
                'text': sentence,
                'start': round(start_time, 3),
                'end': round(end_time, 3),
                'matched': True,
                'match_ratio': round(ratio, 2)
            })

            last_end_time = end_time
            matched_count += 1

            # セグメントインデックスを進める（同じセグメントに複数の文がある場合も考慮）
            if seg_idx >= current_seg_idx:
                current_seg_idx = seg_idx
        else:
            # マッチしない場合、前の文の終了時刻から推定
            estimated_duration = len(sentence) * 0.1
            start_time = last_end_time
            end_time = start_time + max(0.5, min(2.5, estimated_duration))

            # 動画の長さを超えないように
            if end_time > duration:
                end_time = duration

            synced_sentences.append({
                'id': len(synced_sentences) + 1,
                'text': sentence,
                'start': round(start_time, 3),
                'end': round(end_time, 3),
                'matched': False
            })

            last_end_time = end_time

    # タイムスタンプの重複を解消
    for i in range(1, len(synced_sentences)):
        if synced_sentences[i]['start'] < synced_sentences[i-1]['end']:
            synced_sentences[i]['start'] = synced_sentences[i-1]['end']
        if synced_sentences[i]['end'] <= synced_sentences[i]['start']:
            synced_sentences[i]['end'] = synced_sentences[i]['start'] + 0.5

    # 最後の字幕が動画の長さを超えないように
    if synced_sentences and synced_sentences[-1]['end'] > duration:
        synced_sentences[-1]['end'] = round(duration, 3)

    # 結果を保存
    result = {
        'language': 'japanese',
        'duration': duration,
        'sentence_count': len(synced_sentences),
        'matched_count': matched_count,
        'match_rate': round(matched_count / len(synced_sentences) * 100, 1),
        'sentences': synced_sentences
    }

    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n結果:")
    print(f"  総文数: {len(synced_sentences)}")
    print(f"  マッチ: {matched_count}")
    print(f"  未マッチ: {len(synced_sentences) - matched_count}")
    print(f"  マッチ率: {result['match_rate']}%")
    print(f"  出力: {OUTPUT_PATH}")

    # 品質チェック
    gaps = []
    for i in range(1, len(synced_sentences)):
        gap = synced_sentences[i]['start'] - synced_sentences[i-1]['end']
        if gap > 0.5:
            gaps.append((i, gap))

    print(f"\n品質チェック:")
    print(f"  0.5秒以上の隙間: {len(gaps)}箇所")

    # サンプル出力
    print("\n最初の15文:")
    for s in synced_sentences[:15]:
        status = "✓" if s.get('matched') else "✗"
        ratio = f"({s.get('match_ratio', 0):.0%})" if s.get('matched') else ""
        print(f"  {status}{ratio} [{s['start']:.2f}-{s['end']:.2f}] {s['text'][:25]}...")

    return result

if __name__ == '__main__':
    sync_script_with_whisper()
