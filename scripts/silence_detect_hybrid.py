#!/usr/bin/env python3
"""
ハイブリッド無音検出 - FFmpeg + Whisperワード保護

1. FFmpegでaudio_only.wav（BGMなし）の無音を検出
2. Whisperのワードタイムスタンプで発話区間を保護
3. 両方を組み合わせて最適なカットを実現
"""

import subprocess
import json
import re
from pathlib import Path

BASE = Path('/Applications/project-C')
AUDIO_PATH = BASE / 'public' / 'audio_only.wav'
WHISPER_PATH = BASE / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'

CONFIG = {
    'FPS': 30,
    # FFmpeg無音検出設定
    'SILENCE_THRESH_DB': -28,     # 無音判定閾値（dB）
    'SILENCE_MIN_DUR': 0.02,      # 最小無音長（秒）
    # Whisperワード保護
    'WORD_PADDING_BEFORE': 0.10,  # ワード開始前の保護（語頭保護）100ms
    'WORD_PADDING_AFTER': 0.06,   # ワード終了後の保護（語尾保護）60ms
    'MIN_WORD_DURATION': 0.10,    # 最小ワード長
    'MAX_WORD_DURATION': 0.4,     # 最大ワード長
    # カット設定
    'MIN_CUT_DURATION': 0.03,     # 最小カット長
    # 長い無音の特別処理（Whisperのタイムスタンプ誤りを無視）
    'LONG_SILENCE_THRESHOLD': 1.0,  # これより長い無音はFFmpegを信頼
    'LONG_SILENCE_MARGIN': 0.15,    # 長い無音の前後に残すマージン
}


