#!/usr/bin/env python3
"""
ジェットカット ワークフロー

使い方:
1. 無音検出 → cut_segments.json 生成
   python scripts/jetcut_workflow.py detect

2. Remotionプレビュー起動
   python scripts/jetcut_workflow.py preview

3. 最終レンダリング（FFmpeg）
   python scripts/jetcut_workflow.py render

設定を調整する場合は CONFIG を編集してください。
"""

import json
import subprocess
import sys
import tempfile
import re
from pathlib import Path

BASE = Path('/Applications/project-C')
AUDIO_PATH = BASE / 'public' / 'audio_only.wav'
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
WHISPER_PATH = BASE / 'src' / 'transcripts' / 'whisper.json'
OUTPUT_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'
FINAL_OUTPUT = BASE / 'out' / 'full_jetcut_accurate.mp4'

# ===== ベストプラクティス設定（2026-01-23確定）=====
# この設定で削減率64.7%（44.5分→15.7分）を達成
# 語頭・語尾を保護しつつ、無音を最大限カット
# ⚠️ この設定を変更しないこと！
CONFIG = {
    'FPS': 30,
    # FFmpeg無音検出（最適設定）
    'SILENCE_THRESH_DB': -50,     # -50dB（最適値、これより厳しくすると逆効果）
    'SILENCE_MIN_DUR': 0.003,     # 3ms（最適値、これより短いと細かすぎる）
    # Whisperワード保護（語頭・語尾は保護）
    'WORD_PADDING_BEFORE': 0.005, # 語頭保護 5ms（絶対変更禁止）
    'WORD_PADDING_AFTER': 0.005,  # 語尾保護 5ms（絶対変更禁止）
    'MIN_WORD_DURATION': 0.04,    # 最小単語長
    'MAX_WORD_DURATION': 0.18,    # 最大単語長（Whisper誤検出対策）
    # カット設定
    'MIN_CUT_DURATION': 0.002,    # 最小カット長
    # 長い無音の特別処理
    'LONG_SILENCE_THRESHOLD': 0.7,  # 700ms以上は長い無音として扱う
    'LONG_SILENCE_MARGIN': 0.01,  # 長い無音の両端マージン
}


def get_audio_duration() -> float:
    cmd = ['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration',
           '-of', 'csv=p=0', str(AUDIO_PATH)]
    return float(subprocess.run(cmd, capture_output=True, text=True).stdout.strip())


def detect_silence_ffmpeg() -> list:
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
                silences.append({
                    'start': silence_start,
                    'end': float(match.group(1)),
                    'duration': float(match.group(1)) - silence_start
                })
                silence_start = None

    return silences


