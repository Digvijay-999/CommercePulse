import { readFileSync } from "node:fs";
import { expect, it } from "vitest";
import { DEFINITIONS_VERSION } from "./definitions";

it("tooltip definitions were copied from the current docs/metric-definitions.md", () => {
  const docs = readFileSync(new URL("../../../docs/metric-definitions.md", import.meta.url), "utf-8");
  const version = docs.match(/\*\*metric_version: ([\d.]+)\*\*/)?.[1];
  expect(version, "re-read docs/metric-definitions.md, update definitions.ts and DEFINITIONS_VERSION").toBe(
    DEFINITIONS_VERSION,
  );
});
