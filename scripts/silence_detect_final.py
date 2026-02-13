#!/usr/bin/env python3
"""
最終版無音検出スクリプト

戦略:
1. FFmpegで無音を検出（-55dB以下、0.3秒以上）
2. Whisperワードがある区間は保護（カットしない）
3. 長すぎるWhisperワード（0.5秒以上）は無視
4. 結果として「本当の無音」のみをカット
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
    # FFmpeg無音検出
    'SILENCE_THRESHOLD': -55,  # dB
    'SILENCE_DURATION': 0.3,   # 秒
    # Whisper保護
    'MAX_WORD_DURATION': 0.5,  # これより長いワードは無視
    'WORD_PADDING': 0.1,       # ワード前後の保護マージン
    # カット
    'KEEP_BEFORE': 0.08,       # 無音開始後に残す時間
    'KEEP_AFTER': 0.08,        # 無音終了前に残す時間
    # マージ
    'MERGE_GAP': 0.05,
}


def get_video_duration() -> float:
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0', str(VIDEO_PATH)]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def detect_silence_ffmpeg() -> list:
    """FFmpegで無音区間を検出"""
    print(f"\n[1] FFmpeg無音検出...")
    print(f"    閾値: {CONFIG['SILENCE_THRESHOLD']}dB, 継続: {CONFIG['SILENCE_DURATION']}秒")

    cmd = [
        'ffmpeg', '-i', str(VIDEO_PATH),
        '-af', f'silencedetect=noise={CONFIG["SILENCE_THRESHOLD"]}dB:d={CONFIG["SILENCE_DURATION"]}',
        '-f', 'null', '-'
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)

    silence_regions = []
    current_start = None

    for line in result.stderr.split('\n'):
        if 'silence_start:' in line:
            match = re.search(r'silence_start:\s*([\d.]+)', line)
            if match:
                current_start = float(match.group(1))
        elif 'silence_end:' in line and current_start is not None:
            match = re.search(r'silence_end:\s*([\d.]+)', line)
            if match:
                silence_regions.append({
                    'start': current_start,
                    'end': float(match.group(1))
                })
                current_start = None

    if current_start is not None:
        silence_regions.append({'start': current_start, 'end': get_video_duration()})

    print(f"    検出: {len(silence_regions)}区間")
    return silence_regions


def load_whisper_words() -> list:
    """Whisperワードを読み込み、長すぎるワードを切り詰め"""
    print(f"\n[2] Whisperワード読み込み...")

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

                # パディング適用
                words.append({
                    'start': max(0, start - CONFIG['WORD_PADDING']),
                    'end': end + CONFIG['WORD_PADDING'],
                })

    words.sort(key=lambda x: x['start'])
    print(f"    ワード数: {len(words)}, 切り詰め: {truncated}")
    return words


def merge_word_regions(words: list) -> list:
    """ワード区間をマージして発話区間を作成"""
    if not words:
        return []

    merged = [words[0].copy()]
    for w in words[1:]:
        if w['start'] <= merged[-1]['end']:
            merged[-1]['end'] = max(merged[-1]['end'], w['end'])
        else:
            merged.append(w.copy())

    return merged


def subtract_speech_from_silence(silence_regions: list, speech_regions: list) -> list:
    """無音区間から発話区間を除外"""
    print(f"\n[3] 発話区間を無音から除外...")

    if not silence_regions:
        return []
    if not speech_regions:
        return silence_regions

    result = []

    for silence in silence_regions:
        remaining = [{'start': silence['start'], 'end': silence['end']}]

        for speech in speech_regions:
            new_remaining = []
            for r in remaining:
                if speech['end'] <= r['start'] or speech['start'] >= r['end']:
                    new_remaining.append(r)
                else:
                    if speech['start'] > r['start']:
                        new_remaining.append({'start': r['start'], 'end': speech['start']})
                    if speech['end'] < r['end']:
                        new_remaining.append({'start': speech['end'], 'end': r['end']})
            remaining = new_remaining

        result.extend(remaining)

    # 短い無音を除外
    result = [r for r in result if r['end'] - r['start'] >= CONFIG['SILENCE_DURATION']]

    print(f"    フィルタ後: {len(result)}区間")
    return result


def trim_silence(silence_regions: list) -> list:
    """無音区間の前後を少し残す"""
    trimmed = []
    for s in silence_regions:
        new_start = s['start'] + CONFIG['KEEP_BEFORE']
        new_end = s['end'] - CONFIG['KEEP_AFTER']
        if new_end > new_start:
            trimmed.append({
                'start': new_start,
                'end': new_end,
                'duration': new_end - new_start
            })
    return trimmed


def silence_to_keep(silence_regions: list, total_duration: float) -> list:
    """無音区間からキープ区間を計算"""
    if not silence_regions:
        return [{'start': 0, 'end': total_duration, 'duration': total_duration}]

    silence_sorted = sorted(silence_regions, key=lambda x: x['start'])
    keep = []
    prev_end = 0

    for silence in silence_sorted:
        if silence['start'] > prev_end:
            keep.append({
                'start': prev_end,
                'end': silence['start'],
                'duration': silence['start'] - prev_end
            })
        prev_end = max(prev_end, silence['end'])

    if prev_end < total_duration:
        keep.append({
            'start': prev_end,
            'end': total_duration,
            'duration': total_duration - prev_end
        })

    return keep


def merge_segments(segments: list) -> list:
    """近接セグメントをマージ"""
    if not segments:
        return []

    merged = [segments[0].copy()]
    for seg in segments[1:]:
        gap = seg['start'] - merged[-1]['end']
        if gap <= CONFIG['MERGE_GAP']:
            merged[-1]['end'] = seg['end']
            merged[-1]['duration'] = merged[-1]['end'] - merged[-1]['start']
        else:
            merged.append(seg.copy())

    for seg in merged:
        seg['start'] = round(seg['start'], 4)
        seg['end'] = round(seg['end'], 4)
        seg['duration'] = round(seg['end'] - seg['start'], 4)

    return merged


def add_output_timeline(segments: list) -> list:
    """出力タイムライン情報を追加"""
    output_time = 0
    output_frame = 0
    result = []

    for i, seg in enumerate(segments):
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


def calc_cut_regions(segments: list, total_dur: float) -> list:
    """カット区間を計算"""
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
    print("最終版無音検出（FFmpeg + Whisper保護）")
    print("=" * 60)

    total_duration = get_video_duration()
    print(f"\n動画長: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")

    # FFmpeg無音検出
    silence_ffmpeg = detect_silence_ffmpeg()
    if silence_ffmpeg:
        total_silence = sum(s['end'] - s['start'] for s in silence_ffmpeg)
        print(f"    合計: {total_silence:.1f}秒 ({total_silence/total_duration*100:.1f}%)")

    # Whisperワード読み込み
    words = load_whisper_words()

    # ワード区間をマージ
    speech_regions = merge_word_regions(words)
    print(f"    発話区間: {len(speech_regions)}")

    # 無音から発話を除外
    filtered_silence = subtract_speech_from_silence(silence_ffmpeg, speech_regions)

    if filtered_silence:
        filtered_total = sum(s['end'] - s['start'] for s in filtered_silence)
        print(f"    カット対象: {filtered_total:.1f}秒 ({filtered_total/total_duration*100:.1f}%)")

    # 無音区間をトリム
    print(f"\n[4] 無音区間をトリム...")
    trimmed = trim_silence(filtered_silence)
    print(f"    トリム後: {len(trimmed)}区間")

    # キープ区間計算
    print(f"\n[5] キープ区間計算...")
    keep_segs = silence_to_keep(trimmed, total_duration)

    # マージ
    print(f"\n[6] セグメントマージ...")
    final_segs = merge_segments(keep_segs)
    print(f"    最終セグメント: {len(final_segs)}")

    # タイムライン追加
    final_segs = add_output_timeline(final_segs)
    cut_regions = calc_cut_regions(final_segs, total_duration)

    # 統計
    kept = sum(s['duration'] for s in final_segs)
    cut = total_duration - kept
    pct = cut / total_duration * 100

    print(f"\n[統計]")
    print(f"  元: {total_duration:.1f}秒 → カット後: {kept:.1f}秒")
    print(f"  削減: {cut:.1f}秒 ({pct:.1f}%)")
    print(f"  出力フレーム: {final_segs[-1]['outputEndFrame'] if final_segs else 0}")

    # 出力
    output = {
        'segments': final_segs,
        'cutRegions': cut_regions,
        'stats': {
            'original_duration_sec': round(total_duration, 4),
            'kept_duration_sec': round(kept, 4),
            'cut_duration_sec': round(cut, 4),
            'cut_percentage': round(pct, 2),
            'segment_count': len(final_segs),
            'cut_region_count': len(cut_regions),
            'total_output_frames': final_segs[-1]['outputEndFrame'] if final_segs else 0,
        },
        'config': CONFIG,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n[出力] {OUTPUT_PATH}")

    # 35-50秒付近のセグメントを確認
    print(f"\n35-50秒付近のセグメント:")
    for seg in final_segs:
        if 30 <= seg['start'] <= 55 or 30 <= seg['end'] <= 55:
            print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s] → [{seg['outputStart']:.2f}s - {seg['outputEnd']:.2f}s]")

    print(f"\n35-50秒付近のカット区間:")
    for cut in cut_regions:
        if 30 <= cut['start'] <= 55 or 30 <= cut['end'] <= 55:
            print(f"  [{cut['start']:.2f}s - {cut['end']:.2f}s] ({cut['duration']:.2f}s)")

    print("\n完了！")


if __name__ == '__main__':
    main()
