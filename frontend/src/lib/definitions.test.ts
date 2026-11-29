import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import { expect, it } from "vitest";
import { DEFINITIONS_VERSION } from "./definitions";

it("tooltip definitions were copied from the current docs/metric-definitions.md", () => {
  const docs = readFileSync(resolve(process.cwd(), "../docs/metric-definitions.md"), "utf-8"); // tests run in frontend/
  const version = docs.match(/\*\*metric_version: ([\d.]+)\*\*/)?.[1];
  expect(version, "re-read docs/metric-definitions.md, update definitions.ts and DEFINITIONS_VERSION").toBe(
    DEFINITIONS_VERSION,
  );
});
