import React from 'react';
import { useCurrentFrame, interpolate, OffthreadVideo, staticFile } from 'remotion';
import type { VideoSegment } from './types';

interface InsertVideoProps {
  segment: VideoSegment;
}

export const InsertVideo: React.FC<InsertVideoProps> = ({ segment }) => {
  const frame = useCurrentFrame();
  const localFrame = frame - segment.startFrame;
  const duration = segment.endFrame - segment.startFrame;

  // フェードイン・フェードアウト
  const fadeInDuration = Math.min(10, duration / 4);
  const fadeOutDuration = Math.min(10, duration / 4);

  const opacity = interpolate(
    localFrame,
    [0, fadeInDuration, duration - fadeOutDuration, duration],
    [0, 1, 1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  if (opacity < 0.01) return null;

  // ズームアニメーション（1.0 → 1.05）
  const scale = interpolate(
    localFrame,
    [0, duration],
    [1.0, 1.05],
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
      <OffthreadVideo
        src={staticFile(`挿入動画/${segment.file}`)}
        muted
        style={{
          width: '100%',
          height: '100%',
          objectFit: 'cover',
          transform: `scale(${scale})`,
          transformOrigin: getTransformOrigin(),
        }}
      />
    </div>
  );
};