def load_whisper_words() -> list:
    with open(WHISPER_PATH, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                start = w['start']
                end = w['end']
                duration = end - start

                if duration > CONFIG['MAX_WORD_DURATION']:
                    end = start + CONFIG['MAX_WORD_DURATION']
                if end - start < CONFIG['MIN_WORD_DURATION']:
                    end = start + CONFIG['MIN_WORD_DURATION']

                words.append({'start': start, 'end': end, 'word': w.get('word', '')})

    return sorted(words, key=lambda x: x['start'])


def find_safe_cuts(silences: list, words: list) -> list:
    result = []
    padding_before = CONFIG['WORD_PADDING_BEFORE']
    padding_after = CONFIG['WORD_PADDING_AFTER']
    long_thresh = CONFIG['LONG_SILENCE_THRESHOLD']
    long_margin = CONFIG['LONG_SILENCE_MARGIN']

    for silence in silences:
        sil_start = silence['start']
        sil_end = silence['end']
        sil_duration = sil_end - sil_start

        if sil_duration >= long_thresh:
            safe_start = sil_start + long_margin
            safe_end = sil_end - long_margin
            if safe_end > safe_start + CONFIG['MIN_CUT_DURATION']:
                result.append({'start': safe_start, 'end': safe_end, 'duration': safe_end - safe_start})
            continue

        prev_word_end = 0
        next_word_start = float('inf')

        for w in words:
            if w['end'] <= sil_start:
                prev_word_end = max(prev_word_end, w['end'])
            if w['start'] >= sil_end:
                next_word_start = min(next_word_start, w['start'])
                break

        words_in_silence = [w for w in words if w['start'] < sil_end and w['end'] > sil_start]

        if not words_in_silence:
            safe_start = max(sil_start, prev_word_end + padding_after)
            safe_end = min(sil_end, next_word_start - padding_before) if next_word_start < float('inf') else sil_end
            if safe_end > safe_start + CONFIG['MIN_CUT_DURATION']:
                result.append({'start': safe_start, 'end': safe_end, 'duration': safe_end - safe_start})
        else:
            current_pos = sil_start
            for w in words_in_silence:
                safe_start = max(current_pos, prev_word_end + padding_after)
                safe_end = w['start'] - padding_before
                if safe_end > safe_start + CONFIG['MIN_CUT_DURATION']:
                    result.append({'start': safe_start, 'end': safe_end, 'duration': safe_end - safe_start})
                prev_word_end = w['end']
                current_pos = w['end']
            safe_start = max(current_pos, prev_word_end + padding_after)
            safe_end = min(sil_end, next_word_start - padding_before) if next_word_start < float('inf') else sil_end
            if safe_end > safe_start + CONFIG['MIN_CUT_DURATION']:
                result.append({'start': safe_start, 'end': safe_end, 'duration': safe_end - safe_start})

    return result


def cuts_to_keep_segments(cuts: list, total_duration: float) -> list:
    if not cuts:
        return [{'start': 0, 'end': total_duration, 'duration': total_duration}]

    cuts_sorted = sorted(cuts, key=lambda x: x['start'])
    keep = []
    prev_end = 0

    for cut in cuts_sorted:
        if cut['start'] > prev_end:
            keep.append({'start': prev_end, 'end': cut['start'], 'duration': cut['start'] - prev_end})
        prev_end = max(prev_end, cut['end'])

    if prev_end < total_duration:
        keep.append({'start': prev_end, 'end': total_duration, 'duration': total_duration - prev_end})

    return keep


def merge_close_segments(segments: list, merge_gap: float = 0.02) -> list:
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
    return [s for s in segments if s['duration'] >= min_duration]


def add_output_timeline(segments: list) -> list:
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


def run_detect():
    """無音検出を実行してcut_segments.jsonを生成"""
    print("=" * 60)
    print("ジェットカット - 無音検出")
    print("=" * 60)

    total_duration = get_audio_duration()
    print(f"\n音声長: {total_duration:.1f}秒 ({total_duration/60:.1f}分)")

    print(f"\n[1/4] FFmpeg無音検出...")
    silences = detect_silence_ffmpeg()
    print(f"      検出: {len(silences)}個")

    print(f"\n[2/4] Whisperワード読み込み...")
    words = load_whisper_words()
    print(f"      ワード数: {len(words)}")

    print(f"\n[3/4] 安全なカット区間計算...")
    cuttable = find_safe_cuts(silences, words)
    print(f"      カット可能: {len(cuttable)}個")

    print(f"\n[4/4] セグメント生成...")
    keep_segments = cuts_to_keep_segments(cuttable, total_duration)
    keep_segments = merge_close_segments(keep_segments)
    keep_segments = filter_short_segments(keep_segments, min_duration=0.04)
    final_segments = add_output_timeline(keep_segments)

    kept = sum(s['duration'] for s in final_segments)
    cut = total_duration - kept
    pct = cut / total_duration * 100

    output = {
        'segments': final_segments,
        'stats': {
            'original_duration_sec': round(total_duration, 4),
            'kept_duration_sec': round(kept, 4),
            'cut_duration_sec': round(cut, 4),
            'cut_percentage': round(pct, 2),
            'segment_count': len(final_segments),
            'total_output_frames': final_segments[-1]['outputEndFrame'] if final_segments else 0,
        },
        'config': CONFIG,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output, f, ensure_ascii=False, indent=2)

    print(f"\n{'='*60}")
    print(f"完了!")
    print(f"{'='*60}")
    print(f"  元動画:     {total_duration/60:.1f}分")
    print(f"  カット後:   {kept/60:.1f}分")
    print(f"  削減率:     {pct:.1f}%")
    print(f"  セグメント: {len(final_segments)}個")
    print(f"\n  出力: {OUTPUT_PATH}")
    print(f"\n次のステップ:")
    print(f"  python scripts/jetcut_workflow.py preview")


def run_preview():
    """Remotionプレビューを起動"""
    print("=" * 60)
    print("Remotionプレビュー起動")
    print("=" * 60)
    print(f"\nhttp://localhost:3000 でプレビューが開きます")
    print(f"「JetCutPreview」を選択してください")
    print(f"\n※ 539セグメントあるため少し遅いですが、")
    print(f"   FFmpegレンダリングよりは高速に確認できます")
    print(f"\nCtrl+C で終了")
    print("-" * 60)

    subprocess.run(['npx', 'remotion', 'studio'], cwd=str(BASE))


def run_render():
    """FFmpegで最終レンダリング"""
    print("=" * 60)
    print("最終レンダリング (FFmpeg)")
    print("=" * 60)

    with open(OUTPUT_PATH) as f:
        data = json.load(f)

    segments = data['segments']
    stats = data['stats']

    print(f"\nセグメント数: {len(segments)}")
    print(f"出力予定: {stats['kept_duration_sec']/60:.1f}分")

    temp_dir = Path(tempfile.mkdtemp(prefix='jetcut_render_'))
    print(f"一時ディレクトリ: {temp_dir}")

    batch_size = 80
    num_batches = (len(segments) + batch_size - 1) // batch_size

    def process_batch(segments_batch, batch_idx, is_video=True):
        filters = []
        concat_inputs = []
        input_file = VIDEO_PATH if is_video else AUDIO_PATH
        stream = '0:v' if is_video else '0:a'
        trim_cmd = 'trim' if is_video else 'atrim'
        setpts_cmd = 'setpts=PTS-STARTPTS' if is_video else 'asetpts=PTS-STARTPTS'
        prefix = 'v' if is_video else 'a'

        for i, seg in enumerate(segments_batch):
            filters.append(f"[{stream}]{trim_cmd}=start={seg['start']}:end={seg['end']},{setpts_cmd}[{prefix}{i}]")
            concat_inputs.append(f"[{prefix}{i}]")

        n = len(segments_batch)
        if is_video:
            filter_str = ";".join(filters) + f";{''.join(concat_inputs)}concat=n={n}:v=1:a=0[out]"
            output_file = temp_dir / f"video_batch_{batch_idx:03d}.mp4"
            cmd = ['ffmpeg', '-y', '-i', str(input_file), '-filter_complex', filter_str,
                   '-map', '[out]', '-c:v', 'libx264', '-preset', 'fast', '-crf', '20', str(output_file)]
        else:
            filter_str = ";".join(filters) + f";{''.join(concat_inputs)}concat=n={n}:v=0:a=1[out]"
            output_file = temp_dir / f"audio_batch_{batch_idx:03d}.wav"
            cmd = ['ffmpeg', '-y', '-i', str(input_file), '-filter_complex', filter_str,
                   '-map', '[out]', '-c:a', 'pcm_s16le', str(output_file)]

        subprocess.run(cmd, capture_output=True)
        return output_file

    try:
        print(f"\n[1/4] 映像処理中 ({num_batches}バッチ)...")
        video_parts = []
        for i in range(num_batches):
            start = i * batch_size
            end = min(start + batch_size, len(segments))
            output_file = process_batch(segments[start:end], i, is_video=True)
            video_parts.append(output_file)
            print(f"   映像バッチ {i+1}/{num_batches} 完了")

        print(f"\n[2/4] 音声処理中 ({num_batches}バッチ)...")
        audio_parts = []
        for i in range(num_batches):
            start = i * batch_size
            end = min(start + batch_size, len(segments))
            output_file = process_batch(segments[start:end], i, is_video=False)
            audio_parts.append(output_file)
            print(f"   音声バッチ {i+1}/{num_batches} 完了")

        print(f"\n[3/4] バッチ結合中...")
        video_list = temp_dir / "video_list.txt"
        with open(video_list, 'w') as f:
            for vp in video_parts:
                f.write(f"file '{vp}'\n")

        video_concat = temp_dir / "video_concat.mp4"
        subprocess.run(['ffmpeg', '-y', '-f', 'concat', '-safe', '0',
                       '-i', str(video_list), '-c', 'copy', str(video_concat)], capture_output=True)

        audio_list = temp_dir / "audio_list.txt"
        with open(audio_list, 'w') as f:
            for ap in audio_parts:
                f.write(f"file '{ap}'\n")

        audio_concat = temp_dir / "audio_concat.wav"
        subprocess.run(['ffmpeg', '-y', '-f', 'concat', '-safe', '0',
                       '-i', str(audio_list), '-c', 'copy', str(audio_concat)], capture_output=True)

        print(f"\n[4/4] 最終出力生成中...")
        FINAL_OUTPUT.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run([
            'ffmpeg', '-y', '-i', str(video_concat), '-i', str(audio_concat),
            '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k',
            '-movflags', '+faststart', '-shortest', str(FINAL_OUTPUT)
        ], capture_output=True)

        if FINAL_OUTPUT.exists():
            size = FINAL_OUTPUT.stat().st_size / (1024*1024)
            probe = subprocess.run(['ffprobe', '-v', 'quiet', '-show_entries', 'format=duration',
                                   '-of', 'csv=p=0', str(FINAL_OUTPUT)], capture_output=True, text=True)
            duration = float(probe.stdout.strip())

            print(f"\n{'='*60}")
            print(f"完了!")
            print(f"{'='*60}")
            print(f"  出力: {FINAL_OUTPUT}")
            print(f"  サイズ: {size:.1f} MB")
            print(f"  長さ: {duration/60:.1f}分")
        else:
            print("\nエラー: 出力ファイルが作成されませんでした")

    finally:
        import shutil
        shutil.rmtree(temp_dir, ignore_errors=True)


def run_subtitles():
    """字幕データを生成"""
    print("=" * 60)
    print("字幕生成（台本補正版）")
    print("=" * 60)

    # correct_subtitles_with_script.py を実行
    script_path = BASE / 'scripts' / 'correct_subtitles_with_script.py'
    result = subprocess.run(['python3', str(script_path)], capture_output=True, text=True)
    print(result.stdout)
    if result.stderr:
        print(result.stderr)

    print("\n次のステップ:")
    print("  python scripts/jetcut_workflow.py preview")


def main():
    if len(sys.argv) < 2:
        print("使い方:")
        print("  python scripts/jetcut_workflow.py detect     # 無音検出")
        print("  python scripts/jetcut_workflow.py subtitles  # 字幕生成")
        print("  python scripts/jetcut_workflow.py preview    # Remotionプレビュー")
        print("  python scripts/jetcut_workflow.py render     # 最終レンダリング")
        sys.exit(1)

    command = sys.argv[1]
    if command == 'detect':
        run_detect()
    elif command == 'subtitles':
        run_subtitles()
    elif command == 'preview':
        run_preview()
    elif command == 'render':
        run_render()
    else:
        print(f"不明なコマンド: {command}")
        sys.exit(1)


if __name__ == '__main__':
    main()