def get_audio_duration() -> float:
    """音声ファイルの長さを取得"""
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration', '-of', 'csv=p=0',
           str(AUDIO_PATH)]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def detect_silence_ffmpeg() -> list:
    """FFmpegで無音区間を検出"""
    cmd = [
        'ffmpeg', '-i', str(AUDIO_PATH),
        '-af', f"silencedetect=noise={CONFIG['SILENCE_THRESH_DB']}dB:d={CONFIG['SILENCE_MIN_DUR']}",
        '-f', 'null', '-'
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    output = result.stderr

    silences = []
    silence_start = None

    for line in output.split('\n'):
        if 'silence_start:' in line:
            match = re.search(r'silence_start:\s*([\d.]+)', line)
            if match:
                silence_start = float(match.group(1))
        elif 'silence_end:' in line and silence_start is not None:
            match = re.search(r'silence_end:\s*([\d.]+)', line)
            if match:
                silence_end = float(match.group(1))
                silences.append({
                    'start': silence_start,
                    'end': silence_end,
                    'duration': silence_end - silence_start
                })
                silence_start = None

    return silences


def load_whisper_words() -> list:
    """Whisperワードを読み込み（長すぎるワードは切り詰め）"""
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                start = w['start']
                end = w['end']
                duration = end - start

                # 長すぎるワードは切り詰め（Whisperのタイムスタンプ誤差対策）
                if duration > CONFIG['MAX_WORD_DURATION']:
                    end = start + CONFIG['MAX_WORD_DURATION']

                # 短すぎるワードは延長
                if end - start < CONFIG['MIN_WORD_DURATION']:
                    end = start + CONFIG['MIN_WORD_DURATION']

                words.append({
                    'start': start,
                    'end': end,
                    'word': w.get('word', '')
                })

    return sorted(words, key=lambda x: x['start'])


def find_safe_cuts(silences: list, words: list) -> list:
    """各無音区間について、ワード保護を考慮した安全なカット区間を計算"""
    result = []
    padding_before = CONFIG['WORD_PADDING_BEFORE']
    padding_after = CONFIG['WORD_PADDING_AFTER']
    long_thresh = CONFIG['LONG_SILENCE_THRESHOLD']
    long_margin = CONFIG['LONG_SILENCE_MARGIN']

    for silence in silences:
        sil_start = silence['start']
        sil_end = silence['end']
        sil_duration = sil_end - sil_start

        # 長い無音区間の特別処理（Whisperのタイムスタンプ誤りを無視）
        if sil_duration >= long_thresh:
            # 長い無音は前後にマージンを残してほぼ全てカット
            safe_start = sil_start + long_margin
            safe_end = sil_end - long_margin

            if safe_end > safe_start + CONFIG['MIN_CUT_DURATION']:
                result.append({
                    'start': safe_start,
                    'end': safe_end,
                    'duration': safe_end - safe_start
                })
            continue

        # 通常の無音区間処理
        # この無音区間の前後のワードを見つける
        prev_word_end = 0
        next_word_start = float('inf')

        for w in words:
            # 無音開始より前に終わるワード
            if w['end'] <= sil_start:
                prev_word_end = max(prev_word_end, w['end'])
            # 無音終了より後に始まるワード
            if w['start'] >= sil_end:
                next_word_start = min(next_word_start, w['start'])
                break  # ソート済みなので最初の1つでOK

        # 無音区間内にワードがある場合は分割してカット
        words_in_silence = [w for w in words if w['start'] < sil_end and w['end'] > sil_start]

        if not words_in_silence:
            # 無音区間内にワードがない場合
            safe_start = max(sil_start, prev_word_end + padding_after)
            safe_end = min(sil_end, next_word_start - padding_before) if next_word_start < float('inf') else sil_end

            if safe_end > safe_start + CONFIG['MIN_CUT_DURATION']:
                result.append({
                    'start': safe_start,
                    'end': safe_end,
                    'duration': safe_end - safe_start
                })
        else:
            # 無音区間内にワードがある場合、ワードの前後の無音部分をカット
            current_pos = sil_start

            for w in words_in_silence:
                # ワードの前の無音部分
                safe_start = max(current_pos, prev_word_end + padding_after)
                safe_end = w['start'] - padding_before

                if safe_end > safe_start + CONFIG['MIN_CUT_DURATION']:
                    result.append({
                        'start': safe_start,
                        'end': safe_end,
                        'duration': safe_end - safe_start
                    })

                # 次のワードの前のためにprev_word_endを更新
                prev_word_end = w['end']
                current_pos = w['end']

            # 最後のワードの後の無音部分
            safe_start = max(current_pos, prev_word_end + padding_after)
            safe_end = min(sil_end, next_word_start - padding_before) if next_word_start < float('inf') else sil_end

            if safe_end > safe_start + CONFIG['MIN_CUT_DURATION']:
                result.append({
                    'start': safe_start,
                    'end': safe_end,
                    'duration': safe_end - safe_start
                })

    return result


def cuts_to_keep_segments(cuts: list, total_duration: float) -> list:
    """カット区間からキープ区間を計算"""
    if not cuts:
        return [{'start': 0, 'end': total_duration, 'duration': total_duration}]

    cuts_sorted = sorted(cuts, key=lambda x: x['start'])
    keep = []
    prev_end = 0

    for cut in cuts_sorted:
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


def merge_close_segments(segments: list, merge_gap: float = 0.02) -> list:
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


def filter_short_segments(segments: list, min_duration: float = 0.04) -> list:
    """短すぎるセグメントを除去（Remotionが1フレーム未満を処理できないため）"""
    return [s for s in segments if s['duration'] >= min_duration]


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


def calc_cut_regions(segments: list, total_dur: float) -> list:
    """キープセグメントからカット区間を再計算"""
    cuts = []
    prev_end = 0
    for seg in segments:
        if seg['start'] > prev_end + 0.01:
            cuts.append({
                'start': round(prev_end, 4),
                'end': round(seg['start'], 4),
                'duration': round(seg['start'] - prev_end, 4)
            })
        prev_end = seg['end']
    if prev_end < total_dur - 0.01:
        cuts.append({
            'start': round(prev_end, 4),
            'end': round(total_dur, 4),
            'duration': round(total_dur - prev_end, 4)
        })
    return cuts


def main():
    print("=" * 60)
    print("ハイブリッド無音検出（FFmpeg + Whisperワード保護）")
    print("=" * 60)

    total_duration = get_audio_duration()
    print(f"\n音声長: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")

    # 1. FFmpegで無音検出
    print(f"\n[1] FFmpeg無音検出（閾値: {CONFIG['SILENCE_THRESH_DB']}dB）...")
    silences = detect_silence_ffmpeg()
    print(f"    検出された無音区間: {len(silences)}個")
    if silences:
        total_silence = sum(s['duration'] for s in silences)
        print(f"    合計無音時間: {total_silence:.1f}秒 ({total_silence/total_duration*100:.1f}%)")

    # 2. Whisperワード読み込み
    print(f"\n[2] Whisperワード読み込み...")
    words = load_whisper_words()
    print(f"    ワード数: {len(words)}")
    print(f"    保護パディング: 前{CONFIG['WORD_PADDING_BEFORE']*1000:.0f}ms / 後{CONFIG['WORD_PADDING_AFTER']*1000:.0f}ms")

    # 3. 安全なカット区間を計算（各無音を個別にワード保護と照合）
    print(f"\n[3] 安全なカット区間を計算...")
    cuttable = find_safe_cuts(silences, words)
    print(f"    カット可能区間: {len(cuttable)}個")
    if cuttable:
        total_cuttable = sum(c['duration'] for c in cuttable)
        print(f"    カット可能時間: {total_cuttable:.1f}秒 ({total_cuttable/total_duration*100:.1f}%)")

    # 4. キープ区間計算
    print(f"\n[4] キープ区間計算...")
    keep_segments = cuts_to_keep_segments(cuttable, total_duration)
    keep_segments = merge_close_segments(keep_segments)
    keep_segments = filter_short_segments(keep_segments, min_duration=0.04)  # 最低1フレーム以上
    print(f"    セグメント: {len(keep_segments)}")

    # タイムライン追加
    final_segments = add_output_timeline(keep_segments)
    cut_regions = calc_cut_regions(final_segments, total_duration)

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

    # 紹介します付近のデバッグ
    print(f"\n=== 紹介します付近（38-50秒）===")
    print("ワード:")
    for w in words:
        if 35 <= w['start'] <= 55 or 35 <= w['end'] <= 55:
            print(f"  [{w['start']:.2f}s - {w['end']:.2f}s] '{w['word']}'")

    print("\n無音区間（FFmpeg検出）:")
    for s in silences:
        if 35 <= s['start'] <= 55 or 35 <= s['end'] <= 55:
            print(f"  [{s['start']:.2f}s - {s['end']:.2f}s] ({s['duration']:.2f}s)")

    print("\nカット区間:")
    for c in cuttable:
        if 35 <= c['start'] <= 55 or 35 <= c['end'] <= 55:
            print(f"  [{c['start']:.2f}s - {c['end']:.2f}s] ({c['duration']:.2f}s)")

    print("\nKEEP:")
    for seg in final_segments:
        if 35 <= seg['start'] <= 55 or 35 <= seg['end'] <= 55:
            print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s] → 出力[{seg['outputStart']:.2f}s]")

    print("\n完了！")


if __name__ == '__main__':
    main()
