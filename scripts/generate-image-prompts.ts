/**
 * 字幕データから画像プロンプトを生成するスクリプト
 *
 * 実行方法:
 * bun run scripts/generate-image-prompts.ts
 */

import { subtitleData } from '../src/Subtitles/subtitleData';
import { writeFileSync } from 'fs';
import { join } from 'path';

const FPS = 30;
const VIDEO_TITLE = '2026年に避けるべき副業と始めるべき副業';

// フレームを秒に変換
const frameToSec = (frame: number): number => Math.floor(frame / FPS);

// 画像プロンプト型定義
interface ImagePrompt {
  id: string;
  startFrame: number;
  endFrame: number;
  startSecond: number;
  endSecond: number;
  fileName: string;
  type: 'infographic' | 'photo';
  scene: string;
  subtitleText: string;
  japaneseKeyPhrase: string;
  prompt: string;
}

// シーン候補を抽出
interface SceneCandidate {
  segmentId: number;
  text: string;
  startFrame: number;
  endFrame: number;
  priority: number;
  reason: string[];
  style: string;
}

// 優先度計算
const calculatePriority = (segment: any, index: number, allSegments: any[]): number => {
  let score = 0;

  // 高優先度: 強調スタイル
  if (segment.style === 'red') score += 10;
  if (segment.style === 'gold') score += 10;

  // 中優先度: 青スタイル
  if (segment.style === 'blue') score += 5;

  // 数値を含む
  if (/\d+/.test(segment.text)) score += 3;

  // リスト項目
  if (/^[①②③]/.test(segment.text)) score += 15; // 避けるべき副業
  if (/^[・]/.test(segment.text)) score += 5;

  // セクション見出し
  if (/【.*】/.test(segment.text)) score += 20;

  // 長いセグメント（3秒以上）
  const duration = (segment.endFrame - segment.startFrame) / FPS;
  if (duration >= 3) score += 2;

  // 感情転換のキーワード
  if (/でも|逆に|じゃあ|実は|重要|注意|ポイント|答え|秘訣/.test(segment.text)) score += 4;

  // 金額・期間
  if (/万円|ヶ月|時間|日/.test(segment.text)) score += 3;

  // 成功事例
  if (/受講生|実例|実際に/.test(segment.text)) score += 6;

  return score;
};

// 理由リスト生成
const getPriorityReasons = (segment: any): string[] => {
  const reasons: string[] = [];

  if (segment.style === 'red') reasons.push('赤色強調');
  if (segment.style === 'gold') reasons.push('金色強調');
  if (segment.style === 'blue') reasons.push('青色');
  if (/\d+/.test(segment.text)) reasons.push('数値含む');
  if (/^[①②③]/.test(segment.text)) reasons.push('番号リスト');
  if (/【.*】/.test(segment.text)) reasons.push('セクション見出し');
  if (/万円|ヶ月/.test(segment.text)) reasons.push('金額・期間');
  if (/受講生|実例/.test(segment.text)) reasons.push('成功事例');

  const duration = (segment.endFrame - segment.startFrame) / FPS;
  if (duration >= 3) reasons.push(`長尺(${duration.toFixed(1)}秒)`);

  return reasons;
};

// シーン候補を抽出
const extractSceneCandidates = (): SceneCandidate[] => {
  const candidates: SceneCandidate[] = [];

  subtitleData.forEach((segment, index) => {
    const priority = calculatePriority(segment, index, subtitleData);
    const reasons = getPriorityReasons(segment);

    if (priority > 0) {
      candidates.push({
        segmentId: segment.id,
        text: segment.text,
        startFrame: segment.startFrame,
        endFrame: segment.endFrame,
        priority,
        reason: reasons,
        style: segment.style,
      });
    }
  });

  return candidates.sort((a, b) => b.priority - a.priority);
};

