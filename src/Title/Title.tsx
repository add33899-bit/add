import React from 'react';
import { useCurrentFrame, interpolate } from 'remotion';
import type { TitleSegment } from './types';

interface TitleProps {
  segment: TitleSegment;
}

export const Title: React.FC<TitleProps> = ({ segment }) => {
  const frame = useCurrentFrame();
  const localFrame = frame - segment.startFrame;
  const duration = segment.endFrame - segment.startFrame;

  const opacity = interpolate(
    localFrame,
    [0, 10, duration - 10, duration],
    [0, 1, 1, 0],
    { extrapolateLeft: 'clamp', extrapolateRight: 'clamp' }
  );

  return (
    <div
      style={{
        position: 'absolute',
        top: 40,
        left: 40,
        opacity,
        backgroundColor: 'rgba(0, 0, 0, 0.7)',
        padding: '27px 54px',
        borderRadius: 18,
        zIndex: 100,
      }}
    >
      <div
        style={{
          fontSize: 48,
          fontWeight: 900,
          color: '#FFFFFF',
          fontFamily: '"Hiragino Sans", "Yu Gothic", sans-serif',
          textShadow: '3px 3px 6px rgba(0,0,0,0.8)',
          whiteSpace: 'nowrap',
        }}
      >
        {segment.text}
      </div>
    </div>
  );
};
