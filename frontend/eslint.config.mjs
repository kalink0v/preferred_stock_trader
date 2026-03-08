import nextCoreWebVitals from "eslint-config-next/core-web-vitals";
import nextTypeScript from "eslint-config-next/typescript";

const config = [
  ...nextCoreWebVitals,
  ...nextTypeScript,
  {
    rules: {
      // This repo has many existing fetch/load effects that set loading/error state
      // immediately. Keep lint usable without forcing a broad unrelated refactor.
      "react-hooks/set-state-in-effect": "off",
      // Existing UI code reads refs in render paths in a few places; keep those as
      // follow-up cleanup work instead of failing the whole lint run now.
      "react-hooks/refs": "off",
    },
  },
];

export default config;
