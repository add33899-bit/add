#!/usr/bin/env python3
"""
字幕タイミング修正スクリプト

修正内容:
1. 短すぎる字幕を最小1秒に延長
2. 長い字幕（25文字以上）を分割
3. 字幕間の隙間を確保（3フレーム以上）
4. 全体のタイムラインを再調整
"""

import json
import re
from pathlib import Path

FPS = 30
MIN_DURATION_FRAMES = 30  # 最小1秒
MIN_GAP_FRAMES = 3  # 最小隙間 0.1秒
MAX_CHARS = 25  # 最大文字数

BASE_DIR = Path('/Applications/project-C')
INPUT_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitles_shifted.json'
OUTPUT_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitles_shifted.json'


def split_long_text(text, max_chars=MAX_CHARS):
    """長い文を適切な位置で分割"""
    if len(text) <= max_chars:
        return [text]

    # 分割候補位置（優先順）
    split_chars = ['、', '。', '！', '？', ' ', '　']

    parts = []
    remaining = text

    while len(remaining) > max_chars:
        # 分割位置を探す
        best_pos = -1

        # max_chars以内で最も後ろにある分割文字を探す
        for char in split_chars:
            pos = remaining[:max_chars].rfind(char)
            if pos > best_pos and pos > 5:  # 最低5文字は残す
                best_pos = pos + 1  # 分割文字の後ろで分割

        # 分割文字が見つからない場合、強制的に分割
        if best_pos <= 5:
            best_pos = max_chars

        parts.append(remaining[:best_pos].strip())
        remaining = remaining[best_pos:].strip()

    if remaining:
        parts.append(remaining)

    return parts


def determine_style(text):
    """スタイルを判定"""
    if text.startswith('【') and '】' in text:
        return 'gold'
    for w in ['損', '怖い', '難しい', '厳しい', '削られ', '折れ', '失敗', '消耗', '地獄', '詰み', '埋もれ', '切られ', '重い', '弱']:
        if w in text:
            return 'blue'
    for w in ['強い', '稼げる', 'おすすめ', '最強', '伸び', '早い', '簡単', '青天井', '再現性', '資産', 'メリット']:
        if w in text:
            return 'gold'
    return 'normal'


def extract_highlights(text):
    """ハイライトを抽出"""
    hl = []
    nums = re.findall(r'\d+[万円個本件日秒分%]?', text)
    hl.extend(nums)
    for kw in ['副業', 'AI', 'おすすめ']:
        if kw in text and kw not in hl:
            hl.append(kw)
    return hl[:3]


