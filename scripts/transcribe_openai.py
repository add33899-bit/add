#!/usr/bin/env python3
"""
OpenAI Whisper APIを使った文字起こし

使用方法:
  export OPENAI_API_KEY="your-api-key"
  python3 scripts/transcribe_openai.py

または:
  python3 scripts/transcribe_openai.py --api-key "your-api-key"
"""

import os
import json
import argparse
import subprocess
import tempfile
from pathlib import Path

try:
    from openai import OpenAI
except ImportError:
    print("openaiパッケージがインストールされていません")
    print("インストール: pip install openai")
    exit(1)

# 設定
BASE = Path('/Applications/project-C')
INPUT_VIDEO = BASE / 'public' / 'main-video.mp4'
OUTPUT_JSON = BASE / 'src' / 'transcripts' / 'whisper.json'
TEMP_DIR = BASE / 'temp_whisper_openai'

# OpenAI Whisper APIの制限: 25MB
MAX_FILE_SIZE_MB = 25
CHUNK_DURATION_SEC = 600  # 10分ごとに分割


def extract_audio(video_path: Path, output_path: Path):
    """動画から音声を抽出（MP3形式、モノラル）"""
    print(f"音声抽出中: {video_path.name}")

    cmd = [
        'ffmpeg', '-y', '-hide_banner', '-loglevel', 'warning',
        '-i', str(video_path),
        '-vn',  # 映像なし
        '-ac', '1',  # モノラル
        '-ar', '16000',  # 16kHz
        '-b:a', '64k',  # 低ビットレート（ファイルサイズ削減）
        str(output_path)
    ]

    subprocess.run(cmd, check=True)
    print(f"  出力: {output_path.name} ({output_path.stat().st_size / 1024 / 1024:.1f} MB)")


