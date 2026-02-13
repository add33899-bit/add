#!/usr/bin/env python3
"""
台本強制適用・字幕生成スクリプト（比例配分版）

1. 動画の総時間を取得
2. 台本の各行を文字数に応じて比例配分
3. 台本の内容を100%反映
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


def get_total_duration():
    """Whisperから総時間を取得"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    segments = data.get('segments', [])
    if segments:
        return segments[-1].get('end', 0)
    return 0


def load_whisper_words():
    """Whisperワードを読み込み"""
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
    """台本を行単位でパース"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


def normalize(text):
    """比較用に正規化"""
    return re.sub(r'[、。！？「」『』【】・\s\u3000]', '', text).lower()


def find_word_timing(words, target_text, search_start=0):
    """
    ターゲットテキストに最も近いワードのタイミングを見つける
    """
    target_norm = normalize(target_text)
    if not target_norm or len(target_norm) < 2:
        return None, search_start

    # 検索範囲
    search_end = min(search_start + 200, len(words))

    # ワードを連結して検索
    for i in range(search_start, search_end):
        accumulated = ''
        for j in range(i, min(i + 50, len(words))):
            word_norm = normalize(words[j]['word'])
            accumulated += word_norm

            # ターゲットの先頭部分がマッチするかチェック
            if len(accumulated) >= 3:
                # ターゲットの先頭6文字が累積テキストに含まれるか
                prefix = target_norm[:min(6, len(target_norm))]
                if prefix in accumulated:
                    return {
                        'start': words[i]['start'],
                        'end': words[min(j + 3, len(words) - 1)]['end']
                    }, j + 1

            # 累積テキストが十分長くなったら次へ
            if len(accumulated) > len(target_norm) * 2:
                break

    return None, search_start


def determine_style(text):
    """スタイル自動判定"""
    if text.startswith('【') and '】' in text:
        return 'gold'

    warning_words = ['損', '怖い', '難しい', '厳しい', '削られ', '折れ', '失敗',
                     '消耗', '地獄', '詰み', '埋もれ', '切られ', '重い', '弱み',
                     '弱い', 'デメリット', '注意', 'ダメ', '無理']
    for word in warning_words:
        if word in text:
            return 'blue'

    positive_words = ['強い', '稼げる', 'おすすめ', '最強', '伸び', '早い',
                      '簡単', '青天井', '再現性', '資産', 'メリット', '強み',
                      '勝ち筋', '高い']
    for word in positive_words:
        if word in text:
            return 'gold'

    return 'normal'


def extract_highlights(text):
    """ハイライト抽出"""
    highlights = []
    numbers = re.findall(r'\d+[万円個本件日秒分%]?', text)
    highlights.extend(numbers)
    for kw in ['副業', 'AI', 'おすすめ']:
        if kw in text and kw not in highlights:
            highlights.append(kw)
    return highlights[:3]


def generate_subtitles():
    """メイン処理"""
    print("=" * 60)
    print("台本強制適用・字幕生成（比例配分 + ワードマッチング版）")
    print("=" * 60)

    # データ読み込み
    print("\n[1/5] データ読み込み...")
    total_duration = get_total_duration()
    words = load_whisper_words()
    script_lines = parse_script()
    print(f"  - 総時間: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")
    print(f"  - Whisperワード数: {len(words)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # 総文字数を計算
    total_chars = sum(len(line) for line in script_lines)
    print(f"  - 台本総文字数: {total_chars}")

    # 各行のタイミングを計算
    print("\n[2/5] タイミング計算（ワードマッチング + 比例配分）...")
    subtitles = []
    word_idx = 0
    fallback_time = 0
    matched_count = 0

    for i, line in enumerate(script_lines):
        # ワードマッチングを試みる
        timing, new_word_idx = find_word_timing(words, line, word_idx)

        if timing:
            start = timing['start']
            end = timing['end']
            word_idx = new_word_idx
            matched_count += 1
        else:
            # マッチしない場合、比例配分
            char_ratio = len(line) / total_chars
            duration = total_duration * char_ratio
            duration = max(duration, 0.3)  # 最低0.3秒

            start = fallback_time
            end = start + duration

        fallback_time = end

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

    print(f"  - マッチ成功: {matched_count}/{len(script_lines)} ({matched_count/len(script_lines)*100:.1f}%)")

    # 時間順にソート（マッチングで順序が乱れた場合の対策）
    print("\n[3/5] 時間順ソートと調整...")
    subtitles.sort(key=lambda x: x['start'])

    # ID再割り当て
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'

    # タイミング調整（重複解消）
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        if prev['end'] > curr['start']:
            # 重複を解消
            mid = (prev['start'] + curr['end']) / 2
            prev['end'] = mid
            prev['endFrame'] = round(mid * FPS)
            curr['start'] = mid
            curr['startFrame'] = round(mid * FPS)

        # 最小9フレーム確保
        if curr['endFrame'] - curr['startFrame'] < 9:
            curr['endFrame'] = curr['startFrame'] + 9
            curr['end'] = curr['endFrame'] / FPS

    # スタイル統計
    print("\n[4/5] スタイル統計...")
    style_counts = {}
    for sub in subtitles:
        style_counts[sub['style']] = style_counts.get(sub['style'], 0) + 1
    for style, count in sorted(style_counts.items()):
        print(f"  - {style}: {count} ({count/len(subtitles)*100:.1f}%)")

    # 出力
    print("\n[5/5] ファイル出力...")

    # TypeScript
    ts_lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 台本ベース字幕データ（比例配分版）",
        f"// 自動生成: {len(subtitles)}セグメント",
        "// 台本カバー率: 100%",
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
    print(f"  - 台本カバー率: 100%")
    print(f"  - 最終フレーム: {subtitles[-1]['endFrame']}")
    print(f"  - 総時間: {final_time:.1f}秒 ({final_time/60:.1f}分)")


if __name__ == '__main__':
    generate_subtitles()
