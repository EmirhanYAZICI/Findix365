import React from "react";
import { Composition } from "remotion";
import { FindixLogoMotion } from "./FindixLogoMotion";

export const RemotionRoot: React.FC = () => {
  return (
    <Composition
      id="FindixLogoMotion"
      component={FindixLogoMotion}
      durationInFrames={150}
      fps={30}
      width={1920}
      height={1080}
    />
  );
};
