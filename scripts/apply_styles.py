#!/usr/bin/env python3
"""
Apply subtitle styles to subtitleData.ts based on content rules.
Also fixes id fields from number to string.
"""

import re
import sys

INPUT_FILE = "/Applications/Youtube/31/src/Subtitles/subtitleData.ts"

def determine_style(text: str) -> str:
    """Determine the style for a subtitle based on its text content."""

    # ===================== RED =====================
    # Direct keyword matches for red
    red_keywords = [
        '驚き屋', '注意', 'NG', 'ダメ', 'だめ', '崩壊', '稼げない',
        '売れない', '売れません', '失敗', 'やばい', '危険', 'リスク',
        '違反', 'パクリ', '丸パクリ', '永遠に出せない', '出力をそのまま',
        '詐欺', '闇', 'バレ', '炎上', '禁止', 'アウト',
        '時給が崩壊', '納品するのはNG',
    ]
    for kw in red_keywords:
        if kw in text:
            return 'red'

    # Hype-style text in brackets (驚き屋 examples)
    if re.search(r'「このAI', text):
        return 'red'
    if re.search(r'「こんな画像', text):
        return 'red'
    if re.search(r'「革命', text):
        return 'red'
    if text == '「すごい」' or re.search(r'「すごい」', text):
        return 'red'

    # Negative outcomes
    red_phrases = [
        '収益は1円も増えてない', '満足して終わる', '驚かせて終わり',
        '登録して満足', 'よくある失敗', '落ちた', '落ちる',
    ]
    for phrase in red_phrases:
        if phrase in text:
            return 'red'

    # ===================== BLUE =====================
    # Direct keyword matches for blue
    blue_keywords = [
        'うんざり', '思いますよね', 'ですよね', 'なりますよね',
        '思いません', '悩み', '不安', '大丈夫', 'あなたが悪い',
        '落ちてないだけ',
    ]
    for kw in blue_keywords:
        if kw in text:
            return 'blue'

    # Viewer-perspective questions with ?
    blue_question_keywords = [
        'で結局', 'どうやって', '具体的に', 'ここが知りたい',
        '少ない', 'いくら稼げる',
    ]
    for kw in blue_question_keywords:
        if kw in text:
            return 'blue'

    # Text in brackets with ? representing viewer confusion/desire
    if re.search(r'「[^」]*？[^」]*」', text):
        return 'blue'

    # ===================== GOLD =====================
    # Section headers with 【】
    if re.search(r'【.*】', text):
        return 'gold'

    # Earnings-related
    gold_earnings = ['万円', '月収', '副収入', '売上', '稼い', '時給']
    for kw in gold_earnings:
        if kw in text:
            return 'gold'

    # Key points / advice
    gold_advice = [
        'ポイントは', '大事', '重要', 'コツ', 'おすすめ',
        '始めやすい', '始められ',
    ]
    for kw in gold_advice:
        if kw in text:
            return 'gold'

    # Success
    gold_success = ['売れるように', '伸びた', '安定して', '稼げる']
    for kw in gold_success:
        if kw in text:
            return 'gold'

    # ===================== NORMAL =====================
    return 'normal'


def get_animation(style: str) -> str:
    """Get animation based on style."""
    if style == 'blue':
        return 'slideIn'
    return 'fadeOnly'


def main():
    with open(INPUT_FILE, 'r', encoding='utf-8') as f:
        content = f.read()

    # Parse each entry block
    # Pattern to match each subtitle entry
    entry_pattern = re.compile(
        r'\{\s*'
        r'id:\s*(\d+),\s*'
        r'text:\s*"((?:[^"\\]|\\.)*)"\s*,\s*'
        r'startFrame:\s*(\d+),\s*'
        r'endFrame:\s*(\d+),\s*'
        r"style:\s*'(\w+)'\s*as\s*const,\s*"
        r'highlight:\s*\[(.*?)\],\s*'
        r"animation:\s*'(\w+)'\s*as\s*const,\s*"
        r'\}',
        re.DOTALL
    )

    counts = {'normal': 0, 'red': 0, 'blue': 0, 'gold': 0}
    changes = []

    def replace_entry(match):
        id_num = match.group(1)
        text = match.group(2)
        start_frame = match.group(3)
        end_frame = match.group(4)
        old_style = match.group(5)
        highlight = match.group(6)
        old_animation = match.group(7)

        new_style = determine_style(text)
        new_animation = get_animation(new_style)
        counts[new_style] = counts.get(new_style, 0) + 1

        if new_style != old_style:
            changes.append((id_num, text[:40], old_style, new_style))

        highlight_str = f'[{highlight}]' if highlight.strip() else '[]'

        return (
            f'{{\n'
            f"    id: '{id_num}',\n"
            f'    text: "{text}",\n'
            f'    startFrame: {start_frame},\n'
            f'    endFrame: {end_frame},\n'
            f"    style: '{new_style}' as const,\n"
            f'    highlight: {highlight_str},\n'
            f"    animation: '{new_animation}' as const,\n"
            f'  }}'
        )

    new_content = entry_pattern.sub(replace_entry, content)

    with open(INPUT_FILE, 'w', encoding='utf-8') as f:
        f.write(new_content)

    total = sum(counts.values())
    print(f"\n=== Style Application Results ===")
    print(f"Total entries processed: {total}")
    print(f"  normal: {counts.get('normal', 0)}")
    print(f"  red:    {counts.get('red', 0)}")
    print(f"  blue:   {counts.get('blue', 0)}")
    print(f"  gold:   {counts.get('gold', 0)}")
    print()

    if changes:
        print(f"=== Style Changes (from normal) ===")
        for id_num, text_preview, old, new in changes:
            print(f"  id {id_num:>4}: {old:>6} -> {new:<6} | {text_preview}")
    else:
        print("No style changes were made.")

    print(f"\n=== Animation Summary ===")
    print(f"  slideIn (blue):  {counts.get('blue', 0)}")
    print(f"  fadeOnly (rest): {counts.get('normal', 0) + counts.get('red', 0) + counts.get('gold', 0)}")
    print()

    # Verify id fix
    with open(INPUT_FILE, 'r', encoding='utf-8') as f:
        verify_content = f.read()
    old_id_count = len(re.findall(r"id:\s*\d+,", verify_content))
    new_id_count = len(re.findall(r"id:\s*'\d+',", verify_content))
    print(f"=== ID Fix Verification ===")
    print(f"  Remaining numeric ids: {old_id_count}")
    print(f"  String ids: {new_id_count}")


if __name__ == '__main__':
    main()
