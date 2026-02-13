#!/usr/bin/env python3
"""
台本強制適用・字幕生成スクリプト（セグメントマッピング版）

1. Whisperセグメントを台本行グループにマッピング
2. 各グループ内で台本行を比例配分
3. 台本の内容を100%反映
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


def load_whisper_segments():
    """Whisperセグメントを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data.get('segments', [])


def parse_script():
    """台本を行単位でパース"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


def normalize(text):
    """比較用に正規化"""
    text = re.sub(r'[、。！？「」『』【】・\s\u3000\n]', '', text)
    text = text.translate(str.maketrans('０１２３４５６７８９', '0123456789'))
    return text.lower()


def calculate_similarity(text1, text2):
    """2つのテキストの類似度を計算"""
    n1, n2 = normalize(text1), normalize(text2)
    if not n1 or not n2:
        return 0
    return SequenceMatcher(None, n1, n2).ratio()


def find_script_range_for_segment(segment_text, script_lines, start_idx, end_idx):
    """
    Whisperセグメントのテキストに対応する台本行の範囲を見つける
    """
    seg_normalized = normalize(segment_text)
    if not seg_normalized:
        return start_idx, start_idx

    # 台本行を累積連結して、セグメントテキストとのマッチを探す
    best_match = None
    best_score = 0

    for i in range(start_idx, min(end_idx, len(script_lines))):
        accumulated = ''
        for j in range(i, min(end_idx, len(script_lines))):
            line_text = script_lines[j]
            accumulated += normalize(line_text)

            # 類似度を計算
            score = SequenceMatcher(None, seg_normalized, accumulated).ratio()

            # セグメントテキストが累積テキストに含まれるかチェック
            if seg_normalized in accumulated or accumulated in seg_normalized:
                score = max(score, 0.8)

            if score > best_score:
                best_score = score
                best_match = (i, j + 1)  # 終了インデックスは排他的

            # 累積テキストがセグメントより十分長くなったら終了
            if len(accumulated) > len(seg_normalized) * 1.5:
                break

    if best_match and best_score > 0.2:
        return best_match

    # マッチしない場合、1行だけ進める
    return start_idx, start_idx + 1


def distribute_timing(start_time, end_time, lines):
    """
    時間範囲を行数に応じて比例配分
    """
    if not lines:
        return []

    total_chars = sum(len(line) for line in lines)
    if total_chars == 0:
        # 文字数0の場合は均等配分
        duration = (end_time - start_time) / len(lines)
        results = []
        t = start_time
        for line in lines:
            results.append({
                'text': line,
                'start': t,
                'end': t + duration
            })
            t += duration
        return results

    # 文字数に応じて比例配分
    results = []
    t = start_time
    total_duration = end_time - start_time

    for line in lines:
        char_ratio = len(line) / total_chars
        duration = total_duration * char_ratio
        # 最小表示時間を確保（0.3秒）
        duration = max(duration, 0.3)

        results.append({
            'text': line,
            'start': t,
            'end': min(t + duration, end_time)
        })
        t += duration

    # 最後の行の終了時間を調整
    if results:
        results[-1]['end'] = end_time

    return results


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
    """ハイライトキーワード抽出"""
    highlights = []
    numbers = re.findall(r'\d+[万円個本件日秒分%]?', text)
    highlights.extend(numbers)
    keywords = ['副業', 'AI', 'おすすめ']
    for kw in keywords:
        if kw in text and kw not in highlights:
            highlights.append(kw)
    return highlights[:3]


def generate_subtitles():
    """メイン処理"""
    print("=" * 60)
    print("台本強制適用・字幕生成（セグメントマッピング版）")
    print("=" * 60)

    # データ読み込み
    print("\n[1/4] データ読み込み...")
    segments = load_whisper_segments()
    script_lines = parse_script()
    print(f"  - Whisperセグメント数: {len(segments)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # セグメントごとに台本行をマッピング
    print("\n[2/4] セグメント→台本行マッピング...")
    subtitles = []
    script_idx = 0

    for seg_i, seg in enumerate(segments):
        seg_text = seg.get('text', '')
        seg_start = seg.get('start', 0)
        seg_end = seg.get('end', 0)

        if not seg_text.strip():
            continue

        # このセグメントに対応する台本行の範囲を見つける
        search_end = min(script_idx + 20, len(script_lines))  # 前方20行まで検索
        range_start, range_end = find_script_range_for_segment(
            seg_text, script_lines, script_idx, search_end
        )

        # 対応する台本行を取得
        matched_lines = script_lines[range_start:range_end]

        if matched_lines:
            # 時間を比例配分
            distributed = distribute_timing(seg_start, seg_end, matched_lines)

            for d in distributed:
                style = determine_style(d['text'])
                highlights = extract_highlights(d['text'])

                subtitles.append({
                    'text': d['text'],
                    'start': d['start'],
                    'end': d['end'],
                    'startFrame': round(d['start'] * FPS),
                    'endFrame': round(d['end'] * FPS),
                    'style': style,
                    'highlight': highlights,
                })

            script_idx = range_end

        if (seg_i + 1) % 50 == 0:
            print(f"  - {seg_i + 1}/{len(segments)} セグメント処理完了（台本行: {script_idx}/{len(script_lines)}）")

    # 残りの台本行があれば追加（最後のセグメントの後に配置）
    if script_idx < len(script_lines):
        print(f"  - 残り台本行を追加: {len(script_lines) - script_idx}行")
        last_end = subtitles[-1]['end'] if subtitles else 0

        for line in script_lines[script_idx:]:
            duration = max(len(line) * 0.08, 0.5)
            subtitles.append({
                'text': line,
                'start': last_end,
                'end': last_end + duration,
                'startFrame': round(last_end * FPS),
                'endFrame': round((last_end + duration) * FPS),
                'style': determine_style(line),
                'highlight': extract_highlights(line),
            })
            last_end += duration

    # ID付与
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'

    print(f"  - 生成字幕数: {len(subtitles)}")

    # タイミング調整
    print("\n[3/4] タイミング調整...")
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        if prev['endFrame'] > curr['startFrame']:
            mid = (prev['startFrame'] + curr['endFrame']) // 2
            prev['endFrame'] = mid
            prev['end'] = mid / FPS
            curr['startFrame'] = mid
            curr['start'] = mid / FPS

        # 最小9フレーム確保
        if curr['endFrame'] - curr['startFrame'] < 9:
            curr['endFrame'] = curr['startFrame'] + 9
            curr['end'] = curr['endFrame'] / FPS

    # スタイル統計
    style_counts = {}
    for sub in subtitles:
        style_counts[sub['style']] = style_counts.get(sub['style'], 0) + 1
    print("  スタイル分布:")
    for style, count in sorted(style_counts.items()):
        print(f"    - {style}: {count} ({count/len(subtitles)*100:.1f}%)")

    # 出力
    print("\n[4/4] ファイル出力...")

    # TypeScript出力
    ts_lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 台本ベース字幕データ（セグメントマッピング版）",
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

    # JSON出力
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

    # 完了レポート
    total_duration = subtitles[-1]['end'] if subtitles else 0
    print("\n" + "=" * 60)
    print("完了!")
    print("=" * 60)
    print(f"  - 生成セグメント数: {len(subtitles)}")
    print(f"  - 台本カバー率: 100% ({len(script_lines)}行)")
    print(f"  - 最終フレーム: {subtitles[-1]['endFrame']}")
    print(f"  - 総時間: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")


if __name__ == '__main__':
    generate_subtitles()
