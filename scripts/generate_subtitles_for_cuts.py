#!/usr/bin/env python3
"""
台本ベースでカット済み動画用の字幕を生成
Whisperのタイムスタンプを使用してタイミングを決定し、
cut_segments.jsonを使ってカット後のタイムラインにマッピング
"""

import json
import re
from pathlib import Path

FPS = 30
BASE = Path('/Applications/project-C')

def load_whisper_words(path: Path) -> list:
    """Whisper出力からワード単位のタイムスタンプを取得"""
    with open(path, 'r', encoding='utf-8') as f:
        data = json.load(f)

    words = []
    for seg in data.get('segments', []):
        for w in seg.get('words', []):
            if 'start' in w and 'end' in w:
                words.append({
                    'word': w.get('word', ''),
                    'start': w['start'],
                    'end': w['end']
                })

    return sorted(words, key=lambda x: x['start'])

def load_cut_segments(path: Path) -> dict:
    """カットセグメントを読み込み"""
    with open(path, 'r', encoding='utf-8') as f:
        return json.load(f)

def parse_script_lines(path: Path) -> list:
    """台本を1行ずつパース"""
    with open(path, 'r', encoding='utf-8') as f:
        content = f.read()

    lines = []
    for line in content.split('\n'):
        line = line.strip()

        # 空行は無視
        if not line:
            continue

        # 【】で始まり】で終わる行は見出し（そのまま使用）
        if line.startswith('【') and line.endswith('】'):
            lines.append(line)
            continue

        # 【で始まるが】で終わらない行は通常のテキストとして扱う
        if line.startswith('【'):
            lines.append(line)
            continue

        # ・で始まる箇条書きは・を除去
        if line.startswith('・'):
            line = line[1:].strip()

        if line:
            lines.append(line)

    return lines

def normalize(text: str) -> str:
    """比較用に正規化"""
    return (text.replace('、', '').replace('。', '').replace('！', '')
            .replace('？', '').replace('…', '').replace('"', '')
            .replace('"', '').replace('「', '').replace('」', '')
            .replace('【', '').replace('】', '').replace(' ', '')
            .replace('　', '').replace('\n', '').lower())

def source_to_output_time(source_time: float, segments: list, cut_regions: list) -> float:
    """元動画の時間をカット後の時間に変換（セグメント単位で正確に計算）"""
    # source_timeがどのセグメントに属するかを探す
    for seg in segments:
        if seg['start'] <= source_time <= seg['end']:
            # このセグメント内での相対位置を計算
            offset_in_segment = source_time - seg['start']
            return seg['outputStart'] + offset_in_segment

    # セグメント外の場合（カット区間）、最も近いセグメントを探す
    # 前のセグメントの終了後なら、次のセグメントの開始に合わせる
    for i, seg in enumerate(segments):
        if source_time < seg['start']:
            # このセグメントの前にいる
            if i == 0:
                return 0
            # 前のセグメントの終了時間を返す
            return segments[i-1]['outputEnd']

    # 最後のセグメントより後
    if segments:
        return segments[-1]['outputEnd']

    return 0

def is_in_cut_region(time: float, cut_regions: list) -> bool:
    """指定時間がカット区間内かどうか"""
    for cut in cut_regions:
        if cut['start'] <= time < cut['end']:
            return True
    return False

