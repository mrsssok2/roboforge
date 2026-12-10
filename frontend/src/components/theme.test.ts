import { readFileSync } from "node:fs";
import { join } from "node:path";

import { describe, expect, it } from "vitest";

const css = readFileSync(join(__dirname, "../app/globals.css"), "utf8");
function token(name: string): string {
  const m = css.match(new RegExp(`${name}:\\s*(#[0-9a-fA-F]{6})`));
  if (!m) throw new Error(`token ${name} not found`);
  return m[1];
}
function lum(hex: string) {
  const c = [1, 3, 5].map((i) => parseInt(hex.slice(i, i + 2), 16) / 255);
  const l = c.map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4));
  return 0.2126 * l[0] + 0.7152 * l[1] + 0.0722 * l[2];
}
export function contrast(a: string, b: string) {
  const [x, y] = [lum(a), lum(b)].sort((p, q) => q - p);
  return (x + 0.05) / (y + 0.05);
}

describe("dark theme contrast (WCAG >= 4.5:1 for text)", () => {
  for (const fg of ["--fg", "--muted", "--accent", "--link", "--ok", "--bad"]) {
    for (const bg of ["--bg", "--surface", "--surface-2"]) {
      it(`${fg} on ${bg}`, () => expect(contrast(token(fg), token(bg))).toBeGreaterThanOrEqual(4.5));
    }
  }
  for (const s of ["heldout", "test_split", "dev", "practice", "mixed", "unknown"]) {
    it(`split tag ${s}`, () =>
      expect(contrast(token(`--tag-${s}-fg`), token(`--tag-${s}-bg`))).toBeGreaterThanOrEqual(4.5));
  }
});