// 主要シーンを選定（推奨枚数を基準）
const selectMainScenes = (candidates: SceneCandidate[], targetCount: number): SceneCandidate[] => {
  const selected: SceneCandidate[] = [];
  const MIN_GAP = 10 * FPS; // 最小間隔: 10秒

  // 優先度順に処理
  for (const candidate of candidates) {
    if (selected.length >= targetCount) break;

    // 既存の選択と時間的に近すぎないかチェック
    const tooClose = selected.some(s => {
      return Math.abs(s.startFrame - candidate.startFrame) < MIN_GAP;
    });

    if (!tooClose) {
      selected.push(candidate);
    }
  }

  // 時系列順にソート
  return selected.sort((a, b) => a.startFrame - b.startFrame);
};

// メイン処理
console.log('\n=== 画像プロンプト生成開始 ===\n');

const totalFrames = subtitleData[subtitleData.length - 1].endFrame;
const totalSeconds = Math.floor(totalFrames / FPS);
const recommendedCount = Math.ceil(totalSeconds / 25);

console.log(`動画尺: ${totalSeconds}秒 (${Math.floor(totalSeconds / 60)}分${totalSeconds % 60}秒)`);
console.log(`推奨画像枚数: 約${recommendedCount}枚`);
console.log(`字幕セグメント総数: ${subtitleData.length}件\n`);

// シーン候補を抽出
const candidates = extractSceneCandidates();
console.log(`抽出された候補: ${candidates.length}件\n`);

// 主要シーンを選定
const selectedScenes = selectMainScenes(candidates, recommendedCount);
console.log(`選定されたシーン: ${selectedScenes.length}件\n`);

console.log('=== 選定されたシーン一覧 ===\n');
selectedScenes.forEach((scene, index) => {
  const startSec = frameToSec(scene.startFrame);
  const endSec = frameToSec(scene.endFrame);
  console.log(`${index + 1}. [${startSec}s-${endSec}s] (優先度: ${scene.priority})`);
  console.log(`   ID: ${scene.segmentId} | スタイル: ${scene.style}`);
  console.log(`   テキスト: "${scene.text}"`);
  console.log(`   理由: ${scene.reason.join(', ')}`);
  console.log('');
});

// 間隔チェック
console.log('\n=== 間隔チェック ===');
for (let i = 1; i < selectedScenes.length; i++) {
  const gap = frameToSec(selectedScenes[i].startFrame - selectedScenes[i - 1].endFrame);
  if (gap > 45) {
    const prevEnd = frameToSec(selectedScenes[i - 1].endFrame);
    const nextStart = frameToSec(selectedScenes[i].startFrame);
    console.log(`⚠️ 大きな空白: ${prevEnd}s〜${nextStart}s (${gap}秒)`);
  }
}

console.log('\n\n次のステップ:');
console.log('1. 上記リストを確認');
console.log('2. 必要に応じてシーンを追加・削除');
console.log('3. 各シーンのプロンプトを手動で作成');
console.log('\n=== 生成完了 ===\n');

// JSONファイルとして出力
const outputData = {
  metadata: {
    videoTitle: VIDEO_TITLE,
    fps: FPS,
    totalFrames,
    totalSeconds,
    recommendedCount,
    selectedCount: selectedScenes.length,
    generatedAt: new Date().toISOString(),
  },
  scenes: selectedScenes.map((scene, index) => ({
    index: index + 1,
    segmentId: scene.segmentId,
    text: scene.text,
    startFrame: scene.startFrame,
    endFrame: scene.endFrame,
    startSecond: frameToSec(scene.startFrame),
    endSecond: frameToSec(scene.endFrame),
    priority: scene.priority,
    reasons: scene.reason,
    style: scene.style,
    // プロンプトは後で手動で追加
    prompt: {
      type: '', // 'infographic' or 'photo'
      scene: '',
      japaneseKeyPhrase: '',
      promptText: '',
    },
  })),
};

const outputPath = join(process.cwd(), 'src', 'InsertImage', 'scene-analysis.json');
writeFileSync(outputPath, JSON.stringify(outputData, null, 2));
console.log(`\n分析結果を保存しました: ${outputPath}\n`);
