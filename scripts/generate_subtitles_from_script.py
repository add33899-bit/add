#!/usr/bin/env python3
"""
台本ベース字幕生成（完全版v8）
すべての台本行を字幕として配置
マッチしない行は前後の時間から補間
"""

import json
from pathlib import Path

FPS = 30
BASE = Path('/Applications/project-C')
DELAY_SEC = 0.3  # 字幕表示の遅延

def load_whisper_words(path: Path) -> list:
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        seg_text = seg.get('text', '')
        if is_garbage_segment(seg_text):
            continue

        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                word_text = w.get('word', '')
                if not is_garbage_word(word_text):
                    words.append({
                        'word': word_text,
                        'start': w['start'],
                        'end': w['end']
                    })

    return sorted(words, key=lambda x: x['start'])

def is_garbage_segment(text: str) -> bool:
    if not text:
        return True
    normalized = text.replace(' ', '').replace('　', '')
    for length in range(2, 10):
        if len(normalized) >= length * 3:
            pattern = normalized[:length]
            count = normalized.count(pattern)
            if count >= 5 and len(pattern) * count >= len(normalized) * 0.5:
                return True
    if 'の良さの良さ' in normalized or '作品の作品の' in normalized:
        return True
    return False

def is_garbage_word(word: str) -> bool:
    if not word or word.strip() == '':
        return True
    return False

def load_cut_segments(path: Path) -> dict:
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def parse_script(path: Path) -> list:
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = []
    for line in content.split('\n'):
        line = line.strip()
        if not line:
            continue
        if line.startswith('・'):
            line = line[1:].strip()
        if line:
            lines.append(line)
    return lines

def normalize(text: str) -> str:
    return (text.replace('、', '').replace('。', '').replace('！', '')
            .replace('？', '').replace('…', '').replace('"', '')
            .replace('"', '').replace('「', '').replace('」', '')
            .replace('【', '').replace('】', '').replace(' ', '')
            .replace('　', '').replace('\n', '').replace('!', '')
            .replace('?', '').replace('・', '').lower())

def source_to_output_time(source_time: float, segments: list) -> float:
    for seg in segments:
        if seg['start'] <= source_time <= seg['end']:
            offset = source_time - seg['start']
            return seg['outputStart'] + offset
    for i, seg in enumerate(segments):
        if source_time < seg['start']:
            if i == 0:
                return 0
            return segments[i-1]['outputEnd']
    if segments:
        return segments[-1]['outputEnd']
    return 0

def is_in_kept_segment(time: float, segments: list) -> bool:
    for seg in segments:
        if seg['start'] <= time <= seg['end']:
            return True
    return False

def find_anchor_matches(script_lines: list, words: list, cut_segments: list) -> dict:
    """台本の各行に対してWhisperマッチを探す（アンカーポイント用）"""
    word_texts = [normalize(w['word']) for w in words]
    anchors = {}  # line_index -> (output_start, output_end)

    word_idx = 0
    last_output_end = 0

    for line_idx, line in enumerate(script_lines):
        line_norm = normalize(line)
        if len(line_norm) < 2:
            continue

        best_match = None
        best_score = 0
        best_end_idx = None

        search_limit = min(word_idx + 400, len(words))

        for start_idx in range(word_idx, search_limit):
            combined = ''
            for end_idx in range(start_idx, min(start_idx + 50, len(words))):
                combined += word_texts[end_idx]

                if line_norm in combined:
                    source_start = words[start_idx]['start']
                    source_end = words[end_idx]['end']

                    output_start = source_to_output_time(source_start, cut_segments)

                    if is_in_kept_segment(source_start, cut_segments) and output_start >= last_output_end - 0.1:
                        score = len(line_norm) / len(combined) if combined else 0
                        if score > best_score:
                            best_score = score
                            best_match = (output_start, source_to_output_time(source_end, cut_segments))
                            best_end_idx = end_idx

                        if score > 0.7:
                            break

                if len(combined) > len(line_norm) * 2.5:
                    break

            if best_score > 0.7:
                break

        if best_match and best_score > 0.5:
            output_start, output_end = best_match
            if output_start >= 0 and output_end > output_start:
                anchors[line_idx] = (output_start + DELAY_SEC, output_end + DELAY_SEC)
                word_idx = best_end_idx + 1
                last_output_end = output_end + DELAY_SEC

    return anchors

