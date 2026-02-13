#!/usr/bin/env python3
"""
精密ワードアライメント版

Whisperの5135ワードのタイムスタンプを連続的なタイムラインとして使用し、
台本625行を文字数比率でマッピングする。

アプローチ:
1. 全ワードを時間順に並べた連続タイムラインを構築
2. 台本の各行の開始・終了位置を文字数累積比率で計算
3. その位置に対応するワードのタイムスタンプを使用
"""

import json
import re
from pathlib import Path

FPS = 30
BASE_DIR = Path('/Applications/project-C')
SCRIPT_PATH = BASE_DIR / 'public' / 'script.txt'
WHISPER_PATH = BASE_DIR / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_TS_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitleData.ts'
OUTPUT_JSON_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitles.json'


def load_all_words():
    """全ワードを時間順で読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                word_text = w.get('word', '').strip()
                if word_text:
                    words.append({
                        'word': word_text,
                        'start': w['start'],
                        'end': w['end']
                    })
    return words


def parse_script():
    """台本を行単位でパース"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


def normalize(text):
    """文字数計算用に正規化（記号を除去）"""
    text = re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)
    return text


def determine_style(text):
    """スタイル判定"""
    if text.startswith('【') and '】' in text:
        return 'gold'

    warning = ['損', '怖い', '難しい', '厳しい', '削られ', '折れ', '失敗',
               '消耗', '地獄', '詰み', '埋もれ', '切られ', '重い', '弱']
    for w in warning:
        if w in text:
            return 'blue'

    positive = ['強い', '稼げる', 'おすすめ', '最強', '伸び', '早い',
                '簡単', '青天井', '再現性', '資産', 'メリット']
    for w in positive:
        if w in text:
            return 'gold'

    return 'normal'


def extract_highlights(text):
    """ハイライト抽出"""
    hl = []
    nums = re.findall(r'\d+[万円個本件日秒分%]?', text)
    hl.extend(nums)
    for kw in ['副業', 'AI', 'おすすめ']:
        if kw in text and kw not in hl:
            hl.append(kw)
    return hl[:3]


