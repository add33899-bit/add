#!/usr/bin/env python3
"""
台本強制適用・字幕生成スクリプト

台本（script.txt）の各行を100%カバーする字幕データを生成します。
Whisperのワードタイムスタンプを使用してタイミングを決定。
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


def load_whisper_words():
    """Whisperからワードタイムスタンプを抽出"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                words.append({
                    'word': w.get('word', '').strip(),
                    'start': w['start'],
                    'end': w['end']
                })
    return words


def parse_script():
    """台本を行単位でパース（空行は無視、改行ごとに1セグメント）"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = []
    for line in content.split('\n'):
        line = line.strip()
        if line:
            lines.append(line)
    return lines


def normalize_text(text):
    """比較用にテキストを正規化"""
    # 記号を除去
    text = re.sub(r'[、。！？「」『』【】・\s\u3000]', '', text)
    # 数字を統一
    text = text.translate(str.maketrans('０１２３４５６７８９', '0123456789'))
    return text.lower()


def find_word_matches(script_line, words, start_idx=0):
    """
    台本の1行に対応するワードの範囲を見つける
    """
    normalized_line = normalize_text(script_line)
    if not normalized_line:
        return None, start_idx

    # 前方のワードを連結して、台本行とマッチする範囲を探す
    best_match = None
    best_score = 0
    best_end_idx = start_idx

    # 検索範囲（前方100ワードまで）
    search_end = min(start_idx + 100, len(words))

    for i in range(start_idx, search_end):
        accumulated = ''
        for j in range(i, min(i + 50, len(words))):  # 最大50ワードまで連結
            accumulated += normalize_text(words[j]['word'])

            # 類似度を計算
            score = SequenceMatcher(None, normalized_line, accumulated).ratio()

            # 台本行が連結ワードに含まれているかチェック
            if normalized_line in accumulated:
                score = max(score, 0.9)

            if score > best_score:
                best_score = score
                best_match = {
                    'start_idx': i,
                    'end_idx': j,
                    'start': words[i]['start'],
                    'end': words[j]['end']
                }
                best_end_idx = j + 1

            # 完全一致または十分な一致があれば終了
            if score > 0.85:
                return best_match, best_end_idx

            # 連結テキストが台本より十分長くなったら次へ
            if len(accumulated) > len(normalized_line) * 1.5:
                break

    # しきい値を超える一致があれば採用
    if best_match and best_score > 0.3:
        return best_match, best_end_idx

    return None, start_idx


def determine_style(text):
    """テキストからスタイルを自動判定"""
    # セクション見出し
    if text.startswith('【') and '】' in text:
        return 'gold'

    # ティア発表
    if re.search(r'(ティア|Tier)です', text, re.IGNORECASE):
        return 'normal'

    # 警告・注意
    warning_words = ['損', '怖い', '難しい', '厳しい', '削られ', '折れ', '失敗',
                     '消耗', '地獄', '詰み', '埋もれ', '切られ', '重い']
    for word in warning_words:
        if word in text:
            return 'blue'

    # ポジティブ
    positive_words = ['強い', '稼げる', 'おすすめ', '最強', '伸び', '早い',
                      '簡単', '青天井', '再現性', '資産', 'メリット']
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
    keywords = ['副業', 'AI', 'ティア', 'おすすめ', '稼げる', '最強']
    for kw in keywords:
        if kw in text and kw not in highlights:
            highlights.append(kw)

    return highlights[:3]  # 最大3つ


def generate_subtitles():
    """メイン処理：台本からsubtitleDataを生成"""
    print("=" * 60)
    print("台本強制適用・字幕生成")
    print("=" * 60)

    # データ読み込み
    print("\n[1/5] データ読み込み...")
    words = load_whisper_words()
    script_lines = parse_script()
    print(f"  - Whisperワード数: {len(words)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # マッピング
    print("\n[2/5] 台本行をタイムスタンプにマッピング...")
    subtitles = []
    word_idx = 0
    unmapped_count = 0

    for i, line in enumerate(script_lines):
        match, word_idx = find_word_matches(line, words, word_idx)

        if match:
            start_sec = match['start']
            end_sec = match['end']
        else:
            # マッチしない場合、前の字幕の直後に配置
            unmapped_count += 1
            if subtitles:
                start_sec = subtitles[-1]['end']
                # 適当な長さを仮定（文字数 * 0.1秒、最低1秒）
                duration = max(len(line) * 0.1, 1.0)
                end_sec = start_sec + duration
            else:
                start_sec = 0
                end_sec = 1.0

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
    print(f"  - 未マッチ行: {unmapped_count}")

    # タイミング調整（重複解消）
    print("\n[3/5] タイミング調整...")
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        # 前の字幕の終了が現在の開始を超えている場合
        if prev['endFrame'] > curr['startFrame']:
            # 中間点で分割
            mid = (prev['startFrame'] + curr['endFrame']) // 2
            prev['endFrame'] = mid
            prev['end'] = mid / FPS
            curr['startFrame'] = mid
            curr['start'] = mid / FPS

    # スタイル統計
    print("\n[4/5] スタイル統計...")
    style_counts = {}
    for sub in subtitles:
        style = sub['style']
        style_counts[style] = style_counts.get(style, 0) + 1
    for style, count in sorted(style_counts.items()):
        pct = count / len(subtitles) * 100
        print(f"  - {style}: {count} ({pct:.1f}%)")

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
        "// 台本ベース字幕データ（強制適用版）",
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