def interpolate_all_lines(script_lines: list, anchors: dict, total_duration: float) -> list:
    """すべての台本行の時間を補間で決定"""
    results = []

    # アンカーポイントをソート
    anchor_indices = sorted(anchors.keys())

    if not anchor_indices:
        # アンカーがない場合は均等配分
        duration_per_line = total_duration / len(script_lines)
        for i, line in enumerate(script_lines):
            start = i * duration_per_line + DELAY_SEC
            end = (i + 1) * duration_per_line + DELAY_SEC
            results.append({
                'text': line,
                'start': start,
                'end': end,
                'interpolated': True
            })
        return results

    # 各行の時間を決定
    for line_idx, line in enumerate(script_lines):
        if line_idx in anchors:
            # アンカーポイントはそのまま使用
            start, end = anchors[line_idx]
            results.append({
                'text': line,
                'start': start,
                'end': end,
                'interpolated': False
            })
        else:
            # 前後のアンカーから補間
            prev_anchor_idx = None
            next_anchor_idx = None

            for a_idx in anchor_indices:
                if a_idx < line_idx:
                    prev_anchor_idx = a_idx
                elif a_idx > line_idx and next_anchor_idx is None:
                    next_anchor_idx = a_idx
                    break

            if prev_anchor_idx is not None and next_anchor_idx is not None:
                # 前後のアンカー間で補間
                prev_start, prev_end = anchors[prev_anchor_idx]
                next_start, next_end = anchors[next_anchor_idx]

                # 間にある行数
                lines_between = next_anchor_idx - prev_anchor_idx
                position = line_idx - prev_anchor_idx

                # 線形補間
                time_range = next_start - prev_end
                time_per_line = time_range / lines_between

                start = prev_end + (position - 0.5) * time_per_line
                end = prev_end + (position + 0.5) * time_per_line

            elif prev_anchor_idx is not None:
                # 前のアンカーのみ
                prev_start, prev_end = anchors[prev_anchor_idx]
                lines_after = line_idx - prev_anchor_idx

                # 平均的な字幕表示時間（約2秒）を使用
                avg_duration = 2.0
                start = prev_end + (lines_after - 1) * avg_duration
                end = start + avg_duration

            elif next_anchor_idx is not None:
                # 後のアンカーのみ
                next_start, next_end = anchors[next_anchor_idx]
                lines_before = next_anchor_idx - line_idx

                avg_duration = 2.0
                end = next_start - (lines_before - 1) * avg_duration
                start = end - avg_duration
                if start < DELAY_SEC:
                    start = DELAY_SEC

            else:
                # アンカーなし（起こりえない）
                start = DELAY_SEC
                end = DELAY_SEC + 2.0

            # 時間の妥当性チェック
            if start < DELAY_SEC:
                start = DELAY_SEC
            if end <= start:
                end = start + 1.0

            results.append({
                'text': line,
                'start': start,
                'end': end,
                'interpolated': True
            })

    return results

def fix_overlaps_and_extend(subtitles: list) -> list:
    """重複を修正し、表示時間を延長"""
    if not subtitles:
        return []

    # 開始時間でソート
    subtitles.sort(key=lambda x: x['start'])

    result = []
    for i, sub in enumerate(subtitles):
        sub_copy = sub.copy()

        # 前の字幕と重複チェック
        if result:
            if sub_copy['start'] < result[-1]['end']:
                sub_copy['start'] = result[-1]['end'] + 0.03

        # 次の字幕との間隔を確認して延長
        if i < len(subtitles) - 1:
            next_start = subtitles[i + 1]['start']
            max_end = next_start - 0.03
            if max_end > sub_copy['start'] + 0.1:
                sub_copy['end'] = max_end
        else:
            sub_copy['end'] = sub_copy['end'] + 2.0

        if sub_copy['start'] < sub_copy['end']:
            result.append(sub_copy)

    return result

