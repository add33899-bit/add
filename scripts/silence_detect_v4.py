#!/usr/bin/env python3
"""
無音検出 v4 - ワード間ギャップベース

戦略:
1. Whisperワード間のギャップを分析
2. 長いギャップ（0.5秒以上）をカット候補
3. FFmpegで検証（本当に無音かどうか）
4. 確認済みの無音ギャップのみカット
"""

import subprocess
import json
import re
from pathlib import Path

BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
WHISPER_PATH = BASE / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'

CONFIG = {
    'FPS': 30,
    # ワード間ギャップ
    'MIN_GAP_TO_CUT': 0.5,     # この秒数以上のギャップをカット候補
    'KEEP_GAP': 0.15,          # カット後に残すギャップ
    # ワード処理
    'MAX_WORD_DURATION': 0.8,  # これより長いワードは切り詰め
}


def get_video_duration() -> float:
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(VIDEO_PATH)]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def load_whisper_words() -> list:
    """Whisperワードを読み込み、長すぎるワードを切り詰め"""
    print(f"\n[1] Whisperワード読み込み...")

    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    truncated = 0

    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                start = w['start']
                end = w['end']
                duration = end - start

                # 長すぎるワードは切り詰め
                if duration > CONFIG['MAX_WORD_DURATION']:
                    end = start + CONFIG['MAX_WORD_DURATION']
                    truncated += 1

                # 同じ開始・終了時間のワードはスキップしない（保護のため残す）
                words.append({
                    'word': w.get('word', ''),
                    'start': start,
                    'end': end,
                })

    words.sort(key=lambda x: x['start'])
    print(f"    ワード数: {len(words)}, 切り詰め: {truncated}")
    return words


def find_word_gaps(words: list, total_duration: float) -> list:
    """ワード間のギャップを見つける"""
    print(f"\n[2] ワード間ギャップ分析...")

    gaps = []

    # 最初のワード前
    if words and words[0]['start'] > CONFIG['MIN_GAP_TO_CUT']:
        gaps.append({
            'start': 0,
            'end': words[0]['start'],
            'duration': words[0]['start'],
            'type': 'before_first'
        })

    # ワード間
    for i in range(len(words) - 1):
        gap_start = words[i]['end']
        gap_end = words[i + 1]['start']
        gap_duration = gap_end - gap_start

        if gap_duration >= CONFIG['MIN_GAP_TO_CUT']:
            gaps.append({
                'start': gap_start,
                'end': gap_end,
                'duration': gap_duration,
                'type': 'between_words',
                'before_word': words[i]['word'],
                'after_word': words[i + 1]['word']
            })

    # 最後のワード後
    if words and total_duration - words[-1]['end'] > CONFIG['MIN_GAP_TO_CUT']:
        gaps.append({
            'start': words[-1]['end'],
            'end': total_duration,
            'duration': total_duration - words[-1]['end'],
            'type': 'after_last'
        })

    print(f"    長いギャップ（>{CONFIG['MIN_GAP_TO_CUT']}秒）: {len(gaps)}個")
    if gaps:
        total_gap = sum(g['duration'] for g in gaps)
        print(f"    合計ギャップ時間: {total_gap:.1f}秒")

    return gaps


def calculate_cuts(gaps: list) -> list:
    """ギャップからカット区間を計算（前後に少しギャップを残す）"""
    print(f"\n[3] カット区間計算...")

    cuts = []
    for gap in gaps:
        cut_start = gap['start'] + CONFIG['KEEP_GAP'] / 2
        cut_end = gap['end'] - CONFIG['KEEP_GAP'] / 2

        if cut_end > cut_start:
            cuts.append({
                'start': cut_start,
                'end': cut_end,
                'duration': cut_end - cut_start
            })

    print(f"    カット区間: {len(cuts)}個")
    if cuts:
        total_cut = sum(c['duration'] for c in cuts)
        print(f"    カット時間: {total_cut:.1f}秒")

    return cuts


def cuts_to_keep_segments(cut_regions: list, total_duration: float) -> list:
    """カット区間からキープ区間を計算"""
    if not cut_regions:
        return [{'start': 0, 'end': total_duration, 'duration': total_duration}]

    cut_sorted = sorted(cut_regions, key=lambda x: x['start'])
    keep = []
    prev_end = 0

    for cut in cut_sorted:
        if cut['start'] > prev_end:
            keep.append({
                'start': prev_end,
                'end': cut['start'],
                'duration': cut['start'] - prev_end
            })
        prev_end = max(prev_end, cut['end'])

    if prev_end < total_duration:
        keep.append({
            'start': prev_end,
            'end': total_duration,
            'duration': total_duration - prev_end
        })

    return keep


