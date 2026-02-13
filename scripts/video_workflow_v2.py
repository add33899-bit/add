#!/usr/bin/env python3
"""
動画編集ワークフロー v2 - 完全並列処理版

順序:
1. 動画を10分セグメントに分割
2. 並列で無音検出
3. 並列で文字起こし
4. 結果をマージ

使い方:
    source venv/bin/activate
    python scripts/video_workflow_v2.py public/main-video.MOV
    python scripts/video_workflow_v2.py public/main-video.MOV -w 8  # 8並列
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import List, Tuple, Dict
from dataclasses import dataclass

DEFAULT_SEGMENT_DURATION = 300  # 5分（並列効率最適化）
DEFAULT_WORKERS = 4
DEFAULT_SILENCE_THRESHOLD = -50  # dB
DEFAULT_SILENCE_DURATION = 0.3  # 秒


@dataclass
class SegmentInfo:
    """セグメント情報"""
    index: int
    path: str
    start_offset: float
    duration: float


def get_video_duration(video_path: str) -> float:
    """動画の長さを取得"""
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return float(result.stdout.strip())


def split_video_to_segments(
    video_path: str,
    output_dir: str,
    segment_duration: int
) -> List[SegmentInfo]:
    """動画をセグメントに分割（音声のみ）"""
    duration = get_video_duration(video_path)
    video_name = Path(video_path).stem
    segments = []

    print(f"  動画長: {duration:.1f}秒 ({duration/60:.1f}分)")
    print(f"  セグメント長: {segment_duration}秒")

    idx = 0
    start = 0.0

    while start < duration:
        seg_duration = min(segment_duration, duration - start)
        seg_path = os.path.join(output_dir, f"{video_name}_seg{idx:03d}.mp3")

        cmd = [
            "ffmpeg", "-y",
            "-ss", str(start),
            "-i", video_path,
            "-t", str(seg_duration),
            "-vn",
            "-acodec", "libmp3lame",
            "-ar", "16000",
            "-ac", "1",
            "-q:a", "2",
            seg_path
        ]
        subprocess.run(cmd, capture_output=True, check=True)

        segments.append(SegmentInfo(
            index=idx,
            path=seg_path,
            start_offset=start,
            duration=seg_duration
        ))

        idx += 1
        start += segment_duration

    print(f"  セグメント数: {len(segments)}")
    return segments


def detect_silence_segment(args: Tuple[SegmentInfo, int, float]) -> Dict:
    """1セグメントの無音検出（並列用）"""
    segment, silence_db, silence_duration = args

    cmd = [
        "ffmpeg", "-i", segment.path,
        "-af", f"silencedetect=noise={silence_db}dB:d={silence_duration}",
        "-f", "null", "-"
    ]

    result = subprocess.run(cmd, capture_output=True, text=True)
    output = result.stderr

    silences = []
    current_start = None

    for line in output.split('\n'):
        start_match = re.search(r'silence_start: ([\d.]+)', line)
        if start_match:
            current_start = float(start_match.group(1))

        end_match = re.search(r'silence_end: ([\d.]+) \| silence_duration: ([\d.]+)', line)
        if end_match and current_start is not None:
            end_time = float(end_match.group(1))
            dur = float(end_match.group(2))

            # オフセットを加算
            silences.append({
                "startTime": round(current_start + segment.start_offset, 3),
                "endTime": round(end_time + segment.start_offset, 3),
                "duration": round(dur, 3)
            })
            current_start = None

    return {
        "segment_index": segment.index,
        "start_offset": segment.start_offset,
        "silences": silences
    }


def transcribe_segment(args: Tuple[SegmentInfo, str, str]) -> Dict:
    """1セグメントの文字起こし（並列用）"""
    segment, language, model = args

    try:
        import mlx_whisper
    except ImportError:
        return {"error": "mlx-whisper not installed", "segment_index": segment.index}

    try:
        response = mlx_whisper.transcribe(
            segment.path,
            path_or_hf_repo=model,
            language=language,
            word_timestamps=True,
            verbose=False
        )

        result = {
            "segment_index": segment.index,
            "start_offset": segment.start_offset,
            "segments": [],
            "words": []
        }

        for seg in response.get("segments", []):
            seg_dict = {
                "start": seg.get("start", 0) + segment.start_offset,
                "end": seg.get("end", 0) + segment.start_offset,
                "text": seg.get("text", ""),
                "words": []
            }

            if "words" in seg:
                seg_dict["words"] = [
                    {
                        "word": w.get("word", ""),
                        "start": w.get("start", 0) + segment.start_offset,
                        "end": w.get("end", 0) + segment.start_offset
                    }
                    for w in seg["words"]
                ]
                result["words"].extend(seg_dict["words"])

            result["segments"].append(seg_dict)

        return result

    except Exception as e:
        return {"error": str(e), "segment_index": segment.index}


class VideoWorkflowV2:
    """並列処理版ワークフロー"""

    def __init__(
        self,
        input_video: str,
        output_dir: str = ".",
        workers: int = DEFAULT_WORKERS,
        segment_duration: int = DEFAULT_SEGMENT_DURATION,
        silence_db: int = DEFAULT_SILENCE_THRESHOLD,
        silence_duration: float = DEFAULT_SILENCE_DURATION,
        language: str = "ja",
        model: str = "mlx-community/whisper-large-v3-mlx"
    ):
        self.input_video = Path(input_video)
        self.output_dir = Path(output_dir)
        self.workers = workers
        self.segment_duration = segment_duration
        self.silence_db = silence_db
        self.silence_duration = silence_duration
        self.language = language
        self.model = model

        # 出力パス
        self.cut_video = self.output_dir / "public" / f"{self.input_video.stem}-cut.mp4"
        self.cuts_dir = self.output_dir / "cuts"
        self.transcripts_dir = self.output_dir / "transcripts"

    def run(self) -> Dict:
        """ワークフロー実行"""
        print("=" * 60)
        print("動画編集ワークフロー v2（完全並列処理）")
        print("=" * 60)
        print(f"入力: {self.input_video}")
        print(f"並列数: {self.workers}")
        print()

        temp_dir = tempfile.mkdtemp(prefix="video_workflow_")

        try:
            # Step 1: セグメント分割
            print("[Step 1] セグメント分割")
            print("-" * 40)
            segments = split_video_to_segments(
                str(self.input_video),
                temp_dir,
                self.segment_duration
            )
            print()

            # Step 2: 並列無音検出
            print("[Step 2] 並列無音検出")
            print("-" * 40)
            silence_results = self._parallel_silence_detection(segments)
            print()

            # Step 3: ジャンプカット実行
            print("[Step 3] ジャンプカット実行")
            print("-" * 40)
            cut_video_path = self._execute_jumpcut(silence_results, temp_dir)
            print()

            # Step 4: 並列文字起こし（カット後の動画から再分割）
            print("[Step 4] 並列文字起こし")
            print("-" * 40)
            cut_segments = split_video_to_segments(
                cut_video_path,
                temp_dir,
                self.segment_duration
            )
            transcript = self._parallel_transcription(cut_segments)
            print()

            print("=" * 60)
            print("完了")
            print("=" * 60)
            print(f"  カット動画: {self.cut_video}")
            print(f"  文字起こし: {self.transcripts_dir / f'{self.input_video.stem}-cut.json'}")

            return {
                "cut_video": str(self.cut_video),
                "transcript_segments": len(transcript["segments"]),
                "transcript_words": len(transcript.get("words", []))
            }

        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def _parallel_silence_detection(self, segments: List[SegmentInfo]) -> List[Dict]:
        """並列無音検出"""
        print(f"  {len(segments)}セグメントを{self.workers}並列で処理中...")

        task_args = [
            (seg, self.silence_db, self.silence_duration)
            for seg in segments
        ]

        results = []
        with ProcessPoolExecutor(max_workers=self.workers) as executor:
            futures = {
                executor.submit(detect_silence_segment, args): args[0].index
                for args in task_args
            }

            completed = 0
            for future in as_completed(futures):
                completed += 1
                result = future.result()
                results.append(result)
                silence_count = len(result.get("silences", []))
                print(f"    [{completed}/{len(segments)}] セグメント{result['segment_index']}: {silence_count}個の無音区間")

        # ソートしてマージ
        results.sort(key=lambda x: x["segment_index"])
        all_silences = []
        for r in results:
            all_silences.extend(r.get("silences", []))

        # タイムスタンプでソート
        all_silences.sort(key=lambda x: x["startTime"])

        total_silence_duration = sum(s["duration"] for s in all_silences)
        print(f"\n  検出された無音区間: {len(all_silences)}個")
        print(f"  総無音時間: {total_silence_duration:.1f}秒")

        # 保存
        self.cuts_dir.mkdir(parents=True, exist_ok=True)
        cut_list_path = self.cuts_dir / "cut_list.json"

        video_duration = get_video_duration(str(self.input_video))

        # keep_segments生成
        keep_segments = []
        last_end = 0.0
        for silence in all_silences:
            if silence["startTime"] > last_end + 0.05:
                keep_segments.append({
                    "start": round(last_end, 3),
                    "end": round(silence["startTime"], 3)
                })
            last_end = silence["endTime"]

        if last_end < video_duration:
            keep_segments.append({
                "start": round(last_end, 3),
                "end": round(video_duration, 3)
            })

        expected_duration = sum(s["end"] - s["start"] for s in keep_segments)

        cut_data = {
            "silences": all_silences,
            "keep_segments": keep_segments,
            "summary": {
                "totalSilences": len(all_silences),
                "totalSilenceDuration": round(total_silence_duration, 2),
                "originalDuration": round(video_duration, 2),
                "expectedDuration": round(expected_duration, 2)
            }
        }

        with open(cut_list_path, "w", encoding="utf-8") as f:
            json.dump(cut_data, f, indent=2, ensure_ascii=False)

        return all_silences

    def _execute_jumpcut(self, silences: List[Dict], temp_dir: str) -> str:
        """ジャンプカット実行"""
        video_duration = get_video_duration(str(self.input_video))

        # keep_segments生成
        keep_segments = []
        last_end = 0.0
        for silence in silences:
            if silence["startTime"] > last_end + 0.05:
                keep_segments.append({
                    "start": last_end,
                    "end": silence["startTime"]
                })
            last_end = silence["endTime"]

        if last_end < video_duration:
            keep_segments.append({
                "start": last_end,
                "end": video_duration
            })

        # 短すぎるセグメントを除外
        valid_segments = [s for s in keep_segments if s["end"] - s["start"] >= 0.05]

        print(f"  有効セグメント数: {len(valid_segments)}")

        # 各セグメントを抽出
        segment_files = []
        for i, seg in enumerate(valid_segments):
            output_file = os.path.join(temp_dir, f"cut_seg_{i:04d}.mp4")
            segment_files.append(output_file)

            cmd = [
                'ffmpeg', '-y',
                '-ss', str(seg['start']),
                '-i', str(self.input_video),
                '-t', str(seg['end'] - seg['start']),
                '-c:v', 'libx264',
                '-preset', 'fast',
                '-crf', '18',
                '-c:a', 'aac',
                '-b:a', '192k',
                '-avoid_negative_ts', 'make_zero',
                output_file
            ]
            subprocess.run(cmd, capture_output=True)

            if (i + 1) % 50 == 0:
                print(f"    進捗: {i + 1}/{len(valid_segments)}")

        # 結合
        concat_list = os.path.join(temp_dir, "concat.txt")
        with open(concat_list, "w") as f:
            for seg_file in segment_files:
                f.write(f"file '{seg_file}'\n")

        self.cut_video.parent.mkdir(parents=True, exist_ok=True)

        concat_cmd = [
            'ffmpeg', '-y',
            '-f', 'concat',
            '-safe', '0',
            '-i', concat_list,
            '-c:v', 'libx264',
            '-preset', 'fast',
            '-crf', '18',
            '-c:a', 'aac',
            '-b:a', '192k',
            str(self.cut_video)
        ]
        subprocess.run(concat_cmd, capture_output=True)

        cut_duration = get_video_duration(str(self.cut_video))
        print(f"\n  元動画: {video_duration:.1f}秒")
        print(f"  カット後: {cut_duration:.1f}秒")
        print(f"  削除時間: {video_duration - cut_duration:.1f}秒")

        return str(self.cut_video)

    def _parallel_transcription(self, segments: List[SegmentInfo]) -> Dict:
        """並列文字起こし"""
        print(f"  {len(segments)}セグメントを{self.workers}並列で処理中...")

        task_args = [(seg, self.language, self.model) for seg in segments]

        results = []
        with ProcessPoolExecutor(max_workers=self.workers) as executor:
            futures = {
                executor.submit(transcribe_segment, args): args[0].index
                for args in task_args
            }

            completed = 0
            for future in as_completed(futures):
                completed += 1
                result = future.result()
                results.append(result)

                if "error" in result:
                    print(f"    [{completed}/{len(segments)}] エラー: {result['error']}")
                else:
                    seg_count = len(result.get("segments", []))
                    print(f"    [{completed}/{len(segments)}] セグメント{result['segment_index']}: {seg_count}個の発話")

        # マージ
        results.sort(key=lambda x: x.get("segment_index", 0))

        merged = {
            "text": "",
            "language": self.language,
            "segments": [],
            "words": []
        }

        seg_id = 0
        for r in results:
            if "error" in r:
                continue
            for seg in r.get("segments", []):
                seg["id"] = seg_id
                merged["segments"].append(seg)
                seg_id += 1
            merged["words"].extend(r.get("words", []))

        merged["text"] = "".join(s.get("text", "") for s in merged["segments"])
        merged["words"].sort(key=lambda x: x.get("start", 0))

        # 保存
        self.transcripts_dir.mkdir(parents=True, exist_ok=True)
        transcript_path = self.transcripts_dir / f"{self.input_video.stem}-cut.json"

        with open(transcript_path, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=2, ensure_ascii=False)

        print(f"\n  セグメント数: {len(merged['segments'])}")
        print(f"  ワード数: {len(merged['words'])}")

        return merged


def main():
    parser = argparse.ArgumentParser(
        description="動画編集ワークフロー v2（完全並列処理）"
    )
    parser.add_argument("video_path", help="動画ファイルのパス")
    parser.add_argument("-o", "--output-dir", default=".", help="出力ディレクトリ")
    parser.add_argument("-w", "--workers", type=int, default=DEFAULT_WORKERS,
                        help=f"並列ワーカー数（デフォルト: {DEFAULT_WORKERS}）")
    parser.add_argument("-s", "--segment-duration", type=int, default=DEFAULT_SEGMENT_DURATION,
                        help=f"セグメント長（秒）（デフォルト: {DEFAULT_SEGMENT_DURATION}）")
    parser.add_argument("--silence-db", type=int, default=DEFAULT_SILENCE_THRESHOLD,
                        help=f"無音判定閾値（dB）（デフォルト: {DEFAULT_SILENCE_THRESHOLD}）")
    parser.add_argument("-l", "--language", default="ja", help="言語コード")
    parser.add_argument("-m", "--model", default="mlx-community/whisper-large-v3-mlx",
                        help="Whisperモデル名")

    args = parser.parse_args()

    workflow = VideoWorkflowV2(
        input_video=args.video_path,
        output_dir=args.output_dir,
        workers=args.workers,
        segment_duration=args.segment_duration,
        silence_db=args.silence_db,
        language=args.language,
        model=args.model
    )

    workflow.run()


if __name__ == "__main__":
    main()