def determine_style(text: str) -> str:
    if text.startswith('【') and text.endswith('】'):
        return 'gold'
    if any(k in text for k in ['危険', '間違', '失敗', '損', 'ダメ', '注意', '逆に']):
        return 'red'
    if any(k in text for k in ['稼', '収入', '万円', 'おすすめ', 'メリット', '簡単', '最短']):
        return 'gold'
    return 'normal'

def save_subtitles(subtitles: list, output_path: Path):
    result = []
    for i, sub in enumerate(subtitles):
        result.append({
            'id': str(i + 1),
            'text': sub['text'],
            'startFrame': round(sub['start'] * FPS),
            'endFrame': round(sub['end'] * FPS),
            'style': determine_style(sub['text']),
            'highlight': [],
            'animation': 'fadeOnly'
        })

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    return result

def main():
    print("=" * 60)
    print("台本ベース字幕生成（完全版v8 - 全行配置）")
    print("=" * 60)

    script_path = BASE / 'public' / 'script.txt'
    whisper_path = BASE / 'src' / 'transcripts' / 'whisper.json'
    cut_segments_path = BASE / 'src' / 'cuts' / 'cut_segments.json'
    output_path = BASE / 'src' / 'Subtitles' / 'subtitles_shifted.json'

    print(f"\n台本: {script_path}")
    script_lines = parse_script(script_path)
    print(f"  行数: {len(script_lines)}")

    print(f"\nWhisper: {whisper_path}")
    words = load_whisper_words(whisper_path)
    print(f"  ワード数（フィルタリング後）: {len(words)}")

    print(f"\nカットセグメント: {cut_segments_path}")
    cut_data = load_cut_segments(cut_segments_path)
    cut_segments = cut_data['segments']
    print(f"  セグメント数: {len(cut_segments)}")

    # 動画の総時間を取得
    total_duration = cut_segments[-1]['outputEnd'] if cut_segments else 600

    print(f"\n動画総時間: {total_duration:.1f}秒")
    print(f"遅延: {DELAY_SEC}秒")

    print("\n[Phase 1: アンカーポイント検出中...]")
    anchors = find_anchor_matches(script_lines, words, cut_segments)
    print(f"  アンカー数: {len(anchors)}/{len(script_lines)}")

    print("\n[Phase 2: 全行の時間を補間中...]")
    results = interpolate_all_lines(script_lines, anchors, total_duration)
    print(f"  補間完了: {len(results)}行")

    print("\n[Phase 3: 重複修正と表示時間延長...]")
    results = fix_overlaps_and_extend(results)
    print(f"  最終字幕数: {len(results)}")

    result = save_subtitles(results, output_path)
    print(f"\n出力: {output_path}")
    print(f"字幕数: {len(result)}")

    print("\n最初の50字幕:")
    for sub in result[:50]:
        start_sec = sub['startFrame'] / FPS
        end_sec = sub['endFrame'] / FPS
        print(f"  [{start_sec:.2f}s - {end_sec:.2f}s] {sub['text']}")

    # 統計
    interpolated_count = sum(1 for r in results if r.get('interpolated', False))
    matched_count = len(results) - interpolated_count
    print(f"\n統計:")
    print(f"  Whisperマッチ: {matched_count}")
    print(f"  補間: {interpolated_count}")
    print(f"  合計: {len(results)}")

    print("\n" + "=" * 60)
    print("完了！")
    print("=" * 60)

if __name__ == '__main__':
    main()
