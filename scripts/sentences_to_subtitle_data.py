#!/usr/bin/env python3
"""
Convert sentences.json to TypeScript subtitleData.ts format.

Converts time values to frame numbers (FPS=30) and adds styling/highlights.
"""

import json
import re
from typing import List, Dict, Optional
import sys

# Configuration
DEFAULT_FPS = 30
OUTPUT_FILE = 'src/Subtitles/subtitleData.ts'

# Keyword lists for styling
KEYWORDS = {
    'warning': [
        '注意', '危険', '失敗', '地雷', 'ダメ', 'やめ', 'NG', '大損', '溶け', '地獄',
        '撃沈', '消え', '怖い', '最悪', '疲労', '無理', '苦行', 'アウト', '禁止', '注意点'
    ],
    'gold': [
        '万円', '稼げ', '稼ぐ', '稼い', '収入', '報酬', '単価', '売れ', '受注', 'リピート',
        '安定', '実績', '評価', '納品', '案件', '出品', '依頼', '時給'
    ],
    'success': [
        '簡単', '放置', 'すごい', '需要', '分かり', '守る', '大丈夫', 'おすすめ', '最強', '成功',
        'ウマ', 'チャンス', '喜ば', 'だけ', 'できる', '終わります', 'OK', '動ける', '使える', '作れ'
    ],
    'emphasis': [
        '結論', '質問', '重要', 'ハッキリ', '違います', 'ポイント', 'まとめ', 'コツ', '秘訣', 'ステップ',
        '【', 'やり方', '手順', '理由', '条件', '大事'
    ]
}

# Highlights to extract
HIGHLIGHT_KEYWORDS = [
    'Canva', 'AI', 'SNS', 'ChatGPT', 'ココナラ', 'note', 'PNG', 'Illustrator',
    'クラウドワークス', 'ランサーズ', 'ハローワーク', 'ママワークス'
]

def load_sentences(path: str) -> Dict:
    """Load sentences JSON."""
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def determine_style(text: str) -> Optional[str]:
    """Determine subtitle style based on keywords."""
    # Check in order: warning, gold, success, emphasis
    for style, keywords in [('warning', KEYWORDS['warning']), 
                            ('gold', KEYWORDS['gold']),
                            ('success', KEYWORDS['success']),
                            ('emphasis', KEYWORDS['emphasis'])]:
        for keyword in keywords:
            if keyword in text:
                return style
    return None

def extract_highlights(text: str) -> List[Dict]:
    """Extract highlights from text."""
    highlights = []
    
    # Extract fixed keywords
    for keyword in HIGHLIGHT_KEYWORDS:
        if keyword in text:
            start = text.find(keyword)
            highlights.append({
                'type': 'keyword',
                'text': keyword,
                'startChar': start,
                'endChar': start + len(keyword)
            })
    
    # Extract money amounts (format: XXX万円, XX,XXX円)
    for match in re.finditer(r'\d+[,，]?\d*万?円', text):
        highlights.append({
            'type': 'money',
            'text': match.group(),
            'startChar': match.start(),
            'endChar': match.end()
        })
    
    # Extract numbers with units (X分, X秒, X件, X倍, etc.)
    for match in re.finditer(r'\d+[分秒時間日週月年枚件個%倍]+', text):
        if match.group() not in [h['text'] for h in highlights]:
            highlights.append({
                'type': 'number',
                'text': match.group(),
                'startChar': match.start(),
                'endChar': match.end()
            })
    
    # Extract quoted text (「」)
    for match in re.finditer(r'「([^」]+)」', text):
        quoted = match.group(1)
        if len(quoted) <= 10:
            highlights.append({
                'type': 'quoted',
                'text': quoted,
                'startChar': match.start() + 1,
                'endChar': match.end() - 1
            })
    
    return highlights if highlights else None

def time_to_frame(time_seconds: float, fps: int = DEFAULT_FPS) -> int:
    """Convert time in seconds to frame number."""
    return round(time_seconds * fps)

def convert_sentences(sentences_data: Dict, fps: int = DEFAULT_FPS) -> List[Dict]:
    """Convert sentences to subtitle segments."""
    segments = []
    
    for sentence in sentences_data['sentences']:
        segment = {
            'id': sentence['id'],
            'text': sentence['text'],
            'startFrame': time_to_frame(sentence['start'], fps),
            'endFrame': time_to_frame(sentence['end'], fps),
        }
        
        # Add style: use pre-assigned style from JSON if available, otherwise auto-detect
        style = sentence.get('style') or determine_style(sentence['text'])
        if style:
            segment['style'] = style
        
        # Add highlights if found
        highlights = extract_highlights(sentence['text'])
        if highlights:
            segment['highlights'] = highlights
        
        segments.append(segment)
    
    return segments

def generate_typescript(segments: List[Dict], output_path: str):
    """Generate TypeScript file from segments."""
    ts_code = '''/**
 * 字幕データ
 * 自動生成: sentences_to_subtitle_data.py
 */

export interface SubtitleSegment {
  id: number;
  text: string;
  startFrame: number;
  endFrame: number;
  style?: "normal" | "warning" | "gold" | "success" | "emphasis";
  highlights?: Array<{
    type: "keyword" | "money" | "number" | "quoted";
    text: string;
    startChar: number;
    endChar: number;
  }>;
}

export const subtitleData: SubtitleSegment[] = [
'''
    
    for seg in segments:
        ts_code += f'''  {{
    id: {seg['id']},
    text: "{seg['text'].replace('"', '\\"')}",
    startFrame: {seg['startFrame']},
    endFrame: {seg['endFrame']},'''
        
        if 'style' in seg:
            ts_code += f"\n    style: '{seg['style']}',"
        
        if 'highlights' in seg:
            ts_code += '\n    highlights: [\n'
            for h in seg['highlights']:
                ts_code += f'''      {{
        type: '{h['type']}',
        text: "{h['text'].replace('"', '\\"')}",
        startChar: {h['startChar']},
        endChar: {h['endChar']},
      }},
'''
            ts_code += '    ],\n'
        
        ts_code += '  },\n'
    
    ts_code += '];\n'
    
    with open(output_path, 'w', encoding='utf-8') as f:
        f.write(ts_code)
    
    print(f"Generated: {output_path}")
    return ts_code

def main():
    # Load sentences
    sentences_path = 'transcripts/main-video-cut-audio.sentences.json'
    print(f"Loading: {sentences_path}")
    sentences_data = load_sentences(sentences_path)
    
    print(f"Total sentences: {sentences_data['sentence_count']}")
    
    # Convert to segments
    print("\nConverting to subtitle segments...")
    segments = convert_sentences(sentences_data, DEFAULT_FPS)
    
    print(f"Generated segments: {len(segments)}")
    
    # Analyze styling
    style_count = {}
    for seg in segments:
        style = seg.get('style', 'normal')
        style_count[style] = style_count.get(style, 0) + 1
    
    print("\n=== Style Distribution ===")
    for style, count in sorted(style_count.items()):
        pct = 100 * count / len(segments)
        print(f"{style}: {count} ({pct:.1f}%)")
    
    # Generate TypeScript
    print("\nGenerating TypeScript...")
    generate_typescript(segments, OUTPUT_FILE)
    
    print("\nDone!")

if __name__ == '__main__':
    main()
