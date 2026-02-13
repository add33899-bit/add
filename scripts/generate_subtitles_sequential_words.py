#!/usr/bin/env python3
"""
順序ベース・ワードタイムスタンプ版

アプローチ:
- 台本は順番通りに読まれている前提
- 台本の進行度（文字位置/総文字数）でワードタイムラインの位置を決定
- テキスト照合は使わない（Whisper誤認識の影響を受けない）

原理:
- 台本総文字数: N文字
- 台本のi番目の行の開始文字位置: M文字目
- 進行度: M/N = P%
- Whisperワードタイムラインの P% の位置のタイムスタンプを使用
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


def clean_for_count(text):
    """文字数カウント用に正規化（記号除去）"""
    return re.sub(r'[、。！？「」『』【】・\s\u3000\n（）\(\)：:…]', '', text)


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
    print("順序ベース・ワードタイムスタンプ版")
    print("=" * 60)

    # データ読み込み
    print("\n[1/4] データ読み込み...")
    words = load_whisper_words()
    script_lines = parse_script()
    print(f"  - Whisperワード数: {len(words)}")
    print(f"  - 台本行数: {len(script_lines)}")

    if not words:
        print("エラー: ワードが見つかりません")
        return

    # ワードの累積文字数を計算
    print("\n[2/4] タイムライン構築...")
    word_char_cumulative = [0]  # 各ワードの終了時点での累積文字数
    total_word_chars = 0
    for w in words:
        char_count = len(clean_for_count(w['word']))
        total_word_chars += char_count
        word_char_cumulative.append(total_word_chars)

    print(f"  - Whisper総文字数: {total_word_chars}")

    # 台本の累積文字数を計算
    script_char_positions = []  # 各行の開始文字位置
    total_script_chars = 0
    for line in script_lines:
        script_char_positions.append(total_script_chars)
        total_script_chars += len(clean_for_count(line))

    print(f"  - 台本総文字数: {total_script_chars}")

    # 台本行をワードタイムスタンプにマッピング
    print("\n[3/4] 順序ベースでマッピング...")
    subtitles = []

    def find_word_at_progress(progress):
        """進行度に対応するワードを見つける（二分探索）"""
        target_char = int(progress * total_word_chars)
        left, right = 0, len(words) - 1
        while left < right:
            mid = (left + right) // 2
            if word_char_cumulative[mid + 1] <= target_char:
                left = mid + 1
            else:
                right = mid
        return left

    for i, line in enumerate(script_lines):
        line_clean = clean_for_count(line)
        line_start_char = script_char_positions[i]
        line_end_char = line_start_char + len(line_clean)

        # 進行度を計算
        start_progress = line_start_char / total_script_chars if total_script_chars > 0 else 0
        end_progress = line_end_char / total_script_chars if total_script_chars > 0 else 1

        # 対応するワードを見つける
        start_word_idx = find_word_at_progress(start_progress)
        end_word_idx = find_word_at_progress(end_progress)

        # タイミングを取得
        start_time = words[start_word_idx]['start']
        end_time = words[end_word_idx]['end']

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

    print(f"  - 生成字幕数: {len(subtitles)}")

    # タイミング調整
    print("\n[4/4] タイミング調整...")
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
        "// 順序ベース・ワードタイムスタンプ版",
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

    # 最初の20セグメントを表示
    print("\n最初の20セグメント:")
    for sub in subtitles[:20]:
        text_preview = sub['text'][:25] + "..." if len(sub['text']) > 25 else sub['text']
        print(f"  {sub['id']}: {sub['start']:.2f}s-{sub['end']:.2f}s \"{text_preview}\"")


if __name__ == '__main__':
    generate_subtitles()
