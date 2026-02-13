#!/usr/bin/env node
/**
 * prompts-data.json から insertImageData.ts を生成
 */
import fs from 'fs';
import path from 'path';

const PROMPTS_JSON = path.join(process.cwd(), 'src/InsertImage/prompts-data.json');
const OUTPUT_FILE = path.join(process.cwd(), 'src/InsertImage/insertImageData.ts');
const FPS = 30;

const data = JSON.parse(fs.readFileSync(PROMPTS_JSON, 'utf-8'));

let output = `import type { ImageSegment } from './types';

// FPS: ${FPS}
// 動画: ${data.metadata.videoTitle}
// 全フレーム数: ${Math.ceil(data.metadata.totalSeconds * FPS)}
// prompts-data.json から自動生成

export const insertImageData: ImageSegment[] = [
`;

for (const prompt of data.prompts) {
  const startFrame = Math.round(prompt.startSec * FPS);
  const endFrame = Math.round(prompt.endSec * FPS);
  const fileName = `挿入画像/${prompt.id}_${prompt.keyPhrase.replace(/[/\\:*?"<>|]/g, '_')}.png`;

  output += `  // ${prompt.title}\n`;
  output += `  { id: ${parseInt(prompt.id)}, startFrame: ${startFrame}, endFrame: ${endFrame}, file: '${fileName}', type: '${prompt.type}' },\n`;
}

output += `];\n`;

fs.writeFileSync(OUTPUT_FILE, output);
console.log(`Generated: ${OUTPUT_FILE}`);
console.log(`Entries: ${data.prompts.length}`);
