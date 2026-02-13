export interface VideoSegment {
  id: number;
  startFrame: number;
  endFrame: number;
  file: string;
  // 動画内の開始位置（秒）
  videoStartTime?: number;
  // ズームの方向
  zoomDirection?: 'top-left' | 'top-right' | 'bottom-left' | 'bottom-right' | 'center';
  // 音声を含めるか
  muted?: boolean;
  // 音量（0-1）
  volume?: number;
}
