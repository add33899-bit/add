#!/usr/bin/env python3
"""
台本強制適用・字幕生成スクリプト v5

改善版：Whisperの全テキストを連結して、台本行の位置を探す
"""

import json
import re
from pathlib import Path
from difflib import SequenceMatcher

FPS = 30
BASE_DIR = Path('/Applications/project-C')
SCRIPT_PATH = BASE_DIR / 'public' / 'script.txt'
WHISPER_PATH = BASE_DIR / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_TS_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitleData.ts'
OUTPUT_JSON_PATH = BASE_DIR / 'src' / 'Subtitles' / 'subtitles.json'


def load_whisper_data():
    """Whisperからワードとセグメントを抽出"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    segments = []

    for seg in data.get('segments', []):
        seg_text = seg.get('text', '').strip()
        seg_start = seg.get('start', 0)
        seg_end = seg.get('end', 0)
        segments.append({
            'text': seg_text,
            'start': seg_start,
            'end': seg_end
        })

        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                words.append({
                    'word': w.get('word', '').strip(),
                    'start': w['start'],
                    'end': w['end']
                })

    return words, segments


def parse_script():
    """台本を行単位でパース"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = []
    for line in content.split('\n'):
        line = line.strip()
        if line:
            lines.append(line)
    return lines


def normalize_for_search(text):
    """検索用に正規化（句読点と空白のみ除去）"""
    return re.sub(r'[、。！？\s\u3000]', '', text)


def normalize_for_match(text):
    """マッチング用により強く正規化"""
    text = re.sub(r'[、。！？「」『』【】・\s\u3000]', '', text)
    # 数字を統一
    text = text.translate(str.maketrans('０１２３４５６７８９', '0123456789'))
    # ひらがな・カタカナの揺れを吸収（簡易）
    return text.lower()


def build_word_index(words):
    """
    ワードごとの文字位置インデックスを構築
    戻り値: (連結テキスト, 各文字がどのワードに属するかのリスト)
    """
    full_text = ''
    char_to_word = []

    for i, w in enumerate(words):
        word_text = normalize_for_search(w['word'])
        for char in word_text:
            full_text += char
            char_to_word.append(i)

    return full_text, char_to_word


def find_best_match_position(script_line, full_text, start_search=0):
    """
    台本行が全文のどこに対応するかを探す
    """
    normalized_line = normalize_for_search(script_line)
    if not normalized_line:
        return None

    # 完全一致を探す
    pos = full_text.find(normalized_line, start_search)
    if pos != -1:
        return {
            'start_char': pos,
            'end_char': pos + len(normalized_line),
            'confidence': 1.0
        }

    # 部分一致を探す（最初の数文字で検索）
    search_len = min(8, len(normalized_line))
    search_text = normalized_line[:search_len]

    pos = full_text.find(search_text, start_search)
    if pos != -1:
        # 見つかった位置から、類似度を計算
        end_pos = min(pos + len(normalized_line) * 2, len(full_text))
        candidate = full_text[pos:end_pos]

        ratio = SequenceMatcher(None, normalized_line, candidate[:len(normalized_line)]).ratio()
        if ratio > 0.5:
            return {
                'start_char': pos,
                'end_char': pos + len(normalized_line),
                'confidence': ratio
            }

    # より柔軟な検索（正規化を強めて）
    normalized_line_strong = normalize_for_match(script_line)
    full_text_strong = normalize_for_match(full_text[start_search:min(start_search + 5000, len(full_text))])

    pos = full_text_strong.find(normalized_line_strong[:min(6, len(normalized_line_strong))])
    if pos != -1:
        actual_pos = start_search + pos
        return {
            'start_char': actual_pos,
            'end_char': actual_pos + len(normalized_line),
            'confidence': 0.5
        }

    return None


def determine_style(text):
    """テキストからスタイルを自動判定"""
    # セクション見出し
    if text.startswith('【') and '】' in text:
        return 'gold'

    # 警告・注意
    warning_words = ['損', '怖い', '難しい', '厳しい', '削られ', '折れ', '失敗',
                     '消耗', '地獄', '詰み', '埋もれ', '切られ', '重い', '弱み',
                     '弱い', 'デメリット', '注意']
    for word in warning_words:
        if word in text:
            return 'blue'

    # ポジティブ
    positive_words = ['強い', '稼げる', 'おすすめ', '最強', '伸び', '早い',
                      '簡単', '青天井', '再現性', '資産', 'メリット', '強み']
    for word in positive_words:
        if word in text:
            return 'gold'

    return 'normal'


def extract_highlights(text):
    """ハイライトすべきキーワードを抽出"""
    highlights = []

    # 数字
    numbers = re.findall(r'\d+[万円個本件日秒分%]?', text)
    highlights.extend(numbers)

    # 重要キーワード
    keywords = ['副業', 'AI', 'おすすめ']
    for kw in keywords:
        if kw in text and kw not in highlights:
            highlights.append(kw)

    return highlights[:3]


