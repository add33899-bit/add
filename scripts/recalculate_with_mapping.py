#!/usr/bin/env python3
"""
time_mapping.json を使用して正確なタイミング再計算を行う
"""
import json
import re

FPS = 30

# マッピングデータを読み込み
with open('cuts/time_mapping.json', 'r') as f:
    data = json.load(f)

mapping = data['mapping']
original_duration = data['original_duration']
cut_duration = data['cut_duration']

print(f"マッピングセグメント数: {len(mapping)}")
print(f"元の長さ: {original_duration:.2f}秒")
print(f"カット後: {cut_duration:.2f}秒")

def original_to_cut_time(original_time):
    """
    元の時刻からカット後の時刻を計算
    """
    for seg in mapping:
        if seg['original_start'] <= original_time <= seg['original_end']:
            # このセグメント内にある
            offset = original_time - seg['original_start']
            return seg['cut_start'] + offset

    # セグメント間（カットされた部分）にある場合
    # 直前のセグメントの終了時刻を返す
    for i, seg in enumerate(mapping):
        if original_time < seg['original_start']:
            if i > 0:
                return mapping[i-1]['cut_end']
            return 0

    # 最後のセグメントより後の場合
    return mapping[-1]['cut_end']

def original_frame_to_cut_frame(original_frame):
    """フレーム番号の変換"""
    original_time = original_frame / FPS
    cut_time = original_to_cut_time(original_time)
    return int(cut_time * FPS)

# テスト
print("\nタイミング変換テスト:")
test_times = [0, 4.54, 8.94, 14.56, 34.66, 68.14, 134.7, 200, 300]
for t in test_times:
    frame = int(t * FPS)
    new_frame = original_frame_to_cut_frame(frame)
    print(f"  {t:.2f}秒 (frame {frame}) -> {new_frame/FPS:.2f}秒 (frame {new_frame})")

# subtitleData.ts を更新
print("\nsubtitleData.ts を更新中...")
with open('src/Subtitles/subtitleData.ts', 'r') as f:
    content = f.read()

def replace_frame(match):
    frame_type = match.group(1)
    original_frame = int(match.group(2))
    new_frame = original_frame_to_cut_frame(original_frame)
    return f'{frame_type}: {new_frame}'

content = re.sub(r'(startFrame|endFrame):\s*(\d+)', replace_frame, content)

with open('src/Subtitles/subtitleData.ts', 'w') as f:
    f.write(content)
print("  完了")

# titleData.ts を更新
print("titleData.ts を更新中...")
with open('src/Title/titleData.ts', 'r') as f:
    content = f.read()

content = re.sub(r'(startFrame|endFrame):\s*(\d+)', replace_frame, content)

with open('src/Title/titleData.ts', 'w') as f:
    f.write(content)
print("  完了")

# seData.ts を更新
print("seData.ts を更新中...")
with open('src/SoundEffects/seData.ts', 'r') as f:
    content = f.read()

content = re.sub(r'(startFrame):\s*(\d+)', replace_frame, content)

with open('src/SoundEffects/seData.ts', 'w') as f:
    f.write(content)
print("  完了")

# insertImageData.ts を更新
# このファイルは toFrame(seconds) 形式なので、秒数を直接変換する必要がある
print("insertImageData.ts を更新中...")
with open('src/InsertImage/insertImageData.ts', 'r') as f:
    content = f.read()

def replace_toframe(match):
    original_seconds = float(match.group(1))
    cut_time = original_to_cut_time(original_seconds)
    return f'toFrame({cut_time:.2f})'

content = re.sub(r'toFrame\((\d+(?:\.\d+)?)\)', replace_toframe, content)

with open('src/InsertImage/insertImageData.ts', 'w') as f:
    f.write(content)
print("  完了")

print("\n全データのタイミングを再計算しました！")
print(f"カット後の動画長: {cut_duration:.2f}秒 ({int(cut_duration * FPS)}フレーム)")
