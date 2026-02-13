#!/usr/bin/env node
/**
 * 字幕の順序矛盾と表示時間を修正するスクリプト
 */
import fs from 'fs';
import path from 'path';

const SUBTITLE_FILE = path.join(process.cwd(), 'src/Subtitles/subtitleData.ts');
const FPS = 30;
const MIN_DISPLAY_FRAMES = 15; // 0.5秒

// subtitleData.tsを読み込み
const content = fs.readFileSync(SUBTITLE_FILE, 'utf-8');

// 正規表現でエントリを解析
const entries = [];
const regex = /\{\s*id:\s*(\d+),\s*text:\s*"([^"]*)",\s*startFrame:\s*(\d+),\s*endFrame:\s*(\d+),\s*style:\s*'(\w+)'\s*as\s*const,\s*highlight:\s*\[([^\]]*)\],\s*animation:\s*'(\w+)'\s*as\s*const,?\s*\}/g;

let match;
while ((match = regex.exec(content)) !== null) {
  entries.push({
    id: parseInt(match[1]),
    text: match[2],
    startFrame: parseInt(match[3]),
    endFrame: parseInt(match[4]),
    style: match[5],
    highlight: match[6],
    animation: match[7],
  });
}

console.log(`読み込み: ${entries.length}エントリ`);

let orderFixes = 0;
let durationFixes = 0;

// 1. 順序矛盾を修正（startFrameが前のセグメントより前の場合）
for (let i = 1; i < entries.length; i++) {
  const prev = entries[i - 1];
  const curr = entries[i];
  if (curr.startFrame < prev.startFrame) {
    curr.startFrame = prev.startFrame;
    orderFixes++;
  }
  // endFrameがstartFrameより前の場合も修正
  if (curr.endFrame <= curr.startFrame) {
    curr.endFrame = curr.startFrame + MIN_DISPLAY_FRAMES;
  }
}

// 2. 表示時間が短い場合はendFrameを延長（次のセグメントを超えない）
for (let i = 0; i < entries.length; i++) {
  const curr = entries[i];
  const duration = curr.endFrame - curr.startFrame;
  if (duration < MIN_DISPLAY_FRAMES) {
    const next = entries[i + 1];
    const maxEnd = next ? next.startFrame : curr.startFrame + MIN_DISPLAY_FRAMES;
    curr.endFrame = Math.min(curr.startFrame + MIN_DISPLAY_FRAMES, maxEnd);
    // それでもまだ短い場合は次のセグメントの開始まで延ばす
    if (curr.endFrame - curr.startFrame < MIN_DISPLAY_FRAMES && next) {
      curr.endFrame = next.startFrame;
    }
    durationFixes++;
  }
}

console.log(`順序修正: ${orderFixes}件`);
console.log(`表示時間修正: ${durationFixes}件`);

// 3. TypeScript出力
const header = `import type { SubtitleSegment } from './types';\n\nexport const subtitleData: SubtitleSegment[] = [\n`;
const footer = `];\n`;

let output = header;
for (let i = 0; i < entries.length; i++) {
  const e = entries[i];
  const highlightStr = e.highlight ? `[${e.highlight}]` : '[]';
  output += `  {\n`;
  output += `    id: ${e.id},\n`;
  output += `    text: "${e.text}",\n`;
  output += `    startFrame: ${e.startFrame},\n`;
  output += `    endFrame: ${e.endFrame},\n`;
  output += `    style: '${e.style}' as const,\n`;
  output += `    highlight: ${highlightStr},\n`;
  output += `    animation: '${e.animation}' as const,\n`;
  output += `  },\n`;
}
output += footer;

fs.writeFileSync(SUBTITLE_FILE, output);
console.log(`修正完了: ${SUBTITLE_FILE}`);
