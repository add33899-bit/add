/**
 * ジャンプカット用ユーティリティ
 *
 * cut_segments.json を使用して、出力フレームをソースフレームにマッピング
 * jetcut_calculator.js で生成されたJSONを読み込む
 *
 * 【マシンガントーク仕様】
 * - 余韻: 0.02秒
 * - 無音カット: 0.08秒以上の無音
 */

import cutData from './cut_segments.json';

const FPS = 30;

export interface CutSegment {
  start: number;
  end: number;
  duration: number;
  startFrame: number;
  endFrame: number;
  outputStartFrame: number;
  outputEndFrame: number;
}

/**
 * セグメントデータを読み込み
 * process_cuts.js が生成するJSONは既にフレーム情報を含むため、そのまま使用
 */
function loadSegments(): CutSegment[] {
  // process_cuts.js が生成した形式（フレーム情報付き）
  if (cutData.segments && cutData.segments.length > 0 && 'outputStartFrame' in cutData.segments[0]) {
    return cutData.segments as CutSegment[];
  }

  // 旧形式（フレーム情報なし）の場合は計算
  let outputFrame = 0;
  return cutData.segments.map((seg: any) => {
    const duration = seg.duration ?? (seg.end - seg.start);
    const durationFrames = Math.round(duration * FPS);

    const processed: CutSegment = {
      start: seg.start,
      end: seg.end,
      duration,
      startFrame: seg.startFrame ?? Math.round(seg.start * FPS),
      endFrame: seg.endFrame ?? Math.round(seg.end * FPS),
      outputStartFrame: seg.outputStartFrame ?? outputFrame,
      outputEndFrame: seg.outputEndFrame ?? (outputFrame + durationFrames),
    };

    outputFrame = processed.outputEndFrame;
    return processed;
  });
}

export const cutSegments = loadSegments();

// 新しい総フレーム数（カット後）
export const JUMP_CUT_TOTAL_FRAMES = cutSegments.length > 0
  ? cutSegments[cutSegments.length - 1].outputEndFrame
  : 0;

// 新しい総秒数（カット後）
export const JUMP_CUT_TOTAL_DURATION = JUMP_CUT_TOTAL_FRAMES / FPS;

// 統計情報
export const jumpCutStats = {
  originalDuration: cutData.stats?.original_duration_sec ?? 0,
  newDuration: JUMP_CUT_TOTAL_DURATION,
  cutDuration: cutData.stats?.cut_duration_sec ?? 0,
  cutPercentage: cutData.stats?.cut_percentage ?? 0,
  segmentCount: cutData.stats?.segment_count ?? cutSegments.length,
};

/**
 * 出力フレームをソースフレームに変換
 *
 * @param outputFrame - カット後の動画でのフレーム番号
 * @returns ソース動画でのフレーム番号、またはnull（範囲外の場合）
 */
export function outputFrameToSourceFrame(outputFrame: number): number | null {
  for (const seg of cutSegments) {
    if (outputFrame >= seg.outputStartFrame && outputFrame < seg.outputEndFrame) {
      const offsetInSegment = outputFrame - seg.outputStartFrame;
      return seg.startFrame + offsetInSegment;
    }
  }
  return null;
}

/**
 * 出力フレームをソース秒数に変換
 *
 * @param outputFrame - カット後の動画でのフレーム番号
 * @returns ソース動画での秒数
 */
export function outputFrameToSourceTime(outputFrame: number): number {
  const sourceFrame = outputFrameToSourceFrame(outputFrame);
  if (sourceFrame === null) {
    // 範囲外の場合は最後のセグメントの終端を返す
    const lastSeg = cutSegments[cutSegments.length - 1];
    return lastSeg ? lastSeg.end : 0;
  }
  return sourceFrame / FPS;
}

/**
 * 現在の出力フレームがどのセグメントに属するかを取得
 *
 * @param outputFrame - カット後の動画でのフレーム番号
 * @returns セグメントインデックス、またはnull
 */
export function getSegmentIndex(outputFrame: number): number | null {
  for (let i = 0; i < cutSegments.length; i++) {
    const seg = cutSegments[i];
    if (outputFrame >= seg.outputStartFrame && outputFrame < seg.outputEndFrame) {
      return i;
    }
  }
  return null;
}

// ジャンプカットを有効にするかどうかのフラグ
// main-video.mp4を使用する場合はtrue（動的にカット）
export const JUMP_CUT_ENABLED = true;

// 事前にカット済み動画を使用するかどうか（ffmpegで生成したもの）
// trueの場合、main-video-cut.mp4を使用し、シフト済み字幕を使用
export const USE_PRECUT_VIDEO = true;

// 動画ソースファイル名
export const VIDEO_SOURCE = USE_PRECUT_VIDEO ? 'main-video-cut.mp4' : 'main-video.mp4';
