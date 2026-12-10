import { cleanup } from "@testing-library/react";
import { afterEach } from "vitest";

// Testing Library only auto-cleans with vitest globals on; without this, earlier tests' DOM leaks into later ones.
afterEach(() => cleanup());
