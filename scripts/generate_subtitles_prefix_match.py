#!/usr/bin/env python3
"""
語頭5文字照合版（改良版）

アプローチ:
1. Whisperワードと台本を共通形式に正規化
2. 台本の各行の語頭で照合位置を特定
3. その位置のワードタイムスタンプを使用
4. 照合失敗時は前の字幕の直後に配置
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


def load_whisper_words():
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


def to_common_form(text):
    """
    Whisperと台本を共通形式に正規化
    両方を同じ形式に変換することで照合可能にする
    """
    # カタカナ→ひらがな
    text = text.translate(str.maketrans(
        'アイウエオカキクケコサシスセソタチツテトナニヌネノハヒフヘホマミムメモヤユヨラリルレロワヲンァィゥェォッャュョ',
        'あいうえおかきくけこさしすせそたちつてとなにぬねのはひふへほまみむめもやゆよらりるれろわをんぁぃぅぇぉっゃゅょ'
    ))

    # Whisper誤認識を共通形式に
    replacements = [
        ('服業', '副業'),
        ('集入', '収入'),
        ('工座', '口座'),
        ('戦', '選'),
        # ひらがな化後の対応
        ('おすすめ', 'おすすめ'),  # そのまま
        ('てぃあ表', 'てぃありすと'),
        ('てぃありすと', 'てぃありすと'),  # 統一
        ('ティア表', 'てぃありすと'),
        ('ティアリスト', 'てぃありすと'),
    ]
    for old, new in replacements:
        text = text.replace(old, new)

    # 記号・空白を除去
    text = re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)

    return text.lower()


def build_word_timeline(words):
    """
    ワードを連結してタイムライン構築

    Returns:
        full_text: 正規化された連結テキスト
        char_to_word: 各文字位置→ワードインデックス
    """
    full_text = ''
    char_to_word = []

    for i, w in enumerate(words):
        word_norm = to_common_form(w['word'])
        for _ in word_norm:
            char_to_word.append(i)
        full_text += word_norm

    return full_text, char_to_word


def find_line_in_timeline(line, full_text, char_to_word, words, search_start=0):
    """
    台本行の語頭で位置を検索

    Returns: (start_time, end_time, new_search_pos) or (None, None, search_start)
    """
    line_norm = to_common_form(line)
    if not line_norm or len(line_norm) < 2:
        return None, None, search_start

    # 検索範囲（前方のみ、最大2000文字）
    search_end = min(search_start + 2000, len(full_text))
    search_area = full_text[search_start:search_end]

    # 5文字、4文字、3文字の順で試行
    for prefix_len in [5, 4, 3]:
        if len(line_norm) < prefix_len:
            continue
        prefix = line_norm[:prefix_len]
        pos = search_area.find(prefix)
        if pos != -1:
            abs_start = search_start + pos
            abs_end = min(abs_start + len(line_norm), len(char_to_word) - 1)

            start_word_idx = char_to_word[abs_start]
            end_word_idx = char_to_word[abs_end] if abs_end < len(char_to_word) else char_to_word[-1]

            start_time = words[start_word_idx]['start']
            end_time = words[end_word_idx]['end']

            # 次の検索位置を更新（この行の終了位置から）
            new_search_pos = abs_end + 1

            return start_time, end_time, new_search_pos

    return None, None, search_start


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
    print("語頭5文字照合版（改良版）")
    print("=" * 60)

    # データ読み込み
    print("\n[1/5] データ読み込み...")
    words = load_whisper_words()
    script_lines = parse_script()
    print(f"  - Whisperワード数: {len(words)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # ワードタイムライン構築
    print("\n[2/5] ワードタイムライン構築...")
    full_text, char_to_word = build_word_timeline(words)
    print(f"  - 連結テキスト長: {len(full_text)}文字")
    print(f"  - 先頭100文字: {full_text[:100]}")

    # 台本行をワードタイムスタンプにマッピング
    print("\n[3/5] 語頭照合でマッピング...")
    subtitles = []
    search_pos = 0
    matched_count = 0
    last_end_time = words[0]['start'] if words else 0

    for i, line in enumerate(script_lines):
        start_time, end_time, new_search_pos = find_line_in_timeline(
            line, full_text, char_to_word, words, search_pos
        )

        if start_time is not None:
            # マッチ成功
            search_pos = new_search_pos
            matched_count += 1
            last_end_time = end_time
        else:
            # マッチ失敗：前の字幕の直後に配置
            duration = max(len(line) * 0.08, 0.5)
            start_time = last_end_time
            end_time = start_time + duration
            last_end_time = end_time

        # 最小表示時間確保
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
            'matched': start_time is not None
        })

        if (i + 1) % 100 == 0:
            print(f"  - {i + 1}/{len(script_lines)} 行処理完了 (マッチ: {matched_count})")

    match_rate = matched_count / len(script_lines) * 100
    print(f"  - マッチ成功: {matched_count}/{len(script_lines)} ({match_rate:.1f}%)")

    # タイミング調整
    print("\n[4/5] タイミング調整...")
    adjusted = 0
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        # 重複解消
        if prev['endFrame'] > curr['startFrame']:
            prev['endFrame'] = curr['startFrame']
            prev['end'] = prev['endFrame'] / FPS
            adjusted += 1

        # 最小表示時間確保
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
        "// 語頭5文字照合版（改良版）",
        f"// 自動生成: {len(subtitles)}セグメント",
        f"// マッチ率: {match_rate:.1f}%",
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
    print(f"  - マッチ率: {match_rate:.1f}%")
    print(f"  - 最終フレーム: {subtitles[-1]['endFrame']}")
    print(f"  - 総時間: {final_time:.1f}秒 ({final_time/60:.1f}分)")

    # 最初の20セグメントを表示
    print("\n最初の20セグメント:")
    for sub in subtitles[:20]:
        text_preview = sub['text'][:25] + "..." if len(sub['text']) > 25 else sub['text']
        mark = "✓" if sub.get('matched') else "✗"
        print(f"  {sub['id']}: {sub['start']:.2f}s-{sub['end']:.2f}s {mark} \"{text_preview}\"")


if __name__ == '__main__':
    generate_subtitles()
