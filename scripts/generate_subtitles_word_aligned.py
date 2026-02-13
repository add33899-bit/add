#!/usr/bin/env python3
"""
ワードタイムスタンプ完全一致版

Whisperのワードタイムスタンプを使って、台本の各行を
実際の発話タイミングに正確に配置する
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
    """Whisperからワードタイムスタンプを抽出"""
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
    """検索用に正規化（ひらがな・カタカナ・漢字のみ残す）"""
    # 記号と空白を除去
    text = re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)
    # 数字を統一
    text = text.translate(str.maketrans('０１２３４５６７８９', '0123456789'))
    return text.lower()


def build_word_index(words):
    """
    ワードの文字位置インデックスを構築
    戻り値: (正規化連結テキスト, 各文字位置→ワードインデックスのマップ)
    """
    full_text = ''
    char_positions = []  # 各文字がどのワードに属するか

    for i, w in enumerate(words):
        word_norm = normalize(w['word'])
        for char in word_norm:
            char_positions.append(i)
            full_text += char

    return full_text, char_positions


def find_line_in_text(line, full_text, char_positions, words, search_start=0):
    """
    台本の1行がWhisperテキストのどこにあるかを探し、タイミングを返す
    """
    line_norm = normalize(line)
    if not line_norm or len(line_norm) < 2:
        return None, search_start

    # 検索範囲を制限（現在位置から前方3000文字）
    search_end = min(search_start + 3000, len(full_text))
    search_text = full_text[search_start:search_end]

    # 完全一致を探す
    pos = search_text.find(line_norm)
    if pos != -1:
        abs_pos = search_start + pos
        end_pos = abs_pos + len(line_norm) - 1

        if abs_pos < len(char_positions) and end_pos < len(char_positions):
            start_word_idx = char_positions[abs_pos]
            end_word_idx = char_positions[end_pos]

            return {
                'start': words[start_word_idx]['start'],
                'end': words[end_word_idx]['end'],
                'matched': True
            }, end_pos + 1

    # 部分一致を試す（先頭の文字で検索）
    prefix_len = min(5, len(line_norm))
    prefix = line_norm[:prefix_len]

    pos = search_text.find(prefix)
    if pos != -1:
        abs_pos = search_start + pos
        # 行の長さ分のワードを取得
        end_pos = min(abs_pos + len(line_norm), len(char_positions) - 1)

        if abs_pos < len(char_positions):
            start_word_idx = char_positions[abs_pos]
            end_word_idx = char_positions[end_pos] if end_pos < len(char_positions) else char_positions[-1]

            return {
                'start': words[start_word_idx]['start'],
                'end': words[end_word_idx]['end'],
                'matched': True
            }, end_pos + 1

    return None, search_start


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
    print("ワードタイムスタンプ完全一致版")
    print("=" * 60)

    # データ読み込み
    print("\n[1/5] データ読み込み...")
    words = load_whisper_words()
    script_lines = parse_script()
    print(f"  - Whisperワード数: {len(words)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # ワードインデックス構築
    print("\n[2/5] ワードインデックス構築...")
    full_text, char_positions = build_word_index(words)
    print(f"  - 連結テキスト長: {len(full_text)}文字")

    # 台本行をマッピング
    print("\n[3/5] 台本行をワードタイムスタンプにマッピング...")
    subtitles = []
    search_pos = 0
    matched_count = 0
    last_valid_time = 0

    for i, line in enumerate(script_lines):
        timing, new_pos = find_line_in_text(line, full_text, char_positions, words, search_pos)

        if timing:
            start = timing['start']
            end = timing['end']
            search_pos = new_pos
            matched_count += 1
            last_valid_time = end
        else:
            # マッチしない場合、前の字幕の直後に配置
            # 推定表示時間: 文字数 * 0.08秒（最低0.5秒）
            duration = max(len(line) * 0.08, 0.5)
            start = last_valid_time
            end = start + duration
            last_valid_time = end

        subtitles.append({
            'id': f's{i + 1}',
            'text': line,
            'start': start,
            'end': end,
            'startFrame': round(start * FPS),
            'endFrame': round(end * FPS),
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
            # 前の字幕の終了を現在の開始に合わせる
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
        "// ワードタイムスタンプ完全一致版",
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

    # 最初の10セグメントを表示
    print("\n最初の10セグメント:")
    for sub in subtitles[:10]:
        print(f"  {sub['id']}: {sub['start']:.2f}s-{sub['end']:.2f}s \"{sub['text'][:20]}...\"")


if __name__ == '__main__':
    generate_subtitles()
