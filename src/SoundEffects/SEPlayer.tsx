import React from 'react';
import { Audio, Sequence, staticFile } from 'remotion';
import { seData } from './seData';

export const SEPlayer: React.FC = () => {
  return (
    <>
      {seData.map((se) => (
        <Sequence key={se.id} from={se.startFrame} durationInFrames={90}>
          <Audio
            src={staticFile(`SE/${se.file}`)}
            volume={se.volume}
          />
        </Sequence>
      ))}
    </>
  );
};
