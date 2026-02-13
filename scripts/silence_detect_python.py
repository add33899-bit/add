#!/usr/bin/env python3
"""
Pythonライブラリベースの無音検出スクリプト

librosa（またはpydub）を使用して音声振幅から無音部分を検出します。
"""

import json
import subprocess
from pathlib import Path
import tempfile
import os

# 設定
BASE = Path('/Applications/project-C')
VIDEO_PATH = BASE / 'public' / 'main-video.mp4'
OUTPUT_PATH = BASE / 'src' / 'cuts' / 'cut_segments.json'

# 無音検出パラメータ
CONFIG = {
    'FPS': 30,
    'SILENCE_THRESHOLD_DB': -35,  # dB（RMS基準）
    'SILENCE_DURATION': 0.3,       # 秒（この時間以上続く無音をカット対象）
    'PRE_PADDING': 0.15,           # 発話開始前のマージン
    'POST_PADDING': 0.10,          # 発話終了後のマージン
    'MIN_SPEECH_DURATION': 0.2,    # 最小発話時間
    'MERGE_GAP': 0.15,             # この秒数以下の隙間は繋げる
    'FRAME_LENGTH': 2048,          # 分析フレーム長
    'HOP_LENGTH': 512,             # フレーム間隔
}


def extract_audio_to_wav(video_path: Path, output_path: Path):
    """動画から音声をWAV形式で抽出（ffmpeg使用）"""
    cmd = [
        'ffmpeg', '-y', '-hide_banner', '-loglevel', 'warning',
        '-i', str(video_path),
        '-vn', '-acodec', 'pcm_s16le', '-ar', '16000', '-ac', '1',
        str(output_path)
    ]
    subprocess.run(cmd, check=True)


def detect_silence_with_librosa(audio_path: Path, config: dict) -> tuple:
    """
    librosaを使用して無音区間を検出

    Returns: (silence_regions, total_duration)
    """
    import librosa
    import numpy as np

    print(f"\n[Step 1] 音声読み込み中...")

    # 音声読み込み
    y, sr = librosa.load(str(audio_path), sr=16000, mono=True)
    total_duration = len(y) / sr

    print(f"  - サンプルレート: {sr}Hz")
    print(f"  - 長さ: {total_duration:.2f}秒")

    print(f"\n[Step 2] RMS計算中...")

    # RMS（二乗平均平方根）を計算
    frame_length = config['FRAME_LENGTH']
    hop_length = config['HOP_LENGTH']

    rms = librosa.feature.rms(y=y, frame_length=frame_length, hop_length=hop_length)[0]

    # 時間軸に変換
    times = librosa.frames_to_time(np.arange(len(rms)), sr=sr, hop_length=hop_length)

    # dBに変換（参照値: 最大RMS）
    rms_db = librosa.amplitude_to_db(rms, ref=np.max(rms))

    # 閾値以下を無音とする
    threshold_db = config['SILENCE_THRESHOLD_DB']
    is_silence = rms_db < threshold_db

    print(f"  - 閾値: {threshold_db}dB")
    print(f"  - 無音フレーム: {np.sum(is_silence)}/{len(is_silence)}")

    # 無音区間を抽出
    print(f"\n[Step 3] 無音区間を抽出中...")

    silence_regions = []
    in_silence = False
    silence_start = 0
    min_silence_frames = int(config['SILENCE_DURATION'] * sr / hop_length)

    i = 0
    while i < len(is_silence):
        if is_silence[i] and not in_silence:
            # 無音開始
            in_silence = True
            silence_start = i
        elif not is_silence[i] and in_silence:
            # 無音終了
            silence_length = i - silence_start
            if silence_length >= min_silence_frames:
                start_time = times[silence_start]
                end_time = times[min(i, len(times) - 1)]
                silence_regions.append({
                    'start': float(start_time),
                    'end': float(end_time),
                    'duration': float(end_time - start_time)
                })
            in_silence = False
        i += 1

    # 最後まで無音の場合
    if in_silence:
        silence_length = len(is_silence) - silence_start
        if silence_length >= min_silence_frames:
            start_time = times[silence_start]
            end_time = total_duration
            silence_regions.append({
                'start': float(start_time),
                'end': float(end_time),
                'duration': float(end_time - start_time)
            })

    print(f"  - 検出された無音区間: {len(silence_regions)}")

    if silence_regions:
        total_silence = sum(s['duration'] for s in silence_regions)
        print(f"  - 合計無音時間: {total_silence:.1f}秒 ({total_silence/total_duration*100:.1f}%)")

    return silence_regions, total_duration


