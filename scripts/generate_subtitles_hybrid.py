#!/usr/bin/env python3
"""
ハイブリッドアプローチ版

1. Whisperセグメントのテキストと台本行を照合
2. マッチする行をセグメント内に配置
3. マッチしない行（タイトルカードなど）をギャップに配置

特徴:
- 音声と同期した正確なタイミング
- 全台本行を漏れなく配置
- タイトルカードは適切なギャップに配置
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


def load_whisper_segments():
    """Whisperセグメントを読み込み"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    segments = []
    for seg in data.get('segments', []):
        text = seg.get('text', '').strip()
        if text:
            segments.append({
                'text': text,
                'start': seg.get('start', 0),
                'end': seg.get('end', 0),
                'words': seg.get('words', [])
            })
    return segments


def parse_script():
    """台本を行単位でパース"""
    with open(SCRIPT_PATH, 'r', encoding='utf-8') as f:
        content = f.read()
    return [line.strip() for line in content.split('\n') if line.strip()]


def normalize(text):
    """比較用に正規化"""
    corrections = {
        '服業': '副業',
        'オススメ': 'おすすめ',
        '集入': '収入',
        '工座': '口座',
        '戦': '選',
    }
    for wrong, correct in corrections.items():
        text = text.replace(wrong, correct)
    text = re.sub(r'[、。！？「」『』【】・\s\u3000\n]', '', text)
    return text.lower()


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


def find_lines_in_segment(seg_text, script_lines, start_idx, max_lines=10):
    """
    セグメントテキストに含まれる台本行を見つける

    Returns: マッチした行のインデックスリスト
    """
    seg_norm = normalize(seg_text)
    if not seg_norm:
        return []

    matched = []
    accumulated = ""

    for i in range(start_idx, min(start_idx + max_lines, len(script_lines))):
        line = script_lines[i]
        line_norm = normalize(line)

        if not line_norm:
            continue

        # この行がセグメントに含まれるかチェック
        if line_norm in seg_norm:
            matched.append(i)
            accumulated += line_norm
        elif accumulated and line_norm[:3] in seg_norm:
            # 部分マッチ（先頭3文字）
            matched.append(i)
            accumulated += line_norm
        else:
            # マッチしない行が出たら終了
            if matched:
                break

    return matched


def generate_subtitles():
    """メイン処理"""
    print("=" * 60)
    print("ハイブリッドアプローチ版")
    print("=" * 60)

    # データ読み込み
    print("\n[1/5] データ読み込み...")
    segments = load_whisper_segments()
    script_lines = parse_script()
    print(f"  - Whisperセグメント数: {len(segments)}")
    print(f"  - 台本行数: {len(script_lines)}")

    # セグメントと台本行のマッピング
    print("\n[2/5] セグメント-台本マッピング...")

    subtitles = []
    script_idx = 0
    prev_seg_end = 0

    for seg_i, seg in enumerate(segments):
        seg_start = seg['start']
        seg_end = seg['end']
        seg_text = seg['text']
        seg_duration = seg_end - seg_start

        # ギャップがある場合、視覚的タイトル行を配置
        gap = seg_start - prev_seg_end
        if gap > 0.5 and script_idx < len(script_lines):
            # ギャップ中に配置する行を探す（【】で囲まれた行など）
            gap_lines = []
            temp_idx = script_idx

            while temp_idx < len(script_lines):
                line = script_lines[temp_idx]
                line_norm = normalize(line)

                # この行がセグメントに含まれるかチェック
                if line_norm and line_norm in normalize(seg_text):
                    break  # この行はセグメント内に配置される

                # タイトル行（【】）またはセグメントに含まれない行
                if ('【' in line and '】' in line) or not line_norm:
                    gap_lines.append(temp_idx)
                    temp_idx += 1
                else:
                    # 次の行がセグメントに含まれるか確認
                    if line_norm[:3] in normalize(seg_text):
                        break
                    gap_lines.append(temp_idx)
                    temp_idx += 1

                if len(gap_lines) >= 3:  # 最大3行まで
                    break

            # ギャップ内に行を配置
            if gap_lines:
                gap_duration = gap / len(gap_lines)
                t = prev_seg_end
                for idx in gap_lines:
                    line = script_lines[idx]
                    duration = min(gap_duration, gap / len(gap_lines))
                    duration = max(duration, 0.5)  # 最低0.5秒

                    subtitles.append({
                        'text': line,
                        'start': t,
                        'end': t + duration,
                        'style': determine_style(line),
                        'highlight': extract_highlights(line),
                    })
                    t += duration
                    script_idx = idx + 1

        # セグメント内にマッチする行を配置
        matched_indices = find_lines_in_segment(seg_text, script_lines, script_idx)

        if not matched_indices:
            # マッチしない場合、1行だけ進める
            if script_idx < len(script_lines):
                matched_indices = [script_idx]

        if matched_indices:
            matched_lines = [script_lines[i] for i in matched_indices]

            # 行を時間で配分
            total_chars = sum(len(line) for line in matched_lines) or 1
            t = seg_start

            for line in matched_lines:
                char_ratio = len(line) / total_chars
                duration = seg_duration * char_ratio
                duration = max(duration, 0.3)  # 最低0.3秒
                end_t = min(t + duration, seg_end)

                subtitles.append({
                    'text': line,
                    'start': t,
                    'end': end_t,
                    'style': determine_style(line),
                    'highlight': extract_highlights(line),
                })
                t = end_t

            script_idx = matched_indices[-1] + 1

        prev_seg_end = seg_end

        if (seg_i + 1) % 50 == 0:
            print(f"  - {seg_i + 1}/{len(segments)} セグメント処理 (台本: {script_idx}/{len(script_lines)})")

    # 残りの台本行を末尾に追加
    if script_idx < len(script_lines):
        remaining = len(script_lines) - script_idx
        print(f"  - 残り台本行: {remaining}行を末尾に追加")

        last_end = subtitles[-1]['end'] if subtitles else 0
        for line in script_lines[script_idx:]:
            duration = max(len(line) * 0.08, 0.5)
            subtitles.append({
                'text': line,
                'start': last_end,
                'end': last_end + duration,
                'style': determine_style(line),
                'highlight': extract_highlights(line),
            })
            last_end += duration

    print(f"  - 生成字幕数: {len(subtitles)}")

    # 時間順にソート
    print("\n[3/5] 時間順ソート...")
    subtitles.sort(key=lambda x: x['start'])

    # ID付与とフレーム計算
    print("\n[4/5] タイミング調整...")
    for i, sub in enumerate(subtitles):
        sub['id'] = f's{i + 1}'
        sub['startFrame'] = round(sub['start'] * FPS)
        sub['endFrame'] = round(sub['end'] * FPS)

    # 重複解消
    adjusted = 0
    for i in range(1, len(subtitles)):
        prev = subtitles[i - 1]
        curr = subtitles[i]

        if prev['endFrame'] > curr['startFrame']:
            prev['endFrame'] = curr['startFrame']
            prev['end'] = prev['endFrame'] / FPS
            adjusted += 1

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
        "// ハイブリッドアプローチ版",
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
        text_preview = sub['text'][:30] + "..." if len(sub['text']) > 30 else sub['text']
        print(f"  {sub['id']}: {sub['start']:.2f}s-{sub['end']:.2f}s \"{text_preview}\"")


if __name__ == '__main__':
    generate_subtitles()
