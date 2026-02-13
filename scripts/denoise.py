#!/usr/bin/env python3
"""
ノイズ除去スクリプト

ffmpegのafftdnフィルターを使用して音声ノイズを除去します。

使用例:
    python scripts/denoise.py public/main-video.mp4
    python scripts/denoise.py public/main-video.mp4 -o public/denoised.mp4
    python scripts/denoise.py public/main-video.mp4 --strength 15
"""

import subprocess
import os
import sys
import argparse


def parse_args():
    """引数をパース"""
    parser = argparse.ArgumentParser(
        description='動画の音声ノイズを除去'
    )
    parser.add_argument(
        'input',
        nargs='?',
        default='public/main-video.mp4',
        help='入力動画ファイル（デフォルト: public/main-video.mp4）'
    )
    parser.add_argument(
        '-o', '--output',
        default=None,
        help='出力動画ファイル（デフォルト: 入力ファイル名-denoised.mp4）'
    )
    parser.add_argument(
        '-s', '--strength',
        type=float,
        default=12,
        help='ノイズ除去強度（0-100、デフォルト: 12）'
    )
    parser.add_argument(
        '--noise-floor',
        type=float,
        default=-50,
        help='ノイズフロア（dB、デフォルト: -50）'
    )
    parser.add_argument(
        '--highpass',
        type=int,
        default=80,
        help='ハイパスフィルター周波数（Hz、デフォルト: 80）'
    )
    parser.add_argument(
        '--lowpass',
        type=int,
        default=8000,
        help='ローパスフィルター周波数（Hz、デフォルト: 8000）'
    )
    parser.add_argument(
        '--no-bandpass',
        action='store_true',
        help='バンドパスフィルターを無効化'
    )
    return parser.parse_args()


def get_duration(input_file):
    """動画の長さを取得"""
    result = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "default=noprint_wrappers=1:nokey=1", input_file],
        capture_output=True, text=True
    )
    return float(result.stdout.strip())


def denoise(input_file, output_file, strength, noise_floor, highpass, lowpass, use_bandpass):
    """ノイズ除去のメイン処理"""
    # 入力ファイルの確認
    if not os.path.exists(input_file):
        print(f"エラー: 入力ファイルが見つかりません: {input_file}")
        sys.exit(1)

    # 出力ファイル名の決定
    if output_file is None:
        base, ext = os.path.splitext(input_file)
        output_file = f"{base}-denoised{ext}"

    print(f"ノイズ除去を開始...")
    print(f"  入力: {input_file}")
    print(f"  出力: {output_file}")
    print(f"  強度: {strength}")
    print(f"  ノイズフロア: {noise_floor}dB")

    # オーディオフィルターを構築
    audio_filters = []

    # 1. afftdn（FFTベースのノイズ除去）
    # nr: ノイズ除去量（dB）
    # nf: ノイズフロア（dB）
    # tn: トラッキングノイズを有効化
    audio_filters.append(f"afftdn=nr={strength}:nf={noise_floor}:tn=1")

    # 2. バンドパスフィルター（オプション）
    if use_bandpass:
        print(f"  ハイパス: {highpass}Hz")
        print(f"  ローパス: {lowpass}Hz")
        audio_filters.append(f"highpass=f={highpass}")
        audio_filters.append(f"lowpass=f={lowpass}")

    # 3. 音量正規化（ノイズ除去後の音量補正）
    audio_filters.append("dynaudnorm=p=0.9:m=10")

    audio_filter_str = ",".join(audio_filters)

    # ffmpegコマンドを構築
    cmd = [
        "ffmpeg", "-y",
        "-i", input_file,
        "-vcodec", "copy",  # 映像はコピー（再エンコードなし）
        "-af", audio_filter_str,
        "-c:a", "aac", "-b:a", "192k",
        output_file
    ]

    print(f"\n処理中...")

    # 実行
    process = subprocess.Popen(
        cmd,
        stderr=subprocess.PIPE,
        text=True,
        bufsize=1
    )

    # 進捗表示
    for line in process.stderr:
        if "time=" in line:
            # 進捗を抽出して表示
            import re
            time_match = re.search(r"time=(\d+:\d+:\d+\.\d+)", line)
            if time_match:
                print(f"\r  処理中: {time_match.group(1)}", end="", flush=True)

    process.wait()

    if process.returncode != 0:
        print(f"\nエラー: ffmpegが失敗しました")
        sys.exit(1)

    # 結果を表示
    input_duration = get_duration(input_file)
    output_duration = get_duration(output_file)
    output_size = os.path.getsize(output_file) / (1024 * 1024)

    print(f"\n\n完了!")
    print(f"  動画の長さ: {input_duration:.1f}秒 ({input_duration/60:.1f}分)")
    print(f"  出力サイズ: {output_size:.1f}MB")
    print(f"  出力ファイル: {output_file}")

    return output_file


def main():
    args = parse_args()

    print("=" * 50)
    print("ノイズ除去")
    print("=" * 50)

    denoise(
        args.input,
        args.output,
        args.strength,
        args.noise_floor,
        args.highpass,
        args.lowpass,
        not args.no_bandpass
    )


if __name__ == "__main__":
    main()
