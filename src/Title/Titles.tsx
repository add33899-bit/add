import React from 'react';
import { useCurrentFrame } from 'remotion';
import { Title } from './Title';
import { topicTitles } from './titleData';

export const Titles: React.FC = () => {
  const frame = useCurrentFrame();

  return (
    <>
      {topicTitles.map((segment) => {
        if (frame >= segment.startFrame && frame < segment.endFrame) {
          return <Title key={segment.id} segment={segment} />;
        }
        return null;
      })}
    </>
  );
};
