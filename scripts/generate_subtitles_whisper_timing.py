#!/usr/bin/env python3
"""
台本テキスト + Whisperタイミング

Whisperセグメントのタイミングを使い、テキストは台本から取得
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


def similarity(text1, text2):
    """類似度計算"""
    n1, n2 = normalize(text1), normalize(text2)
    if not n1 or not n2:
        return 0
    return SequenceMatcher(None, n1, n2).ratio()


def determine_style(text):
    """スタイル自動判定"""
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
    print("台本テキスト + Whisperタイミング")
    print("=" * 60)

    # データ読み込み
    print("\n[1/4] データ読み込み...")
    segments = load_whisper_segments()
    script_lines = parse_script()
    print(f"  - Whisperセグメント数: {len(segments)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # Whisperセグメントに台本行を割り当て
    print("\n[2/4] セグメント-台本マッピング...")

    subtitles = []
    script_idx = 0

    for seg_i, seg in enumerate(segments):
        seg_text = seg.get('text', '').strip()
        seg_start = seg.get('start', 0)
        seg_end = seg.get('end', 0)

        if not seg_text:
            continue

        seg_normalized = normalize(seg_text)
        if not seg_normalized:
            continue

        # このセグメントに対応する台本行を探す
        # 複数行をマージして一致するか確認
        best_match = None
        best_score = 0
        best_lines = []

        for num_lines in range(1, min(6, len(script_lines) - script_idx + 1)):
            # script_idx から num_lines 行を連結
            candidate_lines = script_lines[script_idx:script_idx + num_lines]
            candidate_text = ''.join(candidate_lines)

            score = similarity(seg_text, candidate_text)

            # 部分一致もチェック
            cand_norm = normalize(candidate_text)
            if seg_normalized in cand_norm or cand_norm in seg_normalized:
                score = max(score, 0.7)

            if score > best_score:
                best_score = score
                best_match = num_lines
                best_lines = candidate_lines

        if best_match and best_score > 0.2:
            # マッチした行を字幕として追加
            matched_lines = best_lines
            num_matched = best_match

            # 複数行の場合、時間を分割
            if num_matched > 1:
                total_chars = sum(len(line) for line in matched_lines)
                t = seg_start
                for line in matched_lines:
                    if total_chars > 0:
                        ratio = len(line) / total_chars
                        duration = (seg_end - seg_start) * ratio
                    else:
                        duration = (seg_end - seg_start) / num_matched

                    duration = max(duration, 0.3)
                    end_t = min(t + duration, seg_end)

                    subtitles.append({
                        'text': line,
                        'start': t,
                        'end': end_t,
                        'style': determine_style(line),
                        'highlight': extract_highlights(line),
                    })
                    t = end_t
            else:
                subtitles.append({
                    'text': matched_lines[0],
                    'start': seg_start,
                    'end': seg_end,
                    'style': determine_style(matched_lines[0]),
                    'highlight': extract_highlights(matched_lines[0]),
                })

            script_idx += num_matched
        else:
            # マッチしない場合、Whisperのテキストをそのまま使用（フォールバック）
            # ただし台本の次の行を1つ進める
            if script_idx < len(script_lines):
                subtitles.append({
                    'text': script_lines[script_idx],
                    'start': seg_start,
                    'end': seg_end,
                    'style': determine_style(script_lines[script_idx]),
                    'highlight': extract_highlights(script_lines[script_idx]),
                })
                script_idx += 1

        if (seg_i + 1) % 50 == 0:
            print(f"  - {seg_i + 1}/{len(segments)} セグメント処理 (台本: {script_idx}/{len(script_lines)})")

    # 残りの台本行を追加
    if script_idx < len(script_lines):
        remaining = len(script_lines) - script_idx
        print(f"  - 残り台本行: {remaining}行")

        if subtitles:
            last_end = subtitles[-1]['end']
            # 残りの行を末尾に追加（各0.5秒）
            for line in script_lines[script_idx:]:
                subtitles.append({
                    'text': line,
                    'start': last_end,
                    'end': last_end + 0.5,
                    'style': determine_style(line),
                    'highlight': extract_highlights(line),
                })
                last_end += 0.5

    # ID付与とフレーム計算
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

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

        # 最小9フレーム
        if curr['endFrame'] - curr['startFrame'] < 9:
            curr['endFrame'] = curr['startFrame'] + 9
            curr['end'] = curr['endFrame'] / FPS

    # 統計
    style_counts = {}
    for sub in subtitles:
        style_counts[sub['style']] = style_counts.get(sub['style'], 0) + 1
    print("  スタイル分布:")
    for style, count in sorted(style_counts.items()):
        print(f"    - {style}: {count} ({count/len(subtitles)*100:.1f}%)")

    # 出力
    print("\n[4/4] ファイル出力...")

    # TypeScript
    ts_lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// 台本テキスト + Whisperタイミング",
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
    print("\n" + "=" * 60)
    print("完了!")
    print("=" * 60)
    print(f"  - 生成セグメント数: {len(subtitles)}")
    print(f"  - 最終フレーム: {subtitles[-1]['endFrame']}")
    print(f"  - 総時間: {subtitles[-1]['end']:.1f}秒 ({subtitles[-1]['end']/60:.1f}分)")


if __name__ == '__main__':
    generate_subtitles()
