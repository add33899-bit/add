#!/usr/bin/env python3
"""
並列Whisper処理スクリプト
動画を10分セグメントに分割し、並列でWhisperを実行

使い方:
    source venv/bin/activate
    python scripts/transcribe_parallel.py public/main-video.mp4
    python scripts/transcribe_parallel.py public/main-video.mp4 -o transcripts/output.json
    python scripts/transcribe_parallel.py video.mp4 -w 4  # 4並列処理
    python scripts/transcribe_parallel.py video.mp4 --segment-duration 300  # 5分セグメント
"""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import List, Tuple, Optional

# セグメント長のデフォルト（秒）
DEFAULT_SEGMENT_DURATION = 300  # 5分（並列効率最適化）

# 並列ワーカー数のデフォルト
DEFAULT_WORKERS = 4


def get_video_duration(video_path: str) -> float:
    """FFprobeで動画の長さを取得"""
    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return float(result.stdout.strip())


def split_video(
    video_path: str,
    output_dir: str,
    segment_duration: int = DEFAULT_SEGMENT_DURATION
) -> List[Tuple[str, float]]:
    """
    動画を指定秒数のセグメントに分割

    Returns:
        List of (segment_path, start_time) tuples
    """
    duration = get_video_duration(video_path)
    segments = []

    video_name = Path(video_path).stem
    segment_idx = 0
    start_time = 0.0

    print(f"動画長: {duration:.1f}秒 ({duration/60:.1f}分)")
    print(f"セグメント長: {segment_duration}秒 ({segment_duration/60:.1f}分)")

    while start_time < duration:
        segment_path = os.path.join(output_dir, f"{video_name}_seg{segment_idx:03d}.mp3")

        # FFmpegで音声のみ抽出（Whisperは音声のみ必要）
        cmd = [
            "ffmpeg",
            "-y",  # 上書き許可
            "-ss", str(start_time),  # 開始位置
            "-i", video_path,
            "-t", str(segment_duration),  # 長さ
            "-vn",  # 映像なし
            "-acodec", "libmp3lame",
            "-ar", "16000",  # Whisper推奨サンプルレート
            "-ac", "1",  # モノラル
            "-q:a", "2",  # 音質
            segment_path
        ]

        subprocess.run(cmd, capture_output=True, check=True)

        if os.path.exists(segment_path) and os.path.getsize(segment_path) > 0:
            segments.append((segment_path, start_time))
            print(f"  セグメント {segment_idx}: {start_time:.1f}s - {min(start_time + segment_duration, duration):.1f}s")

        segment_idx += 1
        start_time += segment_duration

    print(f"合計 {len(segments)} セグメント作成")
    return segments


def transcribe_segment(args: Tuple[str, float, str, str]) -> dict:
    """
    1セグメントの文字起こし（マルチプロセス用）

    Args:
        args: (segment_path, start_offset, language, model)

    Returns:
        文字起こし結果（タイムスタンプ調整済み）
    """
    segment_path, start_offset, language, model = args

    try:
        import mlx_whisper
    except ImportError:
        print("Error: mlx-whisper package not installed")
        return {"error": "mlx-whisper not installed", "start_offset": start_offset}

    segment_name = Path(segment_path).stem
    print(f"  処理中: {segment_name} (offset: {start_offset:.1f}s)")

    try:
        # mlx-whisper で文字起こし
        response = mlx_whisper.transcribe(
            segment_path,
            path_or_hf_repo=model,
            language=language,
            word_timestamps=True,
            verbose=False
        )

        # タイムスタンプにオフセットを加算
        result = {
            "start_offset": start_offset,
            "segments": [],
            "words": []
        }

        for segment in response.get("segments", []):
            seg_dict = {
                "start": segment.get("start", 0) + start_offset,
                "end": segment.get("end", 0) + start_offset,
                "text": segment.get("text", ""),
                "words": []
            }

            if "words" in segment:
                seg_dict["words"] = [
                    {
                        "word": w.get("word", ""),
                        "start": w.get("start", 0) + start_offset,
                        "end": w.get("end", 0) + start_offset
                    }
                    for w in segment["words"]
                ]
                result["words"].extend(seg_dict["words"])

            result["segments"].append(seg_dict)

        print(f"  完了: {segment_name} ({len(result['segments'])} セグメント)")
        return result

    except Exception as e:
        print(f"  エラー: {segment_name} - {str(e)}")
        return {"error": str(e), "start_offset": start_offset}


def merge_results(results: List[dict]) -> dict:
    """
    複数セグメントの結果をマージ

    Args:
        results: 各セグメントの文字起こし結果リスト

    Returns:
        マージされた文字起こし結果
    """
    # start_offsetでソート
    sorted_results = sorted(
        [r for r in results if "error" not in r],
        key=lambda x: x.get("start_offset", 0)
    )

    merged = {
        "text": "",
        "language": "ja",
        "segments": [],
        "words": []
    }

    segment_id = 0
    for result in sorted_results:
        for seg in result.get("segments", []):
            seg["id"] = segment_id
            merged["segments"].append(seg)
            segment_id += 1

        merged["words"].extend(result.get("words", []))

    # テキスト全体を生成
    merged["text"] = "".join(seg.get("text", "") for seg in merged["segments"])

    # ワードをタイムスタンプでソート
    merged["words"] = sorted(merged["words"], key=lambda x: x.get("start", 0))

    return merged