def match_lines_to_whisper(script_lines: list, words: list, cut_data: dict) -> list:
    """台本の各行をWhisperワードにマッチングし、カット後のタイムラインに変換"""
    segments = cut_data['segments']
    cut_regions = cut_data['cutRegions']

    results = []
    word_idx = 0

    for line in script_lines:
        line_normalized = normalize(line)
        if not line_normalized:
            continue

        # この行にマッチするワードを探す
        best_start = None
        best_end = None
        best_score = 0

        # 現在位置から前方を検索
        for search_start in range(word_idx, min(word_idx + 100, len(words))):
            # 連続するワードをチェック
            combined = ''
            search_end = search_start

            for i in range(search_start, min(search_start + 50, len(words))):
                combined += normalize(words[i]['word'])
                search_end = i

                # 類似度計算
                common = sum(1 for c in line_normalized if c in combined)
                score = common / max(len(line_normalized), 1)

                if score > best_score and score > 0.5:
                    best_score = score
                    best_start = words[search_start]['start']
                    best_end = words[i]['end']

                    # 十分な一致が見つかったら終了
                    if score > 0.8:
                        word_idx = i + 1
                        break

            if best_score > 0.8:
                break

        if best_start is not None:
            # カット区間内でないか確認
            if is_in_cut_region(best_start, cut_regions):
                # カット区間内の場合はスキップ
                continue

            # カット後のタイムラインに変換
            output_start = source_to_output_time(best_start, segments, cut_regions)
            output_end = source_to_output_time(best_end, segments, cut_regions)

            # 負の値や異常値はスキップ
            if output_start < 0 or output_end <= output_start:
                continue

            results.append({
                'text': line,
                'start': output_start,
                'end': output_end,
                'startFrame': round(output_start * FPS),
                'endFrame': round(output_end * FPS),
                'sourceStart': best_start,
                'sourceEnd': best_end,
            })

    return results

def generate_subtitle_json(matched: list, output_path: Path):
    """subtitles.json形式で出力"""
    subtitles = []

    for i, m in enumerate(matched):
        # スタイル判定
        text = m['text']
        if text.startswith('【') and text.endswith('】'):
            style = 'gold'
        elif '赤' in text or '危険' in text or '間違' in text or '失敗' in text or '損' in text:
            style = 'red'
        elif '稼' in text or '収入' in text or '万円' in text or 'おすすめ' in text:
            style = 'gold'
        else:
            style = 'normal'

        subtitles.append({
            'id': str(i + 1),
            'text': text,
            'startFrame': m['startFrame'],
            'endFrame': m['endFrame'],
            'style': style,
            'highlight': [],
            'animation': 'fadeOnly'
        })

    with open(output_path, 'w', encoding='utf-8') as f:
        json.dump(subtitles, f, ensure_ascii=False, indent=2)

    print(f"出力: {output_path}")
    print(f"字幕数: {len(subtitles)}")

def main():
    print("=" * 60)
    print("台本ベース字幕生成（カット済み動画用）")
    print("=" * 60)

    # パス設定
    script_path = BASE / 'public' / 'script.txt'
    whisper_path = BASE / 'src' / 'transcripts' / 'whisper.json'
    cut_segments_path = BASE / 'src' / 'cuts' / 'cut_segments.json'
    output_path = BASE / 'src' / 'Subtitles' / 'subtitles_shifted.json'

    # 読み込み
    print(f"\n台本: {script_path}")
    script_lines = parse_script_lines(script_path)
    print(f"  行数: {len(script_lines)}")

    print(f"\nWhisper: {whisper_path}")
    words = load_whisper_words(whisper_path)
    print(f"  ワード数: {len(words)}")

    print(f"\nカットセグメント: {cut_segments_path}")
    cut_data = load_cut_segments(cut_segments_path)
    print(f"  セグメント数: {len(cut_data['segments'])}")
    print(f"  カット区間数: {len(cut_data['cutRegions'])}")

    # マッチング
    print("\n[マッチング中...]")
    matched = match_lines_to_whisper(script_lines, words, cut_data)
    print(f"マッチした字幕: {len(matched)}")

    # 最初の10件を表示
    print("\n最初の10字幕:")
    for i, m in enumerate(matched[:10]):
        print(f"  {i+1}. [{m['start']:.2f}s] {m['text'][:40]}")

    # 生成
    generate_subtitle_json(matched, output_path)

    print("\n" + "=" * 60)
    print("完了！")
    print("=" * 60)

if __name__ == '__main__':
    main()
