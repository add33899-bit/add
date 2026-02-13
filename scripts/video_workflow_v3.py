#!/usr/bin/env python3
"""
動画編集ワークフロー v3 - 高速最適化版

主な改善点:
1. ストリームコピーで再エンコード回避（concat時）
2. 5分セグメントで並列効率向上
3. 軽量モデル（base）をデフォルトに

使い方:
    source venv/bin/activate
    python scripts/video_workflow_v3.py public/main-video.MOV
    python scripts/video_workflow_v3.py public/main-video.MOV -w 8  # 8並列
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
import time

DEFAULT_SEGMENT_DURATION = 300  # 5分（並列効率最適化）
DEFAULT_WORKERS = 4
DEFAULT_SILENCE_THRESHOLD = -45  # dB（より積極的に無音判定）
DEFAULT_SILENCE_DURATION = 0.08  # 秒（0.08秒以上の無音をカット - より細かく）
DEFAULT_MODEL = "mlx-community/whisper-base-mlx"  # 高速モデル
DEFAULT_MARGIN = 0.05  # 秒（カット前後のマージン - 小さめで自然なカット）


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


def get_video_codec(video_path: str) -> str:
    """動画のコーデックを取得"""
    cmd = [
        "ffprobe", "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=codec_name",
        "-of", "default=noprint_wrappers=1:nokey=1",
        video_path
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return result.stdout.strip()


def format_time(seconds: float) -> str:
    """秒を分:秒形式に変換"""
    mins = int(seconds // 60)
    secs = int(seconds % 60)
    return f"{mins}分{secs}秒"


def split_audio_segments(
    video_path: str,
    output_dir: str,
    segment_duration: int
) -> List[SegmentInfo]:
    """音声セグメントを並列で作成"""
    duration = get_video_duration(video_path)
    video_name = Path(video_path).stem
    segments = []

    print(f"  動画長: {duration:.1f}秒 ({format_time(duration)})")
    print(f"  セグメント長: {segment_duration}秒 ({segment_duration//60}分)")

    idx = 0
    start = 0.0

    while start < duration:
        seg_duration = min(segment_duration, duration - start)
        seg_path = os.path.join(output_dir, f"{video_name}_seg{idx:03d}.mp3")

        cmd = [
            "ffmpeg", "-y", "-loglevel", "error",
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


class VideoWorkflowV3:
    """高速最適化版ワークフロー"""

    def __init__(
        self,
        input_video: str,
        output_dir: str = ".",
        workers: int = DEFAULT_WORKERS,
        segment_duration: int = DEFAULT_SEGMENT_DURATION,
        silence_db: int = DEFAULT_SILENCE_THRESHOLD,
        silence_duration: float = DEFAULT_SILENCE_DURATION,
        language: str = "ja",
        model: str = DEFAULT_MODEL,
        jumpcut_only: bool = False,
        margin: float = DEFAULT_MARGIN
    ):
        self.input_video = Path(input_video)
        self.output_dir = Path(output_dir)
        self.workers = workers
        self.segment_duration = segment_duration
        self.silence_db = silence_db
        self.silence_duration = silence_duration
        self.language = language
        self.model = model
        self.jumpcut_only = jumpcut_only
        self.margin = margin  # カット前後のマージン

        # 出力パス
        self.cut_video = self.output_dir / "public" / f"{self.input_video.stem}-cut.mp4"
        self.cuts_dir = self.output_dir / "cuts"
        self.transcripts_dir = self.output_dir / "transcripts"

    def run(self) -> Dict:
        """ワークフロー実行"""
        start_time = time.time()

        print("=" * 60)
        print("動画編集ワークフロー v3（高速最適化版）")
        print("=" * 60)
        print(f"入力: {self.input_video}")
        print(f"並列数: {self.workers}")
        print(f"モデル: {self.model}")
        print(f"カットマージン: {self.margin}秒")
        print()

        temp_dir = tempfile.mkdtemp(prefix="video_workflow_v3_")
        step_times = {}

        try:
            # Step 1: 音声セグメント分割
            step_start = time.time()
            print("[Step 1] 音声セグメント分割")
            print("-" * 40)
            audio_segments = split_audio_segments(
                str(self.input_video),
                temp_dir,
                self.segment_duration
            )
            step_times["セグメント分割"] = time.time() - step_start
            print(f"  完了: {format_time(step_times['セグメント分割'])}")
            print()

            # Step 2: 並列無音検出
            step_start = time.time()
            print("[Step 2] 並列無音検出")
            print("-" * 40)
            silence_results = self._parallel_silence_detection(audio_segments)
            step_times["無音検出"] = time.time() - step_start
            print(f"  完了: {format_time(step_times['無音検出'])}")
            print()

            # Step 3: 高速ジャンプカット（ストリームコピー）
            step_start = time.time()
            print("[Step 3] 高速ジャンプカット（ストリームコピー）")
            print("-" * 40)
            cut_video_path = self._fast_jumpcut(silence_results, temp_dir)
            step_times["ジャンプカット"] = time.time() - step_start
            print(f"  完了: {format_time(step_times['ジャンプカット'])}")
            print()

            transcript = {"segments": [], "words": []}

            # Step 4: 文字起こし（jumpcut_onlyでない場合のみ）
            if not self.jumpcut_only:
                step_start = time.time()
                print("[Step 4] 並列文字起こし")
                print("-" * 40)
                cut_audio_segments = split_audio_segments(
                    cut_video_path,
                    temp_dir,
                    self.segment_duration
                )
                transcript = self._parallel_transcription(cut_audio_segments)
                step_times["文字起こし"] = time.time() - step_start
                print(f"  完了: {format_time(step_times['文字起こし'])}")
                print()

                # Step 5: 字幕データ生成（1行ルール）
                step_start = time.time()
                print("[Step 5] 字幕データ生成（1行ルール）")
                print("-" * 40)
                self._generate_subtitle_data(transcript)
                step_times["字幕生成"] = time.time() - step_start
                print(f"  完了: {format_time(step_times['字幕生成'])}")
                print()

            # 完了サマリー
            total_time = time.time() - start_time
            print("=" * 60)
            print("完了サマリー")
            print("=" * 60)
            print(f"  カット動画: {self.cut_video}")
            if not self.jumpcut_only:
                print(f"  文字起こし: {self.transcripts_dir / f'{self.input_video.stem}-cut.json'}")
            print()
            print("処理時間内訳:")
            for step, duration in step_times.items():
                print(f"  {step}: {format_time(duration)}")
            print(f"  ─────────────")
            print(f"  合計: {format_time(total_time)}")

            return {
                "cut_video": str(self.cut_video),
                "transcript_segments": len(transcript["segments"]),
                "transcript_words": len(transcript.get("words", [])),
                "total_time": total_time,
                "step_times": step_times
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
                print(f"    [{completed}/{len(segments)}] セグメント{result['segment_index']}: {silence_count}個")

        # ソートしてマージ
        results.sort(key=lambda x: x["segment_index"])
        all_silences = []
        for r in results:
            all_silences.extend(r.get("silences", []))

        all_silences.sort(key=lambda x: x["startTime"])

        total_silence = sum(s["duration"] for s in all_silences)
        print(f"\n  検出無音区間: {len(all_silences)}個 ({format_time(total_silence)})")

        # 保存
        self.cuts_dir.mkdir(parents=True, exist_ok=True)
        video_duration = get_video_duration(str(self.input_video))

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

        cut_data = {
            "silences": all_silences,
            "keep_segments": keep_segments,
            "summary": {
                "totalSilences": len(all_silences),
                "totalSilenceDuration": round(total_silence, 2),
                "originalDuration": round(video_duration, 2)
            }
        }

        with open(self.cuts_dir / "cut_list.json", "w", encoding="utf-8") as f:
            json.dump(cut_data, f, indent=2, ensure_ascii=False)

        return all_silences

    def _fast_jumpcut(self, silences: List[Dict], temp_dir: str) -> str:
        """高速ジャンプカット（ストリームコピー使用）"""
        video_duration = get_video_duration(str(self.input_video))
        video_codec = get_video_codec(str(self.input_video))

        # コーデックに応じたビットストリームフィルターを選択
        if video_codec == "hevc":
            bsf_filter = "hevc_mp4toannexb"
        else:
            bsf_filter = "h264_mp4toannexb"

        # keep_segments生成（マージン付き - 発話の先頭/末尾が切れるのを防ぐ）
        keep_segments = []
        last_end = 0.0
        for silence in silences:
            if silence["startTime"] > last_end + 0.05:
                # 無音終了時点から少し早く開始（マージン分前倒し）
                seg_start = max(0, last_end - self.margin)
                # 無音開始時点まで少し長く保持（マージン分延長）
                seg_end = min(video_duration, silence["startTime"] + self.margin)
                keep_segments.append({
                    "start": seg_start,
                    "end": seg_end
                })
            last_end = silence["endTime"]

        if last_end < video_duration:
            seg_start = max(0, last_end - self.margin)
            keep_segments.append({
                "start": seg_start,
                "end": video_duration
            })

        # 重複するセグメントをマージ（マージンにより重複が発生する可能性）
        merged_segments = []
        for seg in keep_segments:
            if merged_segments and seg["start"] <= merged_segments[-1]["end"]:
                # 前のセグメントと重複している場合、マージ
                merged_segments[-1]["end"] = max(merged_segments[-1]["end"], seg["end"])
            else:
                merged_segments.append(seg.copy())

        valid_segments = [s for s in merged_segments if s["end"] - s["start"] >= 0.05]
        print(f"  有効セグメント数: {len(valid_segments)}")

        # 各セグメントを抽出（音声は再エンコードで正確なカット）
        segment_files = []
        for i, seg in enumerate(valid_segments):
            output_file = os.path.join(temp_dir, f"cut_seg_{i:04d}.ts")
            segment_files.append(output_file)

            # 音声再エンコード + 映像ストリームコピー（正確なカットのため）
            cmd = [
                'ffmpeg', '-y', '-loglevel', 'error',
                '-ss', str(seg['start']),
                '-i', str(self.input_video),
                '-t', str(seg['end'] - seg['start']),
                '-c:v', 'copy',  # 映像はストリームコピー
                '-c:a', 'aac', '-b:a', '192k',  # 音声は再エンコード（正確なカット）
                '-bsf:v', bsf_filter,
                '-f', 'mpegts',
                output_file
            ]
            subprocess.run(cmd, capture_output=True)

            if (i + 1) % 100 == 0:
                print(f"    進捗: {i + 1}/{len(valid_segments)}")

        print(f"    進捗: {len(valid_segments)}/{len(valid_segments)}")

        # concat（映像コピー、音声コピー）
        print("  セグメント結合中...")
        self.cut_video.parent.mkdir(parents=True, exist_ok=True)

        # TSファイルを直接結合
        concat_input = "|".join(segment_files)
        concat_cmd = [
            'ffmpeg', '-y', '-loglevel', 'error',
            '-i', f"concat:{concat_input}",
            '-c', 'copy',
            '-bsf:a', 'aac_adtstoasc',
            str(self.cut_video)
        ]
        subprocess.run(concat_cmd, capture_output=True)

        cut_duration = get_video_duration(str(self.cut_video))
        print(f"\n  元動画: {format_time(video_duration)}")
        print(f"  カット後: {format_time(cut_duration)}")
        print(f"  削除時間: {format_time(video_duration - cut_duration)}")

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
                    print(f"    [{completed}/{len(segments)}] セグメント{result['segment_index']}: {seg_count}個")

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

    def _generate_subtitle_data(self, transcript: Dict):
        """字幕データ生成（1行ルール）"""
        segments = transcript.get("segments", [])
        fps = 30

        # スタイル判定関数
        def determine_style(text: str) -> tuple:
            warning_words = ['大損', '溶ける', '解ける', '失敗', '危険', '地雷', 'ダメ', '怖い']
            success_words = ['簡単', '放置', '完成', '稼げ', 'すごい', 'OK']
            emphasis_words = ['結論', '重要', '違います', 'ポイント']

            for w in warning_words:
                if w in text:
                    return "warning", "slideIn", w
            for w in success_words:
                if w in text:
                    return "success", "slideIn", w
            for w in emphasis_words:
                if w in text:
                    return "emphasis", "slideIn", w
            return "normal", "fadeOnly", ""

        # TypeScript生成
        lines = [
            "import type { SubtitleSegment } from './types';",
            "",
            f"// FPS: {fps}",
            f"// 自動生成: {len(segments)}セグメント（1行ルール）",
            "",
            "export const subtitleData: SubtitleSegment[] = ["
        ]

        for i, seg in enumerate(segments):
            text = seg.get("text", "").strip().replace('\n', '')
            if not text:
                continue

            start_time = seg.get("start", 0)
            end_time = seg.get("end", 0)
            start_frame = int(start_time * fps)
            end_frame = int(end_time * fps)

            style, animation, highlight = determine_style(text)
            escaped = text.replace('\\', '\\\\').replace('"', '\\"')

            lines.append(f'  {{')
            lines.append(f'    id: {i + 1},')
            lines.append(f'    startFrame: {start_frame},')
            lines.append(f'    endFrame: {end_frame},')
            lines.append(f'    text: "{escaped}",')
            lines.append(f'    style: "{style}",')
            lines.append(f'    highlight: "{highlight}",')
            lines.append(f'    animation: "{animation}"')
            lines.append(f'  }},')

        lines.append("];")
        lines.append("")

        # 出力
        subtitle_path = self.output_dir / "src" / "Subtitles" / "subtitleData.ts"
        subtitle_path.parent.mkdir(parents=True, exist_ok=True)

        with open(subtitle_path, "w", encoding="utf-8") as f:
            f.write('\n'.join(lines))

        print(f"  字幕数: {len(segments)}")
        print(f"  出力: {subtitle_path}")


def main():
    parser = argparse.ArgumentParser(
        description="動画編集ワークフロー v3（高速最適化版）"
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
    parser.add_argument("-m", "--model", default=DEFAULT_MODEL,
                        help=f"Whisperモデル名（デフォルト: {DEFAULT_MODEL}）")
    parser.add_argument("--jumpcut-only", action="store_true",
                        help="ジャンプカットのみ実行（文字起こしをスキップ）")
    parser.add_argument("--margin", type=float, default=DEFAULT_MARGIN,
                        help=f"カット前後のマージン（秒）（デフォルト: {DEFAULT_MARGIN}）")

    args = parser.parse_args()

    workflow = VideoWorkflowV3(
        input_video=args.video_path,
        output_dir=args.output_dir,
        workers=args.workers,
        segment_duration=args.segment_duration,
        silence_db=args.silence_db,
        language=args.language,
        model=args.model,
        jumpcut_only=args.jumpcut_only,
        margin=args.margin
    )

    workflow.run()


if __name__ == "__main__":
    main()