def generate_subtitles():
    """メイン処理"""
    print("=" * 60)
    print("精密ワードアライメント版")
    print("=" * 60)

    # データ読み込み
    print("\n[1/4] データ読み込み...")
    words = load_all_words()
    script_lines = parse_script()
    print(f"  - Whisperワード数: {len(words)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # ワードの累積文字数を計算
    print("\n[2/4] ワードタイムライン構築...")
    word_char_positions = []  # 各ワードの開始文字位置
    cumulative_chars = 0

    for w in words:
        word_char_positions.append(cumulative_chars)
        cumulative_chars += len(normalize(w['word']))

    total_word_chars = cumulative_chars
    print(f"  - Whisper総文字数: {total_word_chars}")

    # 台本の累積文字数を計算
    script_char_positions = []  # 各行の開始文字位置
    cumulative_chars = 0

    for line in script_lines:
        script_char_positions.append(cumulative_chars)
        cumulative_chars += len(normalize(line))

    total_script_chars = cumulative_chars
    print(f"  - 台本総文字数: {total_script_chars}")

    # 文字数比率を計算
    char_ratio = total_word_chars / total_script_chars if total_script_chars > 0 else 1
    print(f"  - 文字数比率 (Whisper/台本): {char_ratio:.3f}")

    # 台本行をワードタイムラインにマッピング
    print("\n[3/4] 台本行をワードタイムスタンプにマッピング...")
    subtitles = []

    def find_word_at_position(target_char_pos):
        """指定文字位置に最も近いワードを見つける"""
        # 二分探索
        left, right = 0, len(word_char_positions) - 1
        while left < right:
            mid = (left + right + 1) // 2
            if word_char_positions[mid] <= target_char_pos:
                left = mid
            else:
                right = mid - 1
        return max(0, min(left, len(words) - 1))

    for i, line in enumerate(script_lines):
        # 台本行の開始・終了文字位置
        line_start_char = script_char_positions[i]
        line_end_char = line_start_char + len(normalize(line))

        # Whisperタイムライン上の対応位置に変換
        word_start_char = int(line_start_char * char_ratio)
        word_end_char = int(line_end_char * char_ratio)

        # 対応するワードを見つける
        start_word_idx = find_word_at_position(word_start_char)
        end_word_idx = find_word_at_position(word_end_char)

        # タイミングを取得
        start_time = words[start_word_idx]['start']
        end_time = words[end_word_idx]['end']

        # 最小表示時間を確保（0.3秒）
        if end_time - start_time < 0.3:
            end_time = start_time + 0.3

        subtitles.append({
            'id': f's{i + 1}',
            'text': line,
            'start': start_time,
            'end': end_time,
            'startFrame': round(start_time * FPS),
            'endFrame': round(end_time * FPS),
            'style': determine_style(line),
            'highlight': extract_highlights(line),
        })

        if (i + 1) % 100 == 0:
            print(f"  - {i + 1}/{len(script_lines)} 行処理完了")

    print(f"  - 生成字幕数: {len(subtitles)}")

    # タイミング調整（重複解消）
    print("\n[4/4] タイミング調整...")
    adjusted = 0
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        # 重複解消：前の字幕の終了を現在の開始に合わせる
        if prev['endFrame'] > curr['startFrame']:
            prev['endFrame'] = curr['startFrame']
            prev['end'] = prev['endFrame'] / FPS
            adjusted += 1

        # 最小表示時間確保（9フレーム = 0.3秒）
        if curr['endFrame'] - curr['startFrame'] < 9:
            curr['endFrame'] = curr['startFrame'] + 9
            curr['end'] = curr['endFrame'] / FPS

    print(f"  - 重複調整: {adjusted}件")

    # 統計
    style_counts = {}
    for sub in subtitles:
        style_counts[sub['style']] = style_counts.get(sub['style'], 0) + 1
    print("  スタイル分布:")
    for style, count in sorted(style_counts.items()):
        print(f"    - {style}: {count} ({count/len(subtitles)*100:.1f}%)")

    # 出力
    print("\n[5/5] ファイル出力...")

    # TypeScript
    ts_lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 精密ワードアライメント版",
        f"// 自動生成: {len(subtitles)}セグメント",
        "",
        "export const subtitleData: SubtitleSegment[] = [",
    ]

    for sub in subtitles:
        hl = json.dumps(sub['highlight'], ensure_ascii=False)
        text_esc = sub['text'].replace('"', '\\"')
        ts_lines.append(f"  {{")
        ts_lines.append(f'    id: \'{sub["id"]}\',')
        ts_lines.append(f'    text: "{text_esc}",')
        ts_lines.append(f'    startFrame: {sub["startFrame"]},')
        ts_lines.append(f'    endFrame: {sub["endFrame"]},')
        ts_lines.append(f'    style: "{sub["style"]}",')
        ts_lines.append(f'    highlight: {hl},')
        ts_lines.append(f"  }},")

    ts_lines.append("];")
    ts_lines.append("")

    with open(OUTPUT_TS_PATH, 'w', encoding='utf-8') as f:
        f.write("\n".join(ts_lines))
    print(f"  - {OUTPUT_TS_PATH}")

    # JSON
    json_data = [{
        'id': sub['id'],
        'text': sub['text'],
        'startFrame': sub['startFrame'],
        'endFrame': sub['endFrame'],
        'style': sub['style'],
        'highlight': sub['highlight'],
        'animation': 'fadeOnly'
    } for sub in subtitles]

    with open(OUTPUT_JSON_PATH, 'w', encoding='utf-8') as f:
        json.dump(json_data, f, ensure_ascii=False, indent=2)
    print(f"  - {OUTPUT_JSON_PATH}")

    # 完了
    final_time = subtitles[-1]['end'] if subtitles else 0
    print("\n" + "=" * 60)
    print("完了!")
    print("=" * 60)
    print(f"  - 生成セグメント数: {len(subtitles)}")
    print(f"  - 最終フレーム: {subtitles[-1]['endFrame']}")
    print(f"  - 総時間: {final_time:.1f}秒 ({final_time/60:.1f}分)")

    # 最初の15セグメントを表示
    print("\n最初の15セグメント:")
    for sub in subtitles[:15]:
        text_preview = sub['text'][:25] + "..." if len(sub['text']) > 25 else sub['text']
        print(f"  {sub['id']}: {sub['start']:.2f}s-{sub['end']:.2f}s \"{text_preview}\"")

    # 確認用：最初の5行のワード対応を表示
    print("\n確認用：最初の5行のワード対応:")
    for i in range(min(5, len(subtitles))):
        sub = subtitles[i]
        line_start_char = script_char_positions[i]
        line_end_char = line_start_char + len(normalize(script_lines[i]))
        word_start_char = int(line_start_char * char_ratio)
        word_end_char = int(line_end_char * char_ratio)
        start_word_idx = find_word_at_position(word_start_char)
        end_word_idx = find_word_at_position(word_end_char)

        print(f"  {sub['id']}: 台本文字{line_start_char}-{line_end_char} → "
              f"ワード{start_word_idx}-{end_word_idx} "
              f"(\"{words[start_word_idx]['word']}\"...\"{words[end_word_idx]['word']}\")")


if __name__ == '__main__':
    generate_subtitles()
