#!/usr/bin/env python3
"""
字幕の色を品質基準に合わせて調整する

赤 (red): 危険、重要、注意、警告 (15-20%)
青 (blue): 失敗、避けたい未来、ネガティブ体験 (15-20%)
金 (gold): 得たい未来、メリット、ベネフィット (10-15%)
白 (normal): 基本テロップ (50-60%)
"""

import re
from pathlib import Path


def determine_color_style(text):
    """テキスト内容から適切な色を判定"""

    # 赤: 危険、重要、注意、警告
    red_keywords = [
        '大損', 'やってはいけ', '地獄', '危険', '地雷', '最悪', '怖い', '撃沈',
        '溶ける', '消え', '炎上', 'マジで', 'いきなり結論', '当てはま',
        '知らないと', '失敗しただけ', '適当な発言', '惑わされ',
        'とりあえず煽る', 'とりあえず夢を見せる', 'とりあえず再生',
        '党の本人', '売れてない', '検証してない', 'あるあるです'
    ]

    # 青: 失敗、避けたい未来、ネガティブ体験
    blue_keywords = [
        '疲労感', '夜更かし', '休日も削る', '気まず', '収入はゼロ', 'メンタルにきます',
        '頑張ったのに稼げず', '時間もお金も溶ける', '自分には無理', '才能がない',
        '簡単そうに見える', '放置OKに見える', '誰でもできそうに見える',
        '学んだ気になって', '寝落ちして', '前に進んでいない',
        '何をすればいいのか不明', '簡単そう', '放置で稼げそう'
    ]

    # 金: 得たい未来、メリット、ベネフィット
    gold_keywords = [
        'この動画を見終わったら', '惑わされなくなります', '見分け方をインストール',
        'あなたの時間を守る', '分かります', '回答していきます'
    ]

    # 赤チェック
    for keyword in red_keywords:
        if keyword in text:
            return 'red'

    # 青チェック
    for keyword in blue_keywords:
        if keyword in text:
            return 'blue'

    # 金チェック
    for keyword in gold_keywords:
        if keyword in text:
            return 'gold'

    # デフォルトは白
    return 'normal'


def update_subtitle_colors(ts_path):
    """subtitleData.tsの色を調整"""
    with open(ts_path, 'r', encoding='utf-8') as f:
        content = f.read()

    # 各セグメントのstyleを置き換え
    lines = content.split('\n')
    new_lines = []
    current_text = ''

    for line in lines:
        # テキスト行を検出
        if 'text:' in line:
            match = re.search(r'text: "(.+)"', line)
            if match:
                current_text = match.group(1)

        # style行を置き換え
        if 'style:' in line and current_text:
            new_style = determine_color_style(current_text)
            line = f'    style: "{new_style}",'

        new_lines.append(line)

    return '\n'.join(new_lines)


def main():
    ts_path = Path('/Applications/seminarbefore/src/Subtitles/subtitleData.ts')

    print("字幕の色を調整しています...")
    new_content = update_subtitle_colors(ts_path)

    with open(ts_path, 'w', encoding='utf-8') as f:
        f.write(new_content)

    print(f"色調整完了: {ts_path}")

    # 色の分布を確認
    red_count = new_content.count('style: "red"')
    blue_count = new_content.count('style: "blue"')
    gold_count = new_content.count('style: "gold"')
    normal_count = new_content.count('style: "normal"')
    total = red_count + blue_count + gold_count + normal_count

    print("\n色の分布:")
    print(f"  赤 (red):    {red_count:2d} / {total} ({red_count/total*100:.1f}%)")
    print(f"  青 (blue):   {blue_count:2d} / {total} ({blue_count/total*100:.1f}%)")
    print(f"  金 (gold):   {gold_count:2d} / {total} ({gold_count/total*100:.1f}%)")
    print(f"  白 (normal): {normal_count:2d} / {total} ({normal_count/total*100:.1f}%)")


if __name__ == '__main__':
    main()
