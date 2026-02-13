#!/usr/bin/env python3
"""
無音検出結果を解析してJSONファイルを生成
"""
import json
import re
import sys

def parse_silence_file(input_file, fps=30):
    """
    ffmpegのsilencedetect出力を解析
    """
    silences = []
    silence_id = 1
    current_start = None

    with open(input_file, 'r') as f:
        for line in f:
            # silence_start を検出
            start_match = re.search(r'silence_start: ([\d.]+)', line)
            if start_match:
                current_start = float(start_match.group(1))

            # silence_end を検出
            end_match = re.search(r'silence_end: ([\d.]+) \| silence_duration: ([\d.]+)', line)
            if end_match and current_start is not None:
                end_time = float(end_match.group(1))
                duration = float(end_match.group(2))

                # フレーム数に変換
                start_frame = int(current_start * fps)
                end_frame = int(end_time * fps)

                silences.append({
                    "id": silence_id,
                    "startTime": round(current_start, 3),
                    "endTime": round(end_time, 3),
                    "startFrame": start_frame,
                    "endFrame": end_frame,
                    "duration": round(duration, 3),
                    "action": "cut" if duration >= 0.3 else "keep"
                })

                silence_id += 1
                current_start = None

    # サマリー生成
    total_silences = len(silences)
    total_duration = sum(s['duration'] for s in silences)
    suggested_cuts = len([s for s in silences if s['action'] == 'cut'])

    output = {
        "fps": fps,
        "silences": silences,
        "summary": {
            "totalSilences": total_silences,
            "totalSilenceDuration": round(total_duration, 2),
            "suggestedCuts": suggested_cuts
        }
    }

    return output

def generate_ffmpeg_command(silences, input_file="public/main-video.MOV", output_file="public/main-video-cut.mp4"):
    """
    カット編集用のffmpegコマンドを生成

    注意: ffmpegのselectフィルターは複雑なので、
    trimとconcatを使った方法を推奨
    """
    # カット対象の無音区間
    cut_silences = [s for s in silences if s['action'] == 'cut']

    if not cut_silences:
        return f"# No cuts needed\ncp {input_file} {output_file}\n"

    # trimフィルターを使用した方法
    # 各セグメントの開始・終了時刻を計算
    segments = []
    last_end = 0.0

    for silence in cut_silences:
        # 無音の前までをセグメントとして追加
        if silence['startTime'] > last_end:
            segments.append({
                'start': last_end,
                'end': silence['startTime']
            })
        last_end = silence['endTime']

    # 最後のセグメントを追加（動画の終わりまで）
    # 動画の長さは別途取得が必要だが、とりあえず大きな値を設定
    segments.append({
        'start': last_end,
        'end': 999999  # 動画の終わりまで
    })

    # concat demuxerを使った方法のコマンド生成
    commands = []
    commands.append("#!/bin/bash")
    commands.append("# Auto-generated ffmpeg command for jump cuts\n")
    commands.append(f"INPUT=\"{input_file}\"")
    commands.append(f"OUTPUT=\"{output_file}\"")
    commands.append("TEMP_DIR=\"cuts/temp\"")
    commands.append("mkdir -p $TEMP_DIR\n")

    # 各セグメントを個別に切り出し
    for i, seg in enumerate(segments):
        start = seg['start']
        end = seg['end']
        if end == 999999:
            # 最後のセグメントは終了時刻を指定しない
            commands.append(f"ffmpeg -i $INPUT -ss {start} -c copy $TEMP_DIR/segment{i:03d}.mp4")
        else:
            duration = end - start
            commands.append(f"ffmpeg -i $INPUT -ss {start} -t {duration} -c copy $TEMP_DIR/segment{i:03d}.mp4")

    # concat用のファイルリスト作成
    commands.append("\n# Create concat file list")
    commands.append("echo \"# Segment list\" > $TEMP_DIR/concat.txt")
    for i in range(len(segments)):
        commands.append(f"echo \"file 'segment{i:03d}.mp4'\" >> $TEMP_DIR/concat.txt")

    # concat実行
    commands.append("\n# Concatenate segments")
    commands.append("ffmpeg -f concat -safe 0 -i $TEMP_DIR/concat.txt -c copy $OUTPUT")

    commands.append("\n# Cleanup")
    commands.append("# rm -rf $TEMP_DIR")
    commands.append("\necho \"Done! Output: $OUTPUT\"")

    return "\n".join(commands)

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python parse_silence.py <silence_raw.txt> [fps]")
        sys.exit(1)

    input_file = sys.argv[1]
    fps = int(sys.argv[2]) if len(sys.argv) > 2 else 30

    # 解析
    result = parse_silence_file(input_file, fps)

    # JSON出力
    output_json = "cuts/cut_list.json"
    with open(output_json, 'w', encoding='utf-8') as f:
        json.dump(result, f, indent=2, ensure_ascii=False)

    print(f"✅ Cut list created: {output_json}")
    print(f"   Total silences: {result['summary']['totalSilences']}")
    print(f"   Total silence duration: {result['summary']['totalSilenceDuration']}s")
    print(f"   Suggested cuts: {result['summary']['suggestedCuts']}")

    # ffmpegコマンド生成
    ffmpeg_cmd = generate_ffmpeg_command(result['silences'])
    output_script = "cuts/ffmpeg_command.sh"
    with open(output_script, 'w', encoding='utf-8') as f:
        f.write(ffmpeg_cmd)

    print(f"\n✅ FFmpeg command script created: {output_script}")
    print("   Run: bash cuts/ffmpeg_command.sh")