def main():
    print("=" * 60)
    print("字幕タイミング修正スクリプト")
    print("=" * 60)

    # 読み込み
    with open(INPUT_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    print(f"\n入力セグメント数: {len(data)}")

    # 1. 長い字幕を分割
    print("\n[1/4] 長い字幕を分割...")
    expanded = []
    split_count = 0

    for item in data:
        text = item['text']
        parts = split_long_text(text)

        if len(parts) == 1:
            expanded.append(item)
        else:
            split_count += 1
            # 元の時間範囲を分割
            total_frames = item['endFrame'] - item['startFrame']
            frames_per_part = max(MIN_DURATION_FRAMES, total_frames // len(parts))

            for i, part in enumerate(parts):
                new_item = {
                    'text': part,
                    'startFrame': item['startFrame'] + i * frames_per_part,
                    'endFrame': item['startFrame'] + (i + 1) * frames_per_part,
                    'style': determine_style(part),
                    'highlight': extract_highlights(part),
                    'animation': 'fadeOnly'
                }
                expanded.append(new_item)

    print(f"  分割した字幕: {split_count}件")
    print(f"  分割後セグメント数: {len(expanded)}")

    # 2. 最小表示時間を確保
    print("\n[2/4] 最小表示時間を確保...")
    short_fixed = 0

    for item in expanded:
        duration = item['endFrame'] - item['startFrame']
        if duration < MIN_DURATION_FRAMES:
            item['endFrame'] = item['startFrame'] + MIN_DURATION_FRAMES
            short_fixed += 1

    print(f"  延長した字幕: {short_fixed}件")

    # 3. 時間順にソートして重複を解消
    print("\n[3/4] 重複を解消...")
    expanded.sort(key=lambda x: x['startFrame'])

    overlap_fixed = 0
    for i in range(1, len(expanded)):
        prev = expanded[i - 1]
        curr = expanded[i]

        # 前の字幕が現在の字幕と重なっている場合
        if prev['endFrame'] >= curr['startFrame']:
            # 前の字幕を短くする（最小表示時間は確保）
            new_end = curr['startFrame'] - MIN_GAP_FRAMES
            if new_end - prev['startFrame'] >= MIN_DURATION_FRAMES:
                prev['endFrame'] = new_end
            else:
                # 最小表示時間を確保できない場合、現在の字幕を後ろにずらす
                curr['startFrame'] = prev['endFrame'] + MIN_GAP_FRAMES
                curr['endFrame'] = curr['startFrame'] + MIN_DURATION_FRAMES
            overlap_fixed += 1

    print(f"  重複解消: {overlap_fixed}件")

    # 4. 隙間を確保
    print("\n[4/4] 字幕間の隙間を確保...")
    gap_fixed = 0

    for i in range(1, len(expanded)):
        prev = expanded[i - 1]
        curr = expanded[i]

        gap = curr['startFrame'] - prev['endFrame']
        if gap < MIN_GAP_FRAMES:
            # 前の字幕の終了を早める
            prev['endFrame'] = curr['startFrame'] - MIN_GAP_FRAMES
            if prev['endFrame'] - prev['startFrame'] < MIN_DURATION_FRAMES:
                prev['endFrame'] = prev['startFrame'] + MIN_DURATION_FRAMES
            gap_fixed += 1

    print(f"  隙間調整: {gap_fixed}件")

    # ID振り直し
    for i, item in enumerate(expanded):
        item['id'] = str(i + 1)

    # 統計
    print("\n" + "=" * 60)
    print("修正後の統計:")
    durations = [(item['endFrame'] - item['startFrame']) / FPS for item in expanded]
    print(f"  セグメント数: {len(expanded)}")
    print(f"  平均表示時間: {sum(durations)/len(durations):.2f}秒")
    print(f"  最短表示時間: {min(durations):.2f}秒")
    print(f"  最長表示時間: {max(durations):.2f}秒")

    # 短すぎる字幕の確認
    short_count = sum(1 for d in durations if d < 0.5)
    print(f"  0.5秒未満の字幕: {short_count}件")

    # 長すぎる字幕の確認
    long_count = sum(1 for item in expanded if len(item['text']) > MAX_CHARS)
    print(f"  {MAX_CHARS}文字以上の字幕: {long_count}件")

    # 隙間の確認
    gaps = [expanded[i]['startFrame'] - expanded[i-1]['endFrame'] for i in range(1, len(expanded))]
    tight_gaps = sum(1 for g in gaps if g < MIN_GAP_FRAMES)
    print(f"  隙間{MIN_GAP_FRAMES}フレーム未満: {tight_gaps}件")

    # 保存
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(expanded, f, ensure_ascii=False, indent=2)

    print(f"\n出力: {OUTPUT_PATH}")

    # 最初の20件を表示
    print("\n最初の20セグメント:")
    for item in expanded[:20]:
        d = (item['endFrame'] - item['startFrame']) / FPS
        text = item['text'][:25] + "..." if len(item['text']) > 25 else item['text']
        print(f"  {item['id']:>3}: {item['startFrame']:>5}f - {item['endFrame']:>5}f ({d:.2f}s) \"{text}\"")


if __name__ == '__main__':
    main()