def get_audio_duration(audio_path: Path) -> float:
    """音声ファイルの長さを取得"""
    cmd = [
        'ffprobe', '-v', 'quiet',
        '-show_entries', 'format=duration',
        '-of', 'csv=p=0',
        str(audio_path)
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    return float(result.stdout.strip())


def split_audio(audio_path: Path, chunk_duration: int, output_dir: Path) -> list:
    """音声を指定秒数ごとに分割"""
    total_duration = get_audio_duration(audio_path)
    chunks = []

    start = 0
    chunk_idx = 0

    while start < total_duration:
        chunk_path = output_dir / f"chunk_{chunk_idx:03d}.mp3"
        duration = min(chunk_duration, total_duration - start)

        cmd = [
            'ffmpeg', '-y', '-hide_banner', '-loglevel', 'warning',
            '-i', str(audio_path),
            '-ss', str(start),
            '-t', str(duration),
            '-c:a', 'libmp3lame',
            '-b:a', '64k',
            str(chunk_path)
        ]

        subprocess.run(cmd, check=True)

        chunks.append({
            'path': chunk_path,
            'start_offset': start,
            'duration': duration
        })

        start += chunk_duration
        chunk_idx += 1

    print(f"  {len(chunks)}個のチャンクに分割")
    return chunks


def transcribe_chunk(client: OpenAI, chunk_path: Path, language: str = "ja") -> dict:
    """OpenAI APIで文字起こし"""
    with open(chunk_path, 'rb') as audio_file:
        response = client.audio.transcriptions.create(
            model="whisper-1",
            file=audio_file,
            language=language,
            response_format="verbose_json",
            timestamp_granularities=["word", "segment"]
        )

    return response


def merge_transcriptions(transcriptions: list) -> dict:
    """複数チャンクの文字起こし結果をマージ"""
    merged = {
        "text": "",
        "language": "ja",
        "segments": []
    }

    segment_id = 0

    for trans_data in transcriptions:
        response = trans_data['response']
        offset = trans_data['offset']

        # テキストを結合
        if merged["text"]:
            merged["text"] += " "
        merged["text"] += response.text

        # ワード情報を取得（トップレベルにある）
        all_words = []
        if hasattr(response, 'words') and response.words:
            for w in response.words:
                all_words.append({
                    "word": w.word,
                    "start": w.start + offset,
                    "end": w.end + offset
                })

        # セグメントをマージ（オフセットを加算）
        for seg in response.segments:
            seg_start = seg.start + offset
            seg_end = seg.end + offset

            # このセグメントに属するワードを抽出
            seg_words = [w for w in all_words if w['start'] >= seg_start - 0.1 and w['end'] <= seg_end + 0.1]

            merged["segments"].append({
                "id": segment_id,
                "start": seg_start,
                "end": seg_end,
                "text": seg.text,
                "words": seg_words
            })
            segment_id += 1

    return merged


def transcribe_with_openai(video_path: Path, output_path: Path, api_key: str, language: str = "ja"):
    """OpenAI APIを使って動画を文字起こし"""

    # OpenAIクライアント初期化
    client = OpenAI(api_key=api_key)

    # 一時ディレクトリ作成
    TEMP_DIR.mkdir(parents=True, exist_ok=True)

    try:
        # 1. 音声抽出
        audio_path = TEMP_DIR / "audio.mp3"
        extract_audio(video_path, audio_path)

        # 2. ファイルサイズチェック
        file_size_mb = audio_path.stat().st_size / 1024 / 1024

        transcriptions = []

        if file_size_mb <= MAX_FILE_SIZE_MB:
            # 25MB以下ならそのまま送信
            print(f"\n文字起こし中（単一ファイル）...")
            response = transcribe_chunk(client, audio_path, language)
            transcriptions.append({
                'response': response,
                'offset': 0
            })
        else:
            # 25MB超過の場合は分割
            print(f"\nファイルサイズ超過（{file_size_mb:.1f}MB）、分割処理...")
            chunks = split_audio(audio_path, CHUNK_DURATION_SEC, TEMP_DIR)

            for i, chunk in enumerate(chunks):
                print(f"  チャンク {i+1}/{len(chunks)} 処理中...")
                response = transcribe_chunk(client, chunk['path'], language)
                transcriptions.append({
                    'response': response,
                    'offset': chunk['start_offset']
                })

        # 3. 結果をマージ
        print("\n結果をマージ中...")
        result = merge_transcriptions(transcriptions)

        # 4. 出力
        output_path.parent.mkdir(parents=True, exist_ok=True)
        with open(output_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, ensure_ascii=False, indent=2)

        print(f"\n出力: {output_path}")
        print(f"セグメント数: {len(result['segments'])}")

        # 統計
        total_words = sum(len(seg.get('words', [])) for seg in result['segments'])
        print(f"ワード数: {total_words}")

        return result

    finally:
        # 一時ファイル削除
        import shutil
        if TEMP_DIR.exists():
            shutil.rmtree(TEMP_DIR)
            print("一時ファイルを削除しました")


def main():
    parser = argparse.ArgumentParser(description='OpenAI Whisper APIで文字起こし')
    parser.add_argument('-i', '--input', type=Path, default=INPUT_VIDEO,
                        help=f'入力動画ファイル（デフォルト: {INPUT_VIDEO}）')
    parser.add_argument('-o', '--output', type=Path, default=OUTPUT_JSON,
                        help=f'出力JSONファイル（デフォルト: {OUTPUT_JSON}）')
    parser.add_argument('--api-key', type=str, default=None,
                        help='OpenAI APIキー（または環境変数 OPENAI_API_KEY）')
    parser.add_argument('-l', '--language', type=str, default='ja',
                        help='言語コード（デフォルト: ja）')

    args = parser.parse_args()

    # APIキー取得
    api_key = args.api_key or os.environ.get('OPENAI_API_KEY')
    if not api_key:
        print("エラー: OpenAI APIキーが設定されていません")
        print("  --api-key オプションで指定するか、")
        print("  環境変数 OPENAI_API_KEY を設定してください")
        print()
        print("例:")
        print("  export OPENAI_API_KEY='sk-...'")
        print("  python3 scripts/transcribe_openai.py")
        exit(1)

    # 入力ファイル確認
    if not args.input.exists():
        print(f"エラー: 入力ファイルが見つかりません: {args.input}")
        exit(1)

    print("=" * 60)
    print("OpenAI Whisper API 文字起こし")
    print("=" * 60)
    print(f"\n入力: {args.input}")
    print(f"出力: {args.output}")
    print(f"言語: {args.language}")

    transcribe_with_openai(args.input, args.output, api_key, args.language)

    print("\n" + "=" * 60)
    print("完了！")
    print("=" * 60)


if __name__ == '__main__':
    main()
