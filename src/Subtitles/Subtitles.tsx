import React from 'react';
import { useCurrentFrame } from 'remotion';
import { Subtitle } from './Subtitle';
import { subtitleData } from './subtitleData';

export const Subtitles: React.FC = () => {
  const frame = useCurrentFrame();

  return (
    <>
      {subtitleData.map((segment) => {
        // 現在のフレームがこの字幕の表示範囲内か判定
        if (frame >= segment.startFrame && frame < segment.endFrame) {
          return <Subtitle key={segment.id} segment={segment} />;
        }
        return null;
      })}
    </>
  );
};
