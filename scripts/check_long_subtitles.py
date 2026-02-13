#!/usr/bin/env python3
"""長い字幕をチェック"""

import json
from pathlib import Path

BASE = Path('/Applications/Youtube動画編集/【知らないと大損】時間と金が溶けるAI副業5選（マジでやるな）')

with open(BASE / 'src/Subtitles/subtitles_shifted.json', 'r') as f:
    subs = json.load(f)

long_subs = [s for s in subs if len(s['text']) > 16]
print(f'16文字超の字幕: {len(long_subs)}件 / 全{len(subs)}件')

if long_subs:
    print('\n例（最初の10件）:')
    for s in long_subs[:10]:
        text_len = len(s['text'])
        text_preview = s['text'][:40] + ('...' if len(s['text']) > 40 else '')
        print(f'  [{text_len}文字] {text_preview}')
