#!/usr/bin/env python3
"""
ローカルWhisper（mlx-whisper）を使用した音声文字起こしスクリプト
ワードタイムスタンプ付きでJSONを出力

使い方:
    source venv/bin/activate
    python scripts/transcribe_local.py public/audio.mp3
    python scripts/transcribe_local.py public/audio.mp3 -o transcripts/output.json
    python scripts/transcribe_local.py audio.mp3 -m large-v3  # 高精度モデル
"""

import argparse
import json
import sys
from pathlib import Path

try:
    import mlx_whisper
except ImportError:
    print("Error: mlx-whisper package not installed")
    print("Run: source venv/bin/activate && pip install mlx-whisper")
    sys.exit(1)


def transcribe_audio(
    audio_path: str,
    output_path: str = None,
    language: str = "ja",
    model: str = "mlx-community/whisper-large-v3-mlx"
) -> dict:
    """
    音声ファイルをローカルWhisperで文字起こし

    Args:
        audio_path: 音声ファイルのパス
        output_path: 出力JSONファイルのパス（省略時は自動生成）
        language: 言語コード（ja, en等）
        model: Whisperモデル名

    Returns:
        文字起こし結果のdict
    """
    # ファイル存在確認
    audio_file = Path(audio_path)
    if not audio_file.exists():
        print(f"Error: File not found: {audio_path}")
        sys.exit(1)

    # 出力パス生成
    if output_path is None:
        output_dir = Path("transcripts")
        output_dir.mkdir(exist_ok=True)
        output_path = output_dir / f"{audio_file.stem}.json"
    else:
        output_path = Path(output_path)
        output_path.parent.mkdir(parents=True, exist_ok=True)

    print(f"Transcribing: {audio_path}")
    print(f"Model: {model}")
    print(f"Language: {language}")
    print(f"Output: {output_path}")
    print()

    # mlx-whisper で文字起こし（word_timestamps=True でワードタイムスタンプ取得）
    response = mlx_whisper.transcribe(
        str(audio_file),
        path_or_hf_repo=model,
        language=language,
        word_timestamps=True,
        verbose=True
    )

    # 結果を整形
    result = {
        "text": response.get("text", ""),
        "language": response.get("language", language),
        "segments": []
    }

    # セグメントとワード情報を追加
    for segment in response.get("segments", []):
        seg_dict = {
            "id": segment.get("id", 0),
            "start": segment.get("start", 0),
            "end": segment.get("end", 0),
            "text": segment.get("text", ""),
            "words": []
        }

        # ワードタイムスタンプを追加
        if "words" in segment:
            seg_dict["words"] = [
                {
                    "word": w.get("word", ""),
                    "start": w.get("start", 0),
                    "end": w.get("end", 0)
                }
                for w in segment["words"]
            ]

        result["segments"].append(seg_dict)

    # 全ワードをフラットに保存
    all_words = []
    for segment in response.get("segments", []):
        if "words" in segment:
            all_words.extend([
                {
                    "word": w.get("word", ""),
                    "start": w.get("start", 0),
                    "end": w.get("end", 0)
                }
                for w in segment["words"]
            ])
    if all_words:
        result["words"] = all_words

    # JSON保存
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)

    print(f"\n✅ Transcription complete!")
    print(f"   Segments: {len(result['segments'])}")
    print(f"   Words: {len(result.get('words', []))}")
    print(f"   Output: {output_path}")

    return result


def main():
    parser = argparse.ArgumentParser(
        description="ローカルWhisper（mlx-whisper）で音声文字起こし"
    )
    parser.add_argument("audio_path", help="音声ファイルのパス")
    parser.add_argument("-o", "--output", help="出力JSONファイルのパス")
    parser.add_argument("-l", "--language", default="ja", help="言語コード（デフォルト: ja）")
    parser.add_argument(
        "-m", "--model",
        default="mlx-community/whisper-large-v3-mlx",
        help="モデル名（デフォルト: mlx-community/whisper-large-v3-mlx）"
    )

    args = parser.parse_args()

    transcribe_audio(
        audio_path=args.audio_path,
        output_path=args.output,
        language=args.language,
        model=args.model
    )


if __name__ == "__main__":
    main()