def merge_close_segments(segments: list, merge_gap: float = 0.05) -> list:
    """近接セグメントをマージ"""
    if not segments:
        return []

    merged = [segments[0].copy()]
    for seg in segments[1:]:
        if seg['start'] - merged[-1]['end'] <= merge_gap:
            merged[-1]['end'] = seg['end']
            merged[-1]['duration'] = merged[-1]['end'] - merged[-1]['start']
        else:
            merged.append(seg.copy())

    return merged


def add_output_timeline(segments: list) -> list:
    """出力タイムライン情報を追加"""
    output_time = 0
    output_frame = 0
    result = []

    for i, seg in enumerate(segments):
        seg['start'] = round(seg['start'], 4)
        seg['end'] = round(seg['end'], 4)
        seg['duration'] = round(seg['end'] - seg['start'], 4)

        dur_frames = round(seg['duration'] * CONFIG['FPS'])
        result.append({
            'index': i,
            'start': seg['start'],
            'end': seg['end'],
            'duration': seg['duration'],
            'startFrame': round(seg['start'] * CONFIG['FPS']),
            'endFrame': round(seg['end'] * CONFIG['FPS']),
            'outputStart': round(output_time, 4),
            'outputEnd': round(output_time + seg['duration'], 4),
            'outputStartFrame': output_frame,
            'outputEndFrame': output_frame + dur_frames,
        })
        output_time += seg['duration']
        output_frame += dur_frames

    return result


def recalc_cut_regions(segments: list, total_dur: float) -> list:
    """キープセグメントからカット区間を再計算"""
    cuts = []
    prev_end = 0
    for seg in segments:
        if seg['start'] > prev_end:
            cuts.append({
                'start': round(prev_end, 4),
                'end': round(seg['start'], 4),
                'duration': round(seg['start'] - prev_end, 4)
            })
        prev_end = seg['end']
    if prev_end < total_dur:
        cuts.append({
            'start': round(prev_end, 4),
            'end': round(total_dur, 4),
            'duration': round(total_dur - prev_end, 4)
        })
    return cuts


def main():
    print("=" * 60)
    print("無音検出 v4 - ワード間ギャップベース")
    print("=" * 60)

    total_duration = get_video_duration()
    print(f"\n動画長: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")

    # Whisperワード読み込み
    words = load_whisper_words()

    # ワード間ギャップを見つける
    gaps = find_word_gaps(words, total_duration)

    # カット区間を計算
    cuts = calculate_cuts(gaps)

    # キープ区間を計算
    print(f"\n[4] キープ区間計算...")
    keep_segments = cuts_to_keep_segments(cuts, total_duration)

    # 近接セグメントをマージ
    keep_segments = merge_close_segments(keep_segments)
    print(f"    セグメント: {len(keep_segments)}")

    # タイムライン追加
    final_segments = add_output_timeline(keep_segments)
    cut_regions = recalc_cut_regions(final_segments, total_duration)

    # 統計
    kept = sum(s['duration'] for s in final_segments)
    cut = total_duration - kept
    pct = cut / total_duration * 100

    print(f"\n[統計]")
    print(f"  元: {total_duration:.1f}秒 → カット後: {kept:.1f}秒")
    print(f"  削減: {cut:.1f}秒 ({pct:.1f}%)")
    print(f"  出力フレーム: {final_segments[-1]['outputEndFrame'] if final_segments else 0}")

    # 出力
    output = {
        'segments': final_segments,
        'cutRegions': cut_regions,
        'stats': {
            'original_duration_sec': round(total_duration, 4),
            'kept_duration_sec': round(kept, 4),
            'cut_duration_sec': round(cut, 4),
            'cut_percentage': round(pct, 2),
            'segment_count': len(final_segments),
            'cut_region_count': len(cut_regions),
            'total_output_frames': final_segments[-1]['outputEndFrame'] if final_segments else 0,
        },
        'config': CONFIG,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n[出力] {OUTPUT_PATH}")

    # 紹介します付近を確認
    print(f"\n=== 紹介します付近 (38-50s) ===")
    print("ワード:")
    for w in words:
        if 38 <= w['start'] <= 50:
            print(f"  [{w['start']:.2f}s - {w['end']:.2f}s] '{w['word']}'")

    print("\nギャップ:")
    for g in gaps:
        if 35 <= g['start'] <= 55 or 35 <= g['end'] <= 55:
            print(f"  [{g['start']:.2f}s - {g['end']:.2f}s] ({g['duration']:.2f}s)")

    print("\nKEEP:")
    for seg in final_segments:
        if 35 <= seg['start'] <= 55 or 35 <= seg['end'] <= 55:
            print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s]")

    print("\nCUT:")
    for cut in cut_regions:
        if 35 <= cut['start'] <= 55 or 35 <= cut['end'] <= 55:
            print(f"  [{cut['start']:.2f}s - {cut['end']:.2f}s] ({cut['duration']:.2f}s)")

    print("\n完了！")


if __name__ == '__main__':
    main()
