#!/usr/bin/env python3
"""
字幕の同期ズレを修正するスクリプト（v3: セグメント区間分配）

アプローチ：
1. Whisperのセグメント（65個）を時間区間として使用
2. 各セグメントの時間範囲内で、対応する台本の文を分配
3. 話すスピードの変化に対応しつつ、音声との同期を維持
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

def normalize(text):
    """比較用に正規化"""
    text = text.lower()
    text = text.replace('溶ける', '解ける').replace('溶け', '解け')
    text = text.replace('ai', 'ai').replace('AI', 'ai')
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
            'norm_text': normalize(seg['text'])
        })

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

        if line.startswith("【") and line.endswith("】"):
            inner = line[1:-1]
            if re.match(r'^[0-9０-９①-⑩]+$', inner):
                continue
            if "｜" in inner or "|" in inner:
                continue
            sentences.append({'text': inner, 'norm_text': normalize(inner)})
            continue

        sentences.append({'text': line, 'norm_text': normalize(line)})

    return sentences

def assign_sentences_to_segments(sentences, segments):
    """
    台本の文をWhisperセグメントに割り当て

    各文がどのセグメントに対応するかを推定
    """
    assignments = []  # [(sentence_idx, segment_idx), ...]

    sent_idx = 0
    seg_idx = 0

    # 台本とWhisperを順番にマッチング
    while sent_idx < len(sentences) and seg_idx < len(segments):
        sent = sentences[sent_idx]
        seg = segments[seg_idx]

        # 現在の文がセグメントに含まれるか確認
        if sent['norm_text'][:5] in seg['norm_text'] or \
           SequenceMatcher(None, sent['norm_text'][:10], seg['norm_text'][:10]).ratio() > 0.5:
            assignments.append((sent_idx, seg_idx))
            sent_idx += 1
        else:
            # マッチしない場合、次のセグメントを試す
            if seg_idx + 1 < len(segments):
                next_seg = segments[seg_idx + 1]
                if sent['norm_text'][:5] in next_seg['norm_text'] or \
                   SequenceMatcher(None, sent['norm_text'][:10], next_seg['norm_text'][:10]).ratio() > 0.5:
                    seg_idx += 1
                    assignments.append((sent_idx, seg_idx))
                    sent_idx += 1
                else:
                    # どちらにもマッチしない場合、現在のセグメントに割り当て
                    assignments.append((sent_idx, seg_idx))
                    sent_idx += 1
            else:
                assignments.append((sent_idx, seg_idx))
                sent_idx += 1

        # セグメントの終了付近なら次へ
        if sent_idx > 0 and seg_idx < len(segments) - 1:
            assigned_to_seg = sum(1 for _, s in assignments if s == seg_idx)
            if assigned_to_seg >= 10:  # 1セグメントに10文以上は多すぎる
                seg_idx += 1

    # 残りの文を最後のセグメントに割り当て
    while sent_idx < len(sentences):
        assignments.append((sent_idx, len(segments) - 1))
        sent_idx += 1

    return assignments

def distribute_within_segments(sentences, segments, assignments, duration):
    """
    各セグメント内で文を時間分配
    """
    # セグメントごとに文をグループ化
    seg_sentences = {}
    for sent_idx, seg_idx in assignments:
        if seg_idx not in seg_sentences:
            seg_sentences[seg_idx] = []
        seg_sentences[seg_idx].append(sent_idx)

    synced = [None] * len(sentences)

    for seg_idx, sent_indices in seg_sentences.items():
        seg = segments[seg_idx]
        seg_start = seg['start']
        seg_end = seg['end']
        seg_duration = seg_end - seg_start

        # このセグメント内の文の総文字数
        total_chars = sum(len(sentences[i]['text']) for i in sent_indices)

        # 各文に時間を割り当て
        current_time = seg_start
        for sent_idx in sent_indices:
            sent = sentences[sent_idx]
            char_count = len(sent['text'])

            # 文字数比率で時間を計算
            if total_chars > 0:
                sent_duration = (char_count / total_chars) * seg_duration
            else:
                sent_duration = seg_duration / len(sent_indices)

            # 0.3〜2.5秒に制限
            sent_duration = max(0.3, min(2.5, sent_duration))

            synced[sent_idx] = {
                'id': sent_idx + 1,
                'text': sent['text'],
                'start': round(current_time, 3),
                'end': round(current_time + sent_duration, 3)
            }

            current_time += sent_duration

    # Noneが残っている場合の処理
    for i, s in enumerate(synced):
        if s is None:
            # 前の文の直後に配置
            if i > 0 and synced[i-1] is not None:
                prev_end = synced[i-1]['end']
                synced[i] = {
                    'id': i + 1,
                    'text': sentences[i]['text'],
                    'start': round(prev_end, 3),
                    'end': round(prev_end + 0.5, 3)
                }
            else:
                synced[i] = {
                    'id': i + 1,
                    'text': sentences[i]['text'],
                    'start': 0,
                    'end': 0.5
                }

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

    # 最後の字幕を動画終了まで延長
    if synced and synced[-1]['end'] < duration:
        gap_to_end = duration - synced[-1]['end']

        # 最後の数文で隙間を分配
        num_to_extend = min(5, len(synced))
        for i in range(len(synced) - num_to_extend, len(synced)):
            s = synced[i]
            current_duration = s['end'] - s['start']
            max_extend = 2.5 - current_duration
            extend = min(gap_to_end / num_to_extend, max_extend)

            if extend > 0:
                s['end'] = round(s['end'] + extend, 3)
                # 次の字幕の開始も調整
                if i + 1 < len(synced):
                    synced[i + 1]['start'] = s['end']

        # 最後の字幕が動画終了に達していない場合
        if synced[-1]['end'] < duration:
            synced[-1]['end'] = round(duration, 3)

    return synced

def enforce_limits(synced):
    """表示時間の制限を強制"""
    for s in synced:
        d = s['end'] - s['start']
        if d > 2.5:
            s['end'] = round(s['start'] + 2.5, 3)
        if d < 0.3:
            s['end'] = round(s['start'] + 0.5, 3)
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
    print("字幕同期修正スクリプト v3（セグメント区間分配）")
    print("=" * 60)

    print("\n1. データ読み込み中...")
    segments, duration = load_whisper_segments()
    print(f"   Whisperセグメント: {len(segments)}個")
    print(f"   動画長さ: {duration:.1f}秒")

    sentences = load_script()
    print(f"   台本: {len(sentences)}文")

    print("\n2. 文をセグメントに割り当て中...")
    assignments = assign_sentences_to_segments(sentences, segments)

    # 割り当て統計
    seg_counts = {}
    for _, seg_idx in assignments:
        seg_counts[seg_idx] = seg_counts.get(seg_idx, 0) + 1
    print(f"   使用セグメント: {len(seg_counts)}個")
    print(f"   平均文数/セグメント: {len(sentences) / len(seg_counts):.1f}")

    print("\n3. セグメント内で時間分配中...")
    synced = distribute_within_segments(sentences, segments, assignments, duration)

    print("\n4. 隙間埋め処理中...")
    synced = fill_gaps(synced, duration)

    print("\n5. 制限適用中...")
    synced = enforce_limits(synced)

    # 最終調整：最後の字幕を動画終了まで延長
    if synced and synced[-1]['end'] < duration:
        synced[-1]['end'] = round(duration, 3)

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

    print(f"\n6. 品質チェック:")
    print(f"   カバー範囲: {synced[0]['start']:.1f}秒 〜 {synced[-1]['end']:.1f}秒")
    print(f"   2.5秒超過: {len(long_displays)}件")
    print(f"   0.3秒未満: {len(short_displays)}件")
    print(f"   0.1秒以上の隙間: {len(gaps)}箇所")

    # Whisperセグメントとの同期チェック
    print(f"\n7. Whisperとの同期チェック:")
    for pct in [10, 30, 50, 70, 90]:
        seg_idx = int(len(segments) * pct / 100)
        seg = segments[seg_idx]

        # このセグメントに割り当てられた最初の文を探す
        for sent_idx, s_idx in assignments:
            if s_idx == seg_idx:
                sent = synced[sent_idx]
                diff = sent['start'] - seg['start']
                print(f"   {pct}%: セグメント{seg['start']:.1f}秒, 字幕{sent['start']:.1f}秒, ズレ{diff:+.1f}秒")
                break

    # 保存
    print("\n8. 保存中...")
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
    print("サンプル（最初の10文）:")
    print("=" * 60)
    for s in synced[:10]:
        dur = s['end'] - s['start']
        print(f"[{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:35]}")

    print("\n最後の5文:")
    for s in synced[-5:]:
        dur = s['end'] - s['start']
        print(f"[{s['start']:6.2f}-{s['end']:6.2f}] ({dur:.1f}s) {s['text'][:35]}")

    print("\n" + "=" * 60)
    print("完了")
    print("=" * 60)

if __name__ == '__main__':
    main()
