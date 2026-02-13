#!/usr/bin/env python3
"""
字幕時間シフト（Remap）処理

cut_segments.json の有効区間に基づいて、
字幕のタイミングをカット後の時間軸に変換する。
"""

import json
from pathlib import Path

# 設定
FPS = 30
CUT_SEGMENTS_JSON = Path("src/cuts/cut_segments.json")
SUBTITLES_JSON = Path("src/subtitles/subtitles.json")
OUTPUT_JSON = Path("src/subtitles/subtitles_shifted.json")
OUTPUT_TS = Path("src/Subtitles/subtitleDataShifted.ts")


def load_cut_segments():
    """カットセグメントを読み込み"""
    with open(CUT_SEGMENTS_JSON, 'r', encoding='utf-8') as f:
        data = json.load(f)
    return data['segments']


def load_subtitles():
    """字幕データを読み込み"""
    with open(SUBTITLES_JSON, 'r', encoding='utf-8') as f:
        return json.load(f)


def build_time_mapping(cut_segments):
    """
    元の時間 → カット後の時間のマッピングを構築

    Returns:
        segments: 各有効区間の情報（元の開始/終了、カット後の開始/終了）
        total_cut_before: 各区間の前に削除された時間の累積
    """
    mapping = []
    accumulated_cut = 0  # これまでに削除された時間の累計
    output_time = 0      # カット後の時間軸での現在位置

    for seg in cut_segments:
        # この区間の前に削除された時間
        if mapping:
            prev_end = mapping[-1]['original_end']
            gap = seg['start'] - prev_end
            accumulated_cut += gap

        duration = seg['end'] - seg['start']

        mapping.append({
            'original_start': seg['start'],
            'original_end': seg['end'],
            'shifted_start': output_time,
            'shifted_end': output_time + duration,
            'accumulated_cut': accumulated_cut
        })

        output_time += duration

    return mapping


def original_time_to_shifted(original_time, mapping):
    """
    元の時間をカット後の時間に変換

    Args:
        original_time: 元の動画での時間（秒）
        mapping: 時間マッピング情報

    Returns:
        (shifted_time, is_valid): カット後の時間と、有効区間内かどうか
    """
    for seg in mapping:
        if seg['original_start'] <= original_time <= seg['original_end']:
            # この区間内にある
            offset_in_segment = original_time - seg['original_start']
            shifted_time = seg['shifted_start'] + offset_in_segment
            return shifted_time, True

    # どの有効区間にもない（削除された区間）
    return None, False


def shift_subtitles(subtitles, mapping):
    """
    字幕データの時間をシフト

    - 削除された区間にある字幕は除去
    - 有効区間にある字幕は時間を前倒し
    """
    shifted = []
    removed_count = 0
    shifted_count = 0

    for sub in subtitles:
        # フレームを秒に変換
        original_start_sec = sub['startFrame'] / FPS
        original_end_sec = sub['endFrame'] / FPS

        # 開始位置をシフト
        shifted_start, start_valid = original_time_to_shifted(original_start_sec, mapping)
        shifted_end, end_valid = original_time_to_shifted(original_end_sec, mapping)

        if not start_valid:
            # 字幕の開始位置が削除区間にある
            removed_count += 1
            continue

        if not end_valid:
            # 終了位置が削除区間にある場合、有効区間の終端まで
            for seg in mapping:
                if seg['original_start'] <= original_start_sec <= seg['original_end']:
                    shifted_end = seg['shifted_end']
                    break

        # フレームに戻す
        new_start_frame = int(shifted_start * FPS)
        new_end_frame = int(shifted_end * FPS)

        # 最低1フレームを保証
        if new_end_frame <= new_start_frame:
            new_end_frame = new_start_frame + 1

        shifted.append({
            **sub,
            'startFrame': new_start_frame,
            'endFrame': new_end_frame,
            # デバッグ用: 元の時間も保持
            '_original_startFrame': sub['startFrame'],
            '_original_endFrame': sub['endFrame']
        })
        shifted_count += 1

    return shifted, removed_count, shifted_count


def generate_typescript(subtitles):
    """TypeScript出力"""
    lines = [
        "import type { SubtitleSegment } from './types';",
        "",
        "// ジャンプカット後の時間軸に調整済み",
        "export const subtitleDataShifted: SubtitleSegment[] = ["
    ]

    for sub in subtitles:
        # デバッグ用フィールドを除外
        clean_sub = {k: v for k, v in sub.items() if not k.startswith('_')}
        lines.append(f"  {{")
        lines.append(f"    id: '{clean_sub['id']}',")
        lines.append(f"    text: {json.dumps(clean_sub['text'], ensure_ascii=False)},")
        lines.append(f"    startFrame: {clean_sub['startFrame']},")
        lines.append(f"    endFrame: {clean_sub['endFrame']},")
        lines.append(f"    style: '{clean_sub.get('style', 'normal')}',")
        lines.append(f"    highlight: {json.dumps(clean_sub.get('highlight', []))},")
        lines.append(f"    animation: '{clean_sub.get('animation', 'fadeOnly')}'")
        lines.append(f"  }},")

    lines.append("];")
    lines.append("")

    return "\n".join(lines)


def main():
    print("=" * 60)
    print("字幕時間シフト（Remap）処理")
    print("=" * 60)

    # データ読み込み
    print("\n[1] データ読み込み中...")
    cut_segments = load_cut_segments()
    subtitles = load_subtitles()

    print(f"  カットセグメント数: {len(cut_segments)}")
    print(f"  字幕数: {len(subtitles)}")

    # 時間マッピング構築
    print("\n[2] 時間マッピング構築中...")
    mapping = build_time_mapping(cut_segments)

    # 統計
    original_duration = cut_segments[-1]['end']
    shifted_duration = mapping[-1]['shifted_end']
    total_cut = original_duration - shifted_duration

    print(f"  元の長さ: {original_duration:.2f}秒")
    print(f"  カット後: {shifted_duration:.2f}秒")
    print(f"  削除時間: {total_cut:.2f}秒 ({total_cut/original_duration*100:.1f}%)")

    # 字幕シフト
    print("\n[3] 字幕時間シフト中...")
    shifted_subtitles, removed, shifted = shift_subtitles(subtitles, mapping)

    print(f"  シフト済み: {shifted}件")
    print(f"  削除（無音区間）: {removed}件")

    # JSON出力
    print(f"\n[4] 保存中...")

    # デバッグ用フィールドを除外してJSON保存
    clean_subtitles = []
    for sub in shifted_subtitles:
        clean_sub = {k: v for k, v in sub.items() if not k.startswith('_')}
        clean_subtitles.append(clean_sub)

    OUTPUT_JSON.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_JSON, 'w', encoding='utf-8') as f:
        json.dump(clean_subtitles, f, ensure_ascii=False, indent=2)
    print(f"  JSON: {OUTPUT_JSON}")

    # TypeScript出力
    ts_content = generate_typescript(shifted_subtitles)
    with open(OUTPUT_TS, 'w', encoding='utf-8') as f:
        f.write(ts_content)
    print(f"  TypeScript: {OUTPUT_TS}")

    # サンプル出力
    print("\n最初の10件の変換結果:")
    for sub in shifted_subtitles[:10]:
        orig_start = sub['_original_startFrame'] / FPS
        new_start = sub['startFrame'] / FPS
        shift = orig_start - new_start
        print(f"  [{orig_start:6.2f}s → {new_start:6.2f}s] (shift: -{shift:.2f}s) {sub['text'][:20]}")

    print("\n完了！")


if __name__ == "__main__":
    main()