def detect_silence_with_pydub(audio_path: Path, config: dict) -> tuple:
    """
    pydubを使用して無音区間を検出（librosaがない場合のフォールバック）
    """
    from pydub import AudioSegment
    from pydub.silence import detect_silence as pydub_detect_silence

    print(f"\n[Step 1] 音声読み込み中 (pydub)...")

    audio = AudioSegment.from_file(str(audio_path))
    total_duration = len(audio) / 1000.0  # ms to seconds

    print(f"  - 長さ: {total_duration:.2f}秒")

    print(f"\n[Step 2] 無音検出中...")

    # pydubの無音検出
    min_silence_len = int(config['SILENCE_DURATION'] * 1000)  # ms
    silence_thresh = audio.dBFS + abs(config['SILENCE_THRESHOLD_DB'])

    # detect_silence returns [(start_ms, end_ms), ...]
    silent_ranges = pydub_detect_silence(
        audio,
        min_silence_len=min_silence_len,
        silence_thresh=silence_thresh
    )

    silence_regions = []
    for start_ms, end_ms in silent_ranges:
        start_sec = start_ms / 1000.0
        end_sec = end_ms / 1000.0
        silence_regions.append({
            'start': start_sec,
            'end': end_sec,
            'duration': end_sec - start_sec
        })

    print(f"  - 検出された無音区間: {len(silence_regions)}")

    if silence_regions:
        total_silence = sum(s['duration'] for s in silence_regions)
        print(f"  - 合計無音時間: {total_silence:.1f}秒 ({total_silence/total_duration*100:.1f}%)")

    return silence_regions, total_duration


def silence_to_speech_segments(silence_regions: list, total_duration: float) -> list:
    """無音区間から発話区間を計算"""
    print(f"\n[Step 4] 発話区間を計算中...")

    if not silence_regions:
        return [{'start': 0, 'end': total_duration, 'duration': total_duration}]

    speech_segments = []
    prev_end = 0

    for silence in silence_regions:
        if silence['start'] > prev_end:
            speech_segments.append({
                'start': prev_end,
                'end': silence['start'],
                'duration': silence['start'] - prev_end
            })
        prev_end = silence['end']

    if prev_end < total_duration:
        speech_segments.append({
            'start': prev_end,
            'end': total_duration,
            'duration': total_duration - prev_end
        })

    print(f"  - 発話区間数: {len(speech_segments)}")
    return speech_segments


def apply_padding_and_merge(segments: list, config: dict, total_duration: float) -> list:
    """パディングを適用し、近接セグメントをマージ"""
    print(f"\n[Step 5] パディング適用とマージ...")

    if not segments:
        return []

    # パディング適用
    padded = []
    for seg in segments:
        if seg['duration'] < config['MIN_SPEECH_DURATION']:
            continue
        padded.append({
            'start': max(0, seg['start'] - config['PRE_PADDING']),
            'end': min(total_duration, seg['end'] + config['POST_PADDING']),
        })

    if not padded:
        return []

    # マージ
    merged = [padded[0].copy()]
    for seg in padded[1:]:
        gap = seg['start'] - merged[-1]['end']
        if gap <= config['MERGE_GAP']:
            merged[-1]['end'] = max(merged[-1]['end'], seg['end'])
        else:
            merged.append(seg.copy())

    for seg in merged:
        seg['duration'] = round(seg['end'] - seg['start'], 4)
        seg['start'] = round(seg['start'], 4)
        seg['end'] = round(seg['end'], 4)

    print(f"  - マージ後セグメント数: {len(merged)}")
    return merged


