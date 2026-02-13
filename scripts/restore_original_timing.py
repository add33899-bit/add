#!/usr/bin/env python3
"""
カット後のタイミングから元のタイミングに戻すスクリプト
累積カット量を使用した正確な逆変換
"""
import json
import re

# 設定
FPS = 30
MARGIN = 0.1

# カットリストを読み込み
with open('cuts/cut_list.json', 'r') as f:
    cut_data = json.load(f)

silences = cut_data['silences']

# 累積カット量を計算したテーブルを作成
# 各無音区間の終了後の累積カット量
cut_points = []
accumulated = 0
for silence in silences:
    cut_duration = silence['duration'] - 2 * MARGIN
    if cut_duration > 0:
        silence_start = silence['start'] + MARGIN
        silence_end = silence['end'] - MARGIN
        # この無音区間の「カット後の位置」と「カットされる量」を記録
        cut_start_in_cut_timeline = silence_start - accumulated
        accumulated += cut_duration
        cut_points.append({
            'original_start': silence_start,
            'original_end': silence_end,
            'cut_timeline_start': cut_start_in_cut_timeline,
            'cut_duration': cut_duration,
            'accumulated_before': accumulated - cut_duration,
            'accumulated_after': accumulated
        })

print(f"カットポイント数: {len(cut_points)}")
print(f"総カット量: {accumulated:.2f}秒")

def cut_to_original_time(cut_time):
    """
    カット後の時刻から元の時刻を計算
    """
    # どのカットポイントの後にいるかを探す
    accumulated_cut = 0
    for cp in cut_points:
        if cut_time < cp['cut_timeline_start']:
            # このカットポイントより前
            break
        # このカットポイントを通過している
        accumulated_cut = cp['accumulated_after']

    return cut_time + accumulated_cut

def cut_frame_to_original_frame(cut_frame):
    """フレーム番号の逆変換"""
    cut_time = cut_frame / FPS
    original_time = cut_to_original_time(cut_time)
    return int(original_time * FPS)

# テスト
print("\nタイミング逆変換テスト:")
test_frames = [51, 105, 198, 253, 358, 513, 556, 618, 1000, 2000, 3000, 5000]
for f in test_frames:
    orig_frame = cut_frame_to_original_frame(f)
    print(f"  frame {f} ({f/FPS:.2f}s) -> frame {orig_frame} ({orig_frame/FPS:.2f}s)")

# titleData.ts を復元
print("\ntitleData.ts を復元中...")
with open('src/Title/titleData.ts', 'r') as f:
    content = f.read()

def replace_frame(match):
    frame_type = match.group(1)
    cut_frame = int(match.group(2))
    original_frame = cut_frame_to_original_frame(cut_frame)
    return f'{frame_type}: {original_frame}'

content = re.sub(r'(startFrame|endFrame):\s*(\d+)', replace_frame, content)

with open('src/Title/titleData.ts', 'w') as f:
    f.write(content)
print("  完了")

# seData.ts を復元
print("seData.ts を復元中...")
with open('src/SoundEffects/seData.ts', 'r') as f:
    content = f.read()

content = re.sub(r'(startFrame|endFrame):\s*(\d+)', replace_frame, content)

with open('src/SoundEffects/seData.ts', 'w') as f:
    f.write(content)
print("  完了")

print("\n元のタイミングに復元しました！")
