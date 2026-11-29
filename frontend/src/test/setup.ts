import "@testing-library/jest-dom/vitest";
import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

afterEach(cleanup); // remove what each test rendered (automatic only with Vitest globals, which we don't use)
