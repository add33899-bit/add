#!/usr/bin/env python3
"""
ジャンプカット後のタイミングを再計算するスクリプト
元の時刻からカット後の時刻への変換を行う
"""
import json
import re

# 設定
FPS = 30
MARGIN = 0.1  # 無音部分に残す余白

# カットリストを読み込み
with open('cuts/cut_list.json', 'r') as f:
    cut_data = json.load(f)

silences = cut_data['silences']

def original_to_cut_time(original_time):
    """
    元の時刻からカット後の時刻を計算
    無音区間がカットされた分だけ時間を縮める
    """
    cut_amount = 0
    for silence in silences:
        if original_time >= silence['end'] - MARGIN:
            # この無音区間は完全にカット済み
            cut_amount += silence['duration'] - 2 * MARGIN
        elif original_time > silence['start'] + MARGIN:
            # この無音区間の途中
            cut_amount += original_time - (silence['start'] + MARGIN)
            break

    return max(0, original_time - cut_amount)

def original_frame_to_cut_frame(original_frame):
    """フレーム番号の変換"""
    original_time = original_frame / FPS
    cut_time = original_to_cut_time(original_time)
    return int(cut_time * FPS)

# テスト
print("タイミング変換テスト:")
test_times = [0, 10, 50, 100, 200, 300]
for t in test_times:
    frame = t * FPS
    new_frame = original_frame_to_cut_frame(frame)
    print(f"  {t}秒 (frame {frame}) -> {new_frame/FPS:.2f}秒 (frame {new_frame})")

# subtitleData.ts を更新
print("\nsubtitleData.ts を更新中...")
with open('src/Subtitles/subtitleData.ts', 'r') as f:
    content = f.read()

# startFrame と endFrame を抽出して変換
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

content = re.sub(r'(startFrame|endFrame):\s*(\d+)', replace_frame, content)

with open('src/SoundEffects/seData.ts', 'w') as f:
    f.write(content)
print("  完了")

# insertImageData.ts を更新
print("insertImageData.ts を更新中...")
with open('src/InsertImage/insertImageData.ts', 'r') as f:
    content = f.read()

content = re.sub(r'(startFrame|endFrame):\s*(\d+)', replace_frame, content)

with open('src/InsertImage/insertImageData.ts', 'w') as f:
    f.write(content)
print("  完了")

print("\n全データのタイミングを再計算しました！")
