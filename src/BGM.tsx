import React from 'react';
import { Audio, staticFile, Loop } from 'remotion';

interface BGMProps {
  volume?: number;
}

// BGMファイルの長さをフレーム数で指定（秒数 × 30fps）
const BGM_DURATION_FRAMES = 3849; // 128.31秒 × 30fps

export const BGM: React.FC<BGMProps> = ({ volume = 0.01875 }) => {
  return (
    <Loop durationInFrames={BGM_DURATION_FRAMES}>
      <Audio
        src={staticFile('BGM/Miracle_Beyond_the_Blue_Sky.mp3')}
        volume={volume}
      />
    </Loop>
  );
};