def transcribe_parallel(
    video_path: str,
    output_path: Optional[str] = None,
    language: str = "ja",
    model: str = "mlx-community/whisper-large-v3-mlx",
    segment_duration: int = DEFAULT_SEGMENT_DURATION,
    workers: int = DEFAULT_WORKERS
) -> dict:
    """
    並列Whisper処理のメイン関数

    Args:
        video_path: 動画ファイルのパス
        output_path: 出力JSONファイルのパス
        language: 言語コード
        model: Whisperモデル名
        segment_duration: セグメント長（秒）
        workers: 並列ワーカー数

    Returns:
        文字起こし結果のdict
    """
    video_file = Path(video_path)
    if not video_file.exists():
        print(f"Error: File not found: {video_path}")
        sys.exit(1)

    # 出力パス設定
    if output_path is None:
        output_dir = Path("transcripts")
        output_dir.mkdir(exist_ok=True)
        output_path = output_dir / f"{video_file.stem}.json"
    else:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

    print("=" * 60)
    print("並列Whisper処理")
    print("=" * 60)
    print(f"入力: {video_path}")
    print(f"出力: {output_path}")
    print(f"モデル: {model}")
    print(f"言語: {language}")
    print(f"並列数: {workers}")
    print()

    # 一時ディレクトリ作成
    temp_dir = tempfile.mkdtemp(prefix="whisper_parallel_")

    try:
        # Step 1: 動画を分割
        print("[1/3] 動画をセグメントに分割中...")
        segments = split_video(video_path, temp_dir, segment_duration)
        print()

        # Step 2: 並列で文字起こし
        print(f"[2/3] {len(segments)}セグメントを{workers}並列で処理中...")

        # 処理引数を準備
        task_args = [
            (seg_path, start_offset, language, model)
            for seg_path, start_offset in segments
        ]

        results = []
        with ProcessPoolExecutor(max_workers=workers) as executor:
            futures = {
                executor.submit(transcribe_segment, args): args[1]
                for args in task_args
            }

            for future in as_completed(futures):
                start_offset = futures[future]
                try:
                    result = future.result()
                    results.append(result)
                except Exception as e:
                    print(f"  エラー (offset {start_offset}s): {e}")
                    results.append({"error": str(e), "start_offset": start_offset})

        print()

        # Step 3: 結果をマージ
        print("[3/3] 結果をマージ中...")
        merged = merge_results(results)

        # JSON保存
        with open(output_path, "w", encoding="utf-8") as f:
            json.dump(merged, f, ensure_ascii=False, indent=2)

        # 統計表示
        errors = [r for r in results if "error" in r]
        print()
        print("=" * 60)
        print("完了")
        print("=" * 60)
        print(f"セグメント数: {len(merged['segments'])}")
        print(f"ワード数: {len(merged.get('words', []))}")
        if errors:
            print(f"エラー数: {len(errors)}")
        print(f"出力: {output_path}")

        return merged

    finally:
        # 一時ファイル削除
        print(f"\n一時ファイル削除: {temp_dir}")
        shutil.rmtree(temp_dir, ignore_errors=True)


def main():
    parser = argparse.ArgumentParser(
        description="並列Whisper処理（動画を分割して高速化）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用例:
    # 基本的な使用法（10分セグメント、4並列）
    python scripts/transcribe_parallel.py public/main-video.mp4

    # 出力先を指定
    python scripts/transcribe_parallel.py video.mp4 -o transcripts/output.json

    # 8並列で処理（CPUコア数に応じて調整）
    python scripts/transcribe_parallel.py video.mp4 -w 8

    # 5分セグメントで分割
    python scripts/transcribe_parallel.py video.mp4 --segment-duration 300

    # 軽量モデルで高速処理
    python scripts/transcribe_parallel.py video.mp4 -m mlx-community/whisper-base-mlx
"""
    )
    parser.add_argument("video_path", help="動画ファイルのパス")
    parser.add_argument("-o", "--output", help="出力JSONファイルのパス")
    parser.add_argument("-l", "--language", default="ja", help="言語コード（デフォルト: ja）")
    parser.add_argument(
        "-m", "--model",
        default="mlx-community/whisper-large-v3-mlx",
        help="モデル名（デフォルト: mlx-community/whisper-large-v3-mlx）"
    )
    parser.add_argument(
        "-s", "--segment-duration",
        type=int,
        default=DEFAULT_SEGMENT_DURATION,
        help=f"セグメント長（秒）（デフォルト: {DEFAULT_SEGMENT_DURATION}）"
    )
    parser.add_argument(
        "-w", "--workers",
        type=int,
        default=DEFAULT_WORKERS,
        help=f"並列ワーカー数（デフォルト: {DEFAULT_WORKERS}）"
    )

    args = parser.parse_args()

    transcribe_parallel(
        video_path=args.video_path,
        output_path=args.output,
        language=args.language,
        model=args.model,
        segment_duration=args.segment_duration,
        workers=args.workers
    )


if __name__ == "__main__":
    main()
