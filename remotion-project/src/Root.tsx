import React from "react";
import { Composition } from "remotion";
import { MyComposition } from "./Composition";
import {
  TwitchShort,
  defaultTwitchShortProps,
  type TwitchShortProps,
} from "./TwitchShort";

const FPS = 60;

export const RemotionRoot: React.FC = () => {
  return (
    <>
      <MyComposition />
      <Composition
        id="TwitchShort"
        component={TwitchShort}
        width={1080}
        height={1920}
        fps={FPS}
        durationInFrames={60 * FPS}
        defaultProps={defaultTwitchShortProps}
        calculateMetadata={({ props }: { props: TwitchShortProps }) => ({
          durationInFrames: Math.max(
            1,
            Math.round(props.durationInSeconds * FPS),
          ),
        })}
      />
    </>
  );
};
