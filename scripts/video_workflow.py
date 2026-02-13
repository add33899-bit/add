#!/usr/bin/env python3
"""
動画編集ワークフロー統合スクリプト

順序:
1. ジャンプカット（無音カット）
2. 並列文字起こし
3. 字幕データ生成

使い方:
    source venv/bin/activate
    python scripts/video_workflow.py public/main-video.MOV
    python scripts/video_workflow.py public/main-video.MOV --skip-jumpcut  # ジャンプカットスキップ
    python scripts/video_workflow.py public/main-video.MOV -w 4  # 4並列処理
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
from typing import List, Tuple, Optional, Dict

# デフォルト設定
DEFAULT_SEGMENT_DURATION = 600  # 10分セグメント
DEFAULT_WORKERS = 4
DEFAULT_SILENCE_THRESHOLD = -50  # dB
DEFAULT_SILENCE_DURATION = 0.3  # 秒


class VideoWorkflow:
    """動画編集ワークフロー"""

    def __init__(
        self,
        input_video: str,
        output_dir: str = ".",
        workers: int = DEFAULT_WORKERS,
        segment_duration: int = DEFAULT_SEGMENT_DURATION,
        silence_threshold: int = DEFAULT_SILENCE_THRESHOLD,
        silence_duration: float = DEFAULT_SILENCE_DURATION,
        language: str = "ja",
        model: str = "mlx-community/whisper-large-v3-mlx"
    ):
        self.input_video = Path(input_video)
        self.output_dir = Path(output_dir)
        self.workers = workers
        self.segment_duration = segment_duration
        self.silence_threshold = silence_threshold
        self.silence_duration = silence_duration
        self.language = language
        self.model = model

        # 出力ファイルパス
        self.cut_video = self.output_dir / "public" / f"{self.input_video.stem}-cut.mp4"
        self.cuts_dir = self.output_dir / "cuts"
        self.transcripts_dir = self.output_dir / "transcripts"
        self.cut_list_path = self.cuts_dir / "cut_list.json"
        self.transcript_path = self.transcripts_dir / f"{self.input_video.stem}.json"

    def get_video_duration(self, video_path: str) -> float:
        """FFprobeで動画の長さを取得"""
        cmd = [
            "ffprobe", "-v", "error",
            "-show_entries", "format=duration",
            "-of", "default=noprint_wrappers=1:nokey=1",
            str(video_path)
        ]
        result = subprocess.run(cmd, capture_output=True, text=True)
        return float(result.stdout.strip())

    # ========================================
    # Step 1: ジャンプカット
    # ========================================

    def detect_silence(self) -> Dict:
        """無音区間を検出"""
        print("=" * 60)
        print("[Step 1-1] 無音区間を検出中...")
        print("=" * 60)

        cmd = [
            "ffmpeg", "-i", str(self.input_video),
            "-af", f"silencedetect=noise={self.silence_threshold}dB:d={self.silence_duration}",
            "-f", "null", "-"
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)
        output = result.stderr

        # 無音区間をパース
        silences = []
        silence_id = 1
        current_start = None

        for line in output.split('\n'):
            start_match = re.search(r'silence_start: ([\d.]+)', line)
            if start_match:
                current_start = float(start_match.group(1))

            end_match = re.search(r'silence_end: ([\d.]+) \| silence_duration: ([\d.]+)', line)
            if end_match and current_start is not None:
                end_time = float(end_match.group(1))
                duration = float(end_match.group(2))

                silences.append({
                    "id": silence_id,
                    "startTime": round(current_start, 3),
                    "endTime": round(end_time, 3),
                    "duration": round(duration, 3),
                    "action": "cut" if duration >= self.silence_duration else "keep"
                })

                silence_id += 1
                current_start = None

        # keep_segmentsを生成（無音区間以外の部分）
        video_duration = self.get_video_duration(str(self.input_video))
        keep_segments = []
        last_end = 0.0

        for silence in silences:
            if silence['action'] == 'cut':
                if silence['startTime'] > last_end:
                    keep_segments.append({
                        'start': round(last_end, 3),
                        'end': round(silence['startTime'], 3)
                    })
                last_end = silence['endTime']

        # 最後のセグメント
        if last_end < video_duration:
            keep_segments.append({
                'start': round(last_end, 3),
                'end': round(video_duration, 3)
            })

        result = {
            "fps": 30,
            "silences": silences,
            "keep_segments": keep_segments,
            "summary": {
                "totalSilences": len(silences),
                "totalSilenceDuration": round(sum(s['duration'] for s in silences), 2),
                "suggestedCuts": len([s for s in silences if s['action'] == 'cut']),
                "originalDuration": round(video_duration, 2),
                "expectedDuration": round(sum(s['end'] - s['start'] for s in keep_segments), 2)
            }
        }

        # 保存
        self.cuts_dir.mkdir(parents=True, exist_ok=True)
        with open(self.cut_list_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2, ensure_ascii=False)

        print(f"  検出された無音区間: {result['summary']['totalSilences']}")
        print(f"  総無音時間: {result['summary']['totalSilenceDuration']}秒")
        print(f"  カット後の予想時間: {result['summary']['expectedDuration']}秒")
        print(f"  カットリスト: {self.cut_list_path}")

        return result

    def execute_jumpcut(self, cut_data: Dict) -> str:
        """ジャンプカットを実行"""
        print("\n" + "=" * 60)
        print("[Step 1-2] ジャンプカットを実行中...")
        print("=" * 60)

        keep_segments = cut_data['keep_segments']
        video_duration = self.get_video_duration(str(self.input_video))

        # 最後のセグメントの終端を修正
        for seg in keep_segments:
            if seg['end'] > video_duration:
                seg['end'] = video_duration

        # 短すぎるセグメントを除外
        valid_segments = [
            seg for seg in keep_segments
            if seg['end'] - seg['start'] >= 0.05
        ]

        print(f"  有効セグメント数: {len(valid_segments)}")

        # 一時ディレクトリ
        temp_dir = tempfile.mkdtemp(prefix="jumpcut_")

        try:
            # 各セグメントを抽出
            segment_files = []
            for i, seg in enumerate(valid_segments):
                output_file = os.path.join(temp_dir, f"seg_{i:04d}.mp4")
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

                if (i + 1) % 10 == 0:
                    print(f"  進捗: {i + 1}/{len(valid_segments)} セグメント処理完了")

            # concat用ファイルリスト
            concat_list_path = os.path.join(temp_dir, "concat_list.txt")
            with open(concat_list_path, 'w') as f:
                for seg_file in segment_files:
                    f.write(f"file '{seg_file}'\n")

            # 結合
            self.cut_video.parent.mkdir(parents=True, exist_ok=True)
            concat_cmd = [
                'ffmpeg', '-y',
                '-f', 'concat',
                '-safe', '0',
                '-i', concat_list_path,
                '-c:v', 'libx264',
                '-preset', 'fast',
                '-crf', '18',
                '-c:a', 'aac',
                '-b:a', '192k',
                str(self.cut_video)
            ]
            subprocess.run(concat_cmd, capture_output=True)

            # 結果確認
            cut_duration = self.get_video_duration(str(self.cut_video))
            print(f"\n  元動画: {video_duration:.2f}秒")
            print(f"  カット後: {cut_duration:.2f}秒")
            print(f"  削除時間: {video_duration - cut_duration:.2f}秒")
            print(f"  出力: {self.cut_video}")

            return str(self.cut_video)

        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    # ========================================
    # Step 2: 並列文字起こし
    # ========================================

    def split_for_transcription(self, video_path: str, temp_dir: str) -> List[Tuple[str, float]]:
        """文字起こし用に動画を分割（音声のみ抽出）"""
        duration = self.get_video_duration(video_path)
        segments = []

        video_name = Path(video_path).stem
        segment_idx = 0
        start_time = 0.0

        print(f"  動画長: {duration:.1f}秒 ({duration/60:.1f}分)")
        print(f"  セグメント長: {self.segment_duration}秒 ({self.segment_duration/60:.1f}分)")

        while start_time < duration:
            segment_path = os.path.join(temp_dir, f"{video_name}_seg{segment_idx:03d}.mp3")

            cmd = [
                "ffmpeg", "-y",
                "-ss", str(start_time),
                "-i", video_path,
                "-t", str(self.segment_duration),
                "-vn",
                "-acodec", "libmp3lame",
                "-ar", "16000",
                "-ac", "1",
                "-q:a", "2",
                segment_path
            ]
            subprocess.run(cmd, capture_output=True, check=True)

            if os.path.exists(segment_path) and os.path.getsize(segment_path) > 0:
                segments.append((segment_path, start_time))

            segment_idx += 1
            start_time += self.segment_duration

        print(f"  作成セグメント数: {len(segments)}")
        return segments

    def transcribe_parallel(self, video_path: str) -> Dict:
        """並列文字起こし"""
        print("\n" + "=" * 60)
        print("[Step 2] 並列文字起こし実行中...")
        print("=" * 60)
        print(f"  並列数: {self.workers}")
        print(f"  モデル: {self.model}")

        temp_dir = tempfile.mkdtemp(prefix="whisper_parallel_")

        try:
            # 分割
            print("\n  [2-1] 音声セグメント作成中...")
            segments = self.split_for_transcription(video_path, temp_dir)

            # 並列処理
            print(f"\n  [2-2] {len(segments)}セグメントを{self.workers}並列で処理中...")

            task_args = [
                (seg_path, start_offset, self.language, self.model)
                for seg_path, start_offset in segments
            ]

            results = []
            with ProcessPoolExecutor(max_workers=self.workers) as executor:
                futures = {
                    executor.submit(transcribe_segment, args): args[1]
                    for args in task_args
                }

                completed = 0
                for future in as_completed(futures):
                    completed += 1
                    start_offset = futures[future]
                    try:
                        result = future.result()
                        results.append(result)
                        print(f"    完了: {completed}/{len(segments)} (offset: {start_offset:.1f}s)")
                    except Exception as e:
                        print(f"    エラー (offset {start_offset}s): {e}")
                        results.append({"error": str(e), "start_offset": start_offset})

            # マージ
            print("\n  [2-3] 結果をマージ中...")
            merged = self._merge_results(results)

            # 保存
            self.transcripts_dir.mkdir(parents=True, exist_ok=True)
            with open(self.transcript_path, 'w', encoding='utf-8') as f:
                json.dump(merged, f, ensure_ascii=False, indent=2)

            print(f"\n  セグメント数: {len(merged['segments'])}")
            print(f"  ワード数: {len(merged.get('words', []))}")
            print(f"  出力: {self.transcript_path}")

            return merged

        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def _merge_results(self, results: List[Dict]) -> Dict:
        """複数セグメントの結果をマージ"""
        sorted_results = sorted(
            [r for r in results if "error" not in r],
            key=lambda x: x.get("start_offset", 0)
        )

        merged = {
            "text": "",
            "language": self.language,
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

        merged["text"] = "".join(seg.get("text", "") for seg in merged["segments"])
        merged["words"] = sorted(merged["words"], key=lambda x: x.get("start", 0))

        return merged

    # ========================================
    # メイン実行
    # ========================================

    def run(self, skip_jumpcut: bool = False) -> Dict:
        """ワークフロー実行"""
        print("\n" + "=" * 60)
        print("動画編集ワークフロー開始")
        print("=" * 60)
        print(f"入力: {self.input_video}")
        print(f"出力ディレクトリ: {self.output_dir}")
        print()

        # Step 1: ジャンプカット
        if skip_jumpcut:
            print("[Step 1] ジャンプカットをスキップ")
            video_for_transcription = str(self.input_video)
        else:
            cut_data = self.detect_silence()
            video_for_transcription = self.execute_jumpcut(cut_data)

        # Step 2: 並列文字起こし
        transcript = self.transcribe_parallel(video_for_transcription)

        print("\n" + "=" * 60)
        print("ワークフロー完了")
        print("=" * 60)
        print(f"  カット動画: {self.cut_video if not skip_jumpcut else 'スキップ'}")
        print(f"  文字起こし: {self.transcript_path}")
        print(f"  次のステップ: python scripts/convert_srt.py {self.transcript_path}")

        return {
            "cut_video": str(self.cut_video) if not skip_jumpcut else None,
            "transcript": str(self.transcript_path),
            "segments": len(transcript['segments']),
            "words": len(transcript.get('words', []))
        }


def transcribe_segment(args: Tuple[str, float, str, str]) -> Dict:
    """1セグメントの文字起こし（マルチプロセス用）"""
    segment_path, start_offset, language, model = args

    try:
        import mlx_whisper
    except ImportError:
        return {"error": "mlx-whisper not installed", "start_offset": start_offset}

    try:
        response = mlx_whisper.transcribe(
            segment_path,
            path_or_hf_repo=model,
            language=language,
            word_timestamps=True,
            verbose=False
        )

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

        return result

    except Exception as e:
        return {"error": str(e), "start_offset": start_offset}


def main():
    parser = argparse.ArgumentParser(
        description="動画編集ワークフロー（ジャンプカット → 並列文字起こし）",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
使用例:
    # 基本的な使用法
    python scripts/video_workflow.py public/main-video.MOV

    # ジャンプカットをスキップ（既存のカット動画を使用）
    python scripts/video_workflow.py public/main-video-cut.mp4 --skip-jumpcut

    # 8並列で処理
    python scripts/video_workflow.py public/main-video.MOV -w 8

    # 無音検出の閾値を調整
    python scripts/video_workflow.py public/main-video.MOV --silence-db -45

    # 5分セグメントで分割
    python scripts/video_workflow.py public/main-video.MOV --segment-duration 300
"""
    )
    parser.add_argument("video_path", help="動画ファイルのパス")
    parser.add_argument("-o", "--output-dir", default=".", help="出力ディレクトリ")
    parser.add_argument("-w", "--workers", type=int, default=DEFAULT_WORKERS,
                        help=f"並列ワーカー数（デフォルト: {DEFAULT_WORKERS}）")
    parser.add_argument("-s", "--segment-duration", type=int, default=DEFAULT_SEGMENT_DURATION,
                        help=f"セグメント長（秒）（デフォルト: {DEFAULT_SEGMENT_DURATION}）")
    parser.add_argument("--silence-db", type=int, default=DEFAULT_SILENCE_THRESHOLD,
                        help=f"無音判定閾値（dB）（デフォルト: {DEFAULT_SILENCE_THRESHOLD}）")
    parser.add_argument("--silence-duration", type=float, default=DEFAULT_SILENCE_DURATION,
                        help=f"無音判定時間（秒）（デフォルト: {DEFAULT_SILENCE_DURATION}）")
    parser.add_argument("-l", "--language", default="ja", help="言語コード（デフォルト: ja）")
    parser.add_argument("-m", "--model", default="mlx-community/whisper-large-v3-mlx",
                        help="Whisperモデル名")
    parser.add_argument("--skip-jumpcut", action="store_true",
                        help="ジャンプカットをスキップ")

    args = parser.parse_args()

    workflow = VideoWorkflow(
        input_video=args.video_path,
        output_dir=args.output_dir,
        workers=args.workers,
        segment_duration=args.segment_duration,
        silence_threshold=args.silence_db,
        silence_duration=args.silence_duration,
        language=args.language,
        model=args.model
    )

    workflow.run(skip_jumpcut=args.skip_jumpcut)


if __name__ == "__main__":
    main()