def add_output_timeline(segments: list, fps: int) -> list:
    """出力タイムライン情報を追加"""
    output_time = 0
    output_frame = 0
    result = []

    for i, seg in enumerate(segments):
        duration_frames = round(seg['duration'] * fps)
        result.append({
            'index': i,
            'start': seg['start'],
            'end': seg['end'],
            'duration': seg['duration'],
            'startFrame': round(seg['start'] * fps),
            'endFrame': round(seg['end'] * fps),
            'outputStart': round(output_time, 4),
            'outputEnd': round(output_time + seg['duration'], 4),
            'outputStartFrame': output_frame,
            'outputEndFrame': output_frame + duration_frames,
        })
        output_time += seg['duration']
        output_frame += duration_frames

    return result


def calculate_cut_regions(segments: list, total_duration: float) -> list:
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

    if prev_end < total_duration:
        cuts.append({
            'start': round(prev_end, 4),
            'end': round(total_duration, 4),
            'duration': round(total_duration - prev_end, 4)
        })

    return cuts


def main():
    print("=" * 60)
    print("Python音声振幅ベース 無音検出＆カット計算")
    print("=" * 60)

    # 一時ディレクトリにWAVを抽出
    with tempfile.TemporaryDirectory() as tmpdir:
        wav_path = Path(tmpdir) / 'audio.wav'

        print(f"\n入力動画: {VIDEO_PATH}")
        print(f"音声抽出中...")

        extract_audio_to_wav(VIDEO_PATH, wav_path)

        # librosaを優先、なければpydubを使用
        try:
            import librosa
            silence_regions, total_duration = detect_silence_with_librosa(wav_path, CONFIG)
        except ImportError:
            print("librosaがインストールされていません。pydubを使用します。")
            try:
                silence_regions, total_duration = detect_silence_with_pydub(wav_path, CONFIG)
            except ImportError:
                print("エラー: librosaまたはpydubが必要です")
                print("インストール: pip install librosa または pip install pydub")
                return

    print(f"\n動画長: {total_duration:.2f}秒 ({total_duration/60:.1f}分)")

    # 発話区間を計算
    speech_segments = silence_to_speech_segments(silence_regions, total_duration)

    # パディングとマージ
    keep_segments = apply_padding_and_merge(speech_segments, CONFIG, total_duration)

    # 出力タイムライン追加
    final_segments = add_output_timeline(keep_segments, CONFIG['FPS'])

    # カット区間計算
    cut_regions = calculate_cut_regions(final_segments, total_duration)

    # 統計
    kept_duration = sum(s['duration'] for s in final_segments)
    cut_duration = total_duration - kept_duration
    cut_percentage = (cut_duration / total_duration) * 100

    print(f"\n[統計]")
    print(f"  - 元の長さ: {total_duration:.1f}秒")
    print(f"  - カット後: {kept_duration:.1f}秒")
    print(f"  - 削減: {cut_duration:.1f}秒 ({cut_percentage:.1f}%)")
    print(f"  - セグメント数: {len(final_segments)}")

    # 出力
    output_data = {
        'segments': final_segments,
        'cutRegions': cut_regions,
        'stats': {
            'original_duration_sec': round(total_duration, 4),
            'kept_duration_sec': round(kept_duration, 4),
            'cut_duration_sec': round(cut_duration, 4),
            'cut_percentage': round(cut_percentage, 2),
            'segment_count': len(final_segments),
            'cut_region_count': len(cut_regions),
            'total_output_frames': final_segments[-1]['outputEndFrame'] if final_segments else 0,
        },
        'config': CONFIG,
    }

    OUTPUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(OUTPUT_PATH, 'w', encoding='utf-8') as f:
        json.dump(output_data, f, ensure_ascii=False, indent=2)

    print(f"\n[出力] {OUTPUT_PATH}")

    print(f"\n最初の10セグメント:")
    for seg in final_segments[:10]:
        print(f"  [{seg['start']:.2f}s - {seg['end']:.2f}s] → [{seg['outputStart']:.2f}s - {seg['outputEnd']:.2f}s]")

    print("\n" + "=" * 60)
    print("完了！")
    print("=" * 60)


if __name__ == '__main__':
    main()