def generate_subtitles():
    """メイン処理"""
    print("=" * 60)
    print("台本強制適用・字幕生成 v5")
    print("=" * 60)

    # データ読み込み
    print("\n[1/5] データ読み込み...")
    words, segments = load_whisper_data()
    script_lines = parse_script()
    print(f"  - Whisperワード数: {len(words)}")
    print(f"  - Whisperセグメント数: {len(segments)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # ワードインデックス構築
    print("\n[2/5] ワードインデックス構築...")
    full_text, char_to_word = build_word_index(words)
    print(f"  - 連結テキスト長: {len(full_text)}文字")

    # マッピング
    print("\n[3/5] 台本行をタイムスタンプにマッピング...")
    subtitles = []
    search_start = 0
    unmapped_count = 0
    last_valid_end = 0

    for i, line in enumerate(script_lines):
        match = find_best_match_position(line, full_text, search_start)

        if match:
            start_char = match['start_char']
            end_char = min(match['end_char'], len(char_to_word) - 1)

            # 文字位置からワードインデックスを取得
            if start_char < len(char_to_word) and end_char < len(char_to_word):
                start_word_idx = char_to_word[start_char]
                end_word_idx = char_to_word[end_char]

                start_sec = words[start_word_idx]['start']
                end_sec = words[end_word_idx]['end']

                # 検索位置を進める
                search_start = end_char
                last_valid_end = end_sec
            else:
                # 範囲外の場合
                start_sec = last_valid_end
                end_sec = start_sec + max(len(line) * 0.08, 0.5)
                last_valid_end = end_sec
                unmapped_count += 1
        else:
            # マッチしない場合
            unmapped_count += 1
            start_sec = last_valid_end
            end_sec = start_sec + max(len(line) * 0.08, 0.5)
            last_valid_end = end_sec

        # スタイル判定
        style = determine_style(line)
        highlights = extract_highlights(line)

        subtitles.append({
            'id': f's{i + 1}',
            'text': line,
            'start': start_sec,
            'end': end_sec,
            'startFrame': round(start_sec * FPS),
            'endFrame': round(end_sec * FPS),
            'style': style,
            'highlight': highlights,
        })

        if (i + 1) % 100 == 0:
            print(f"  - {i + 1}/{len(script_lines)} 行処理完了")

    print(f"  - マッピング完了: {len(subtitles)}セグメント")
    print(f"  - 未マッチ/推定行: {unmapped_count}")

    # タイミング調整
    print("\n[4/5] タイミング調整...")
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        # 前の字幕の終了が現在の開始を超えている場合
        if prev['endFrame'] > curr['startFrame']:
            mid = (prev['startFrame'] + curr['endFrame']) // 2
            prev['endFrame'] = mid
            prev['end'] = mid / FPS
            curr['startFrame'] = mid
            curr['start'] = mid / FPS

        # 最小表示時間を確保（0.3秒 = 9フレーム）
        min_frames = 9
        if curr['endFrame'] - curr['startFrame'] < min_frames:
            curr['endFrame'] = curr['startFrame'] + min_frames
            curr['end'] = curr['endFrame'] / FPS

    # スタイル統計
    style_counts = {}
    for sub in subtitles:
        style = sub['style']
        style_counts[style] = style_counts.get(style, 0) + 1
    print("  スタイル分布:")
    for style, count in sorted(style_counts.items()):
        pct = count / len(subtitles) * 100
        print(f"    - {style}: {count} ({pct:.1f}%)")

    # 出力
    print("\n[5/5] ファイル出力...")

    # TypeScript出力
    ts_content = generate_typescript(subtitles)
    with open(OUTPUT_TS_PATH, 'w', encoding='utf-8') as f:
        f.write(ts_content)
    print(f"  - {OUTPUT_TS_PATH}")

    # JSON出力
    json_output = []
    for sub in subtitles:
        json_output.append({
            'id': sub['id'],
            'text': sub['text'],
            'startFrame': sub['startFrame'],
            'endFrame': sub['endFrame'],
            'style': sub['style'],
            'highlight': sub['highlight'],
            'animation': 'fadeOnly'
        })

    with open(OUTPUT_JSON_PATH, 'w', encoding='utf-8') as f:
        json.dump(json_output, f, ensure_ascii=False, indent=2)
    print(f"  - {OUTPUT_JSON_PATH}")

    # 完了レポート
    total_duration = subtitles[-1]['end'] if subtitles else 0
    print("\n" + "=" * 60)
    print("完了!")
    print("=" * 60)
    print(f"  - 生成セグメント数: {len(subtitles)}")
    print(f"  - 台本カバー率: 100%")
    print(f"  - 最終フレーム: {subtitles[-1]['endFrame'] if subtitles else 0}")
    print(f"  - 総時間: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")

    return subtitles


def generate_typescript(subtitles):
    """TypeScript形式で出力"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 台本ベース字幕データ（強制適用版 v5）",
        f"// 自動生成: {len(subtitles)}セグメント",
        "// 台本カバー率: 100%",
        "",
        "export const subtitleData: SubtitleSegment[] = [",
    ]

    for sub in subtitles:
        highlight_str = json.dumps(sub['highlight'], ensure_ascii=False)
        text_escaped = sub['text'].replace('"', '\\"')

        lines.append(f"  {{")
        lines.append(f'    id: \'{sub["id"]}\',')
        lines.append(f'    text: "{text_escaped}",')
        lines.append(f'    startFrame: {sub["startFrame"]},')
        lines.append(f'    endFrame: {sub["endFrame"]},')
        lines.append(f'    style: "{sub["style"]}",')
        lines.append(f'    highlight: {highlight_str},')
        lines.append(f"  }},")

    lines.append("];")
    lines.append("")

    return "\n".join(lines)


if __name__ == '__main__':
    generate_subtitles()
