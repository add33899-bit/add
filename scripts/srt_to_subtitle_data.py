#!/usr/bin/env python3
import re
import sys

def parse_srt(srt_path):
    with open(srt_path, 'r', encoding='utf-8') as f:
        content = f.read()
    
    pattern = r'(\d+)\n(\d{2}):(\d{2}):(\d{2}),(\d{3}) --> (\d{2}):(\d{2}):(\d{2}),(\d{3})\n(.+?)(?=\n\n|\Z)'
    matches = re.findall(pattern, content, re.DOTALL)
    
    subtitles = []
    fps = 30
    
    for match in matches:
        id_num = int(match[0])
        start_h, start_m, start_s, start_ms = int(match[1]), int(match[2]), int(match[3]), int(match[4])
        end_h, end_m, end_s, end_ms = int(match[5]), int(match[6]), int(match[7]), int(match[8])
        text = match[9].strip().replace('\n', ' ')
        
        start_seconds = start_h * 3600 + start_m * 60 + start_s + start_ms / 1000
        end_seconds = end_h * 3600 + end_m * 60 + end_s + end_ms / 1000
        
        start_frame = int(start_seconds * fps)
        end_frame = int(end_seconds * fps)
        
        subtitles.append({
            'id': id_num,
            'text': text,
            'startFrame': start_frame,
            'endFrame': end_frame
        })
    
    return subtitles

def generate_ts(subtitles):
    lines = ["import { SubtitleSegment } from './types';", "", "export const subtitleData: SubtitleSegment[] = ["]
    
    for sub in subtitles:
        text_escaped = sub['text'].replace("'", "\\'")
        lines.append(f"  {{ id: {sub['id']}, text: '{text_escaped}', startFrame: {sub['startFrame']}, endFrame: {sub['endFrame']} }},")
    
    lines.append("];")
    return "\n".join(lines)

if __name__ == "__main__":
    srt_path = sys.argv[1]
    output_path = sys.argv[2] if len(sys.argv) > 2 else "src/Subtitles/subtitleData.ts"
    
    subtitles = parse_srt(srt_path)
    ts_content = generate_ts(subtitles)
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(ts_content)
    
    print(f"Generated {len(subtitles)} subtitles to {output_path}")
