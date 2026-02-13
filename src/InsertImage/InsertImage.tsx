import React from 'react';
import { useCurrentFrame, interpolate, Img, staticFile } from 'remotion';
import type { ImageSegment, TextOverlay } from './types';

interface InsertImageProps {
  segment: ImageSegment;
}

const TextOverlayComponent: React.FC<{ overlay: TextOverlay }> = ({ overlay }) => {
  const getPositionStyle = (): React.CSSProperties => {
    switch (overlay.position) {
      case 'top':
        return { top: '10%', left: '50%', transform: 'translateX(-50%)' };
      case 'bottom':
        return { bottom: '10%', left: '50%', transform: 'translateX(-50%)' };
      case 'center':
      default:
        return { top: '50%', left: '50%', transform: 'translate(-50%, -50%)' };
    }
  };

  return (
    <div
      style={{
        position: 'absolute',
        ...getPositionStyle(),
        fontSize: overlay.fontSize || 64,
        fontWeight: overlay.fontWeight || 'bold',
        color: overlay.color || 'white',
        backgroundColor: overlay.backgroundColor || 'transparent',
        padding: overlay.backgroundColor ? '10px 30px' : 0,
        borderRadius: overlay.backgroundColor ? '8px' : 0,
        textShadow: '3px 3px 6px rgba(0,0,0,0.8)',
        fontFamily: '"Noto Sans JP", "Hiragino Sans", sans-serif',
        textAlign: 'center',
        whiteSpace: 'pre-line',
        zIndex: 10,
      }}
    >
      {overlay.text}
    </div>
  );
};

export const InsertImage: React.FC<InsertImageProps> = ({ segment }) => {
  const frame = useCurrentFrame();
  const localFrame = frame - segment.startFrame;
  const duration = segment.endFrame - segment.startFrame;

  // フェードイン・フェードアウト
  const fadeInDuration = Math.min(8, duration / 4);
  const fadeOutDuration = Math.min(8, duration / 4);

  const opacity = interpolate(
    localFrame,
    [0, fadeInDuration, duration - fadeOutDuration, duration],
    [0, 1, 1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  if (opacity < 0.01) return null;

  // ズームアニメーション（1.0 → 1.08）
  const scale = interpolate(
    localFrame,
    [0, duration],
    [1.0, 1.08],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  // ズーム方向に応じた transform-origin
  const getTransformOrigin = () => {
    switch (segment.zoomDirection) {
      case 'top-left':
        return 'top left';
      case 'top-right':
        return 'top right';
      case 'bottom-left':
        return 'bottom left';
      case 'bottom-right':
        return 'bottom right';
      case 'center':
      default:
        return 'center center';
    }
  };

  // segment.file は '/images/filename.png' の形式なので、先頭の '/' を除去
  const imagePath = segment.file.startsWith('/') ? segment.file.substring(1) : segment.file;

  return (
    <div
      style={{
        position: 'absolute',
        top: 0,
        left: 0,
        width: '100%',
        height: '100%',
        opacity,
        display: 'flex',
        justifyContent: 'center',
        alignItems: 'center',
        overflow: 'hidden',
      }}
    >
      <Img
        src={staticFile(imagePath)}
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          transform: `scale(${scale})`,
          transformOrigin: getTransformOrigin(),
        }}
      />
      {/* テキストオーバーレイ */}
      {segment.textOverlays?.map((overlay, index) => (
        <TextOverlayComponent key={index} overlay={overlay} />
      ))}
    </div>
  );
};
