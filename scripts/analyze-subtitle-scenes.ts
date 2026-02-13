/**
 * 字幕データを分析して画像挿入ポイントを特定するスクリプト
 */

import { subtitleData } from '../src/Subtitles/subtitleData';

const FPS = 30;
const TOTAL_SECONDS = 1311.1;

// フレームを秒に変換
const frameToSeconds = (frame: number): number => Math.floor(frame / FPS);

// 動画尺から推奨画像枚数を計算
const calculateRecommendedImageCount = (totalSeconds: number): number => {
  if (totalSeconds <= 180) {
    return Math.ceil(totalSeconds / 25);
  } else if (totalSeconds <= 600) {
    return Math.ceil(totalSeconds / 20);
  } else {
    return Math.ceil(totalSeconds / 25);
  }
};

// シーン優先度を計算
interface SceneCandidate {
  id: number;
  text: string;
  startFrame: number;
  endFrame: number;
  startSec: number;
  endSec: number;
  priority: number;
  reason: string[];
  style: string;
}

const analyzeSce nes = (): SceneCandidate[] => {
  const candidates: SceneCandidate[] = [];

  subtitleData.forEach((segment, index) => {
    const priority = calculatePriority(segment, index);
    const reasons = getPriorityReasons(segment, index);

    if (priority > 0) {
      candidates.push({
        id: segment.id,
        text: segment.text,
        startFrame: segment.startFrame,
        endFrame: segment.endFrame,
        startSec: frameToSeconds(segment.startFrame),
        endSec: frameToSeconds(segment.endFrame),
        priority,
        reason: reasons,
        style: segment.style,
      });
    }
  });

  return candidates.sort((a, b) => b.priority - a.priority);
};

const calculatePriority = (segment: any, index: number): number => {
  let score = 0;

  // 高優先度: 強調スタイル
  if (segment.style === 'red') score += 10;
  if (segment.style === 'gold') score += 10;

  // 中優先度: 青スタイル
  if (segment.style === 'blue') score += 5;

  // 数値を含む
  if (/\d+/.test(segment.text)) score += 3;

  // リスト項目
  if (/^[①②③④⑤⑥⑦⑧⑨⑩]/.test(segment.text)) score += 8;
  if (/^[・]/.test(segment.text)) score += 5;

  // セクション切り替え（テキストが短い、または記号を含む）
  if (segment.text.length <= 10 && /【.*】/.test(segment.text)) score += 15;

  // 長いセグメント（3秒以上）
  const duration = (segment.endFrame - segment.startFrame) / FPS;
  if (duration >= 3) score += 2;

  // 感情転換のキーワード
  if (/でも|逆に|じゃあ|実は|重要|注意|ポイント/.test(segment.text)) score += 4;

  return score;
};

const getPriorityReasons = (segment: any, index: number): string[] => {
  const reasons: string[] = [];

  if (segment.style === 'red') reasons.push('赤色強調');
  if (segment.style === 'gold') reasons.push('金色強調');
  if (segment.style === 'blue') reasons.push('青色');
  if (/\d+/.test(segment.text)) reasons.push('数値含む');
  if (/^[①②③④⑤⑥⑦⑧⑨⑩]/.test(segment.text)) reasons.push('番号リスト');
  if (/【.*】/.test(segment.text)) reasons.push('セクション見出し');

  const duration = (segment.endFrame - segment.startFrame) / FPS;
  if (duration >= 3) reasons.push(`長尺(${duration.toFixed(1)}秒)`);

  return reasons;
};

// メイン処理
const recommendedCount = calculateRecommendedImageCount(TOTAL_SECONDS);
console.log(`\n=== 画像挿入ポイント分析 ===`);
console.log(`動画尺: ${TOTAL_SECONDS}秒 (${Math.floor(TOTAL_SECONDS / 60)}分${Math.floor(TOTAL_SECONDS % 60)}秒)`);
console.log(`推奨画像枚数: 約${recommendedCount}枚`);
console.log(`\n字幕セグメント総数: ${subtitleData.length}件\n`);

const candidates = analyzeScenes();
const selectedScenes = candidates.slice(0, recommendedCount);

console.log(`優先度順の上位${recommendedCount}件:\n`);
selectedScenes.forEach((scene, index) => {
  console.log(`${index + 1}. [${scene.startSec}s-${scene.endSec}s] (優先度: ${scene.priority})`);
  console.log(`   テキスト: "${scene.text}"`);
  console.log(`   理由: ${scene.reason.join(', ')}`);
  console.log(`   スタイル: ${scene.style}`);
  console.log('');
});

// 間隔チェック
console.log('\n=== 間隔チェック ===');
for (let i = 1; i < selectedScenes.length; i++) {
  const gap = selectedScenes[i].startSec - selectedScenes[i - 1].endSec;
  if (gap > 45) {
    console.log(`⚠️ 大きな空白: ${selectedScenes[i - 1].endSec}s〜${selectedScenes[i].startSec}s (${gap}秒)`);
  }
}
