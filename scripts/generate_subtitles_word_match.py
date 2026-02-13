#!/usr/bin/env python3
"""
ワードタイムスタンプ + 冒頭5文字照合版

アプローチ:
1. Whisperワードを連結して発話テキストを構築
2. 台本の各行の冒頭5文字で照合位置を特定
3. その位置のワードタイムスタンプを使用
4. 台本テキストを表示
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


def normalize(text):
    """照合用に正規化"""
    # Whisperの誤認識を補正（台本→Whisper方向）
    corrections = {
        '服業': '副業',
        'オススメ': 'おすすめ',
        '集入': '収入',
        '工座': '口座',
        '戦': '選',
        '総': 'そう',
        'ススメ': 'すすめ',
        # 追加の補正
        'とさ': 'と損',  # 「知らないとさ」→「知らないと損」
        'ティアリスト': 'ティア表',  # 逆方向も
        'ティア表': 'ティアリスト',  # Whisper側に合わせる
        '完全保存版': '',  # 発話されていない
    }
    for wrong, correct in corrections.items():
        text = text.replace(wrong, correct)

    # 記号を除去
    text = re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)
    return text.lower()


def normalize_script(text):
    """台本テキストをWhisper形式に近づける"""
    # 台本特有の表現をWhisper認識形式に変換
    conversions = {
        '知らないと損': '知らないとさ',
        'ティア表': 'ティアリスト',
        '副業': '服業',  # Whisperは「服業」と認識
        'おすすめ': 'オススメ',
        '収入': '集入',
        '口座': '工座',
    }
    result = text
    for script_form, whisper_form in conversions.items():
        result = result.replace(script_form, whisper_form)

    # 記号を除去
    result = re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', result)
    return result.lower()


def normalize_whisper_word(text):
    """Whisperワードから記号のみ除去（誤認識はそのまま）"""
    text = re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)
    return text.lower()


def build_word_timeline(words):
    """
    ワードを連結してタイムライン構築
    Whisperテキストはそのまま保持（誤認識含む）

    Returns:
        full_text: Whisperワードの連結テキスト（記号のみ除去）
        char_to_word: 各文字位置→ワードインデックス
        word_char_start: 各ワードの開始文字位置
    """
    full_text = ''
    char_to_word = []
    word_char_start = []

    for i, w in enumerate(words):
        # Whisperテキストは誤認識を含むがそのまま使用
        word_text = normalize_whisper_word(w['word'])
        word_char_start.append(len(full_text))
        for _ in word_text:
            char_to_word.append(i)
        full_text += word_text

    return full_text, char_to_word, word_char_start


def find_line_position(line, full_text, search_start=0, prefix_len=3):
    """
    台本行の冒頭文字で位置を検索

    Returns: (開始位置, 終了位置) or None
    """
    # 台本をWhisper形式に変換して検索
    line_whisper = normalize_script(line)
    if not line_whisper:
        return None

    # 冒頭3文字（または行全体が短い場合はその長さ）
    prefix = line_whisper[:min(prefix_len, len(line_whisper))]
    if len(prefix) < 2:
        return None

    # 検索範囲を制限（前方3000文字）
    search_end = min(search_start + 3000, len(full_text))
    search_area = full_text[search_start:search_end]

    # 冒頭文字で検索
    pos = search_area.find(prefix)
    if pos != -1:
        abs_start = search_start + pos
        abs_end = abs_start + len(line_whisper)
        return (abs_start, min(abs_end, len(full_text) - 1))

    # 見つからない場合、より短いプレフィックスで再試行
    if prefix_len > 2:
        shorter_prefix = line_whisper[:2]
        pos = search_area.find(shorter_prefix)
        if pos != -1:
            abs_start = search_start + pos
            abs_end = abs_start + len(line_whisper)
            return (abs_start, min(abs_end, len(full_text) - 1))

    return None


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
    print("ワードタイムスタンプ + 冒頭5文字照合版")
    print("=" * 60)

    # データ読み込み
    print("\n[1/5] データ読み込み...")
    words = load_whisper_words()
    script_lines = parse_script()
    print(f"  - Whisperワード数: {len(words)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # ワードタイムライン構築
    print("\n[2/5] ワードタイムライン構築...")
    full_text, char_to_word, word_char_start = build_word_timeline(words)
    print(f"  - 連結テキスト長: {len(full_text)}文字")

    # 台本行をワードタイムスタンプにマッピング
    print("\n[3/5] 冒頭5文字照合でマッピング...")
    subtitles = []
    search_pos = 0
    matched_count = 0
    last_valid_end = words[0]['start'] if words else 0

    for i, line in enumerate(script_lines):
        # 冒頭文字で位置を検索
        position = find_line_position(line, full_text, search_pos)

        if position:
            start_char, end_char = position
            start_word_idx = char_to_word[start_char] if start_char < len(char_to_word) else len(words) - 1
            end_word_idx = char_to_word[end_char] if end_char < len(char_to_word) else len(words) - 1

            start_time = words[start_word_idx]['start']
            end_time = words[end_word_idx]['end']

            # 検索位置を更新
            search_pos = end_char + 1
            matched_count += 1
            last_valid_end = end_time
        else:
            # マッチしない場合（タイトル行など）、前の字幕の直後に配置
            duration = max(len(line) * 0.08, 0.5)
            start_time = last_valid_end
            end_time = start_time + duration
            last_valid_end = end_time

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
        })

        if (i + 1) % 100 == 0:
            print(f"  - {i + 1}/{len(script_lines)} 行処理完了")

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

        # 最小表示時間確保（9フレーム）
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
        "// ワードタイムスタンプ + 冒頭5文字照合版",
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
        text_preview = sub['text'][:30] + "..." if len(sub['text']) > 30 else sub['text']
        matched = "✓" if sub['start'] != sub['end'] - 0.5 else "×"
        print(f"  {sub['id']}: {sub['start']:.2f}s-{sub['end']:.2f}s {matched} \"{text_preview}\"")


if __name__ == '__main__':
    generate_subtitles()
