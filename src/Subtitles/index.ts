export { Subtitle } from './Subtitle';
export { SubtitleSequence } from './SubtitleSequence';
export { subtitleData } from './subtitleData';
export { subtitleConfig } from './subtitleConfig';
export type { SubtitleSegment } from './types';

export const FPS = 30;
// 実際のコンテンツ長に合わせて調整
// main-video-cut.mp4: 576.93秒 × 30fps = 約17308フレーム
export const TOTAL_FRAMES = 17308;

// 字幕タイミング補正（秒）- 負の値で字幕を先行表示（推奨: -0.1）
export const SUBTITLE_OFFSET_SEC = -0.1;
