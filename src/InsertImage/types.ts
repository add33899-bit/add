export interface TextOverlay {
  text: string;
  position: 'center' | 'top' | 'bottom';
  fontSize?: number;
  color?: string;
  backgroundColor?: string;
  fontWeight?: string;
}

export interface ImageSegment {
  id: number;
  startFrame: number;
  endFrame: number;
  file: string;
  type: 'infographic' | 'photo';
  // ズームの方向: 'top-left', 'top-right', 'bottom-left', 'bottom-right', 'center'
  zoomDirection?: 'top-left' | 'top-right' | 'bottom-left' | 'bottom-right' | 'center';
  // テキストオーバーレイ（オプション）
  textOverlays?: TextOverlay[];
}
