import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { expect, it } from "vitest";
import { DEFINITIONS_VERSION } from "./definitions";

it("tooltip definitions were copied from the current docs/metric-definitions.md", () => {
  const docs = readFileSync(resolve(dirname(fileURLToPath(import.meta.url)), "../../../docs/metric-definitions.md"), "utf-8");
  const version = docs.match(/\*\*metric_version: ([\d.]+)\*\*/)?.[1];
  expect(version, "re-read docs/metric-definitions.md, update definitions.ts and DEFINITIONS_VERSION").toBe(
    DEFINITIONS_VERSION,
  );
});
