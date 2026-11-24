/// <reference types="node" />
// Shells out to python3 to run the real process_results.py helpers (see consensus-parity.test.ts).

/*
  The residue logo: `derive_profile` in software/src/process_results.py turns a cluster's
  alignment into sequence-logo heights in bits. Each letter = its share of the column x the
  position's information content (max bits - entropy over the alphabet's letters), floored at
  PROFILE_MIN_BITS. These cases pin that rule with values worked out by hand.

  The helpers are extracted by name and run with the stdlib only, as process_results.py is a
  script (importing it would parse argv). Skipped only when no `python3` is on PATH.
*/

import { execFileSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { describe, expect, test } from "vitest";

const PY_SOURCE = resolve(
  dirname(fileURLToPath(import.meta.url)),
  "../../software/src/process_results.py",
);

function findPython(): string | undefined {
  for (const candidate of ["python3", "python"]) {
    try {
      execFileSync(candidate, ["-c", "pass"], { stdio: "ignore" });
      return candidate;
    } catch {
      /* try the next one */
    }
  }
  return undefined;
}

/** A top-level `def <name>(...)` of the script, up to the next top-level `def` or EOF. */
function extractFunction(source: string, name: string): string {
  const match = new RegExp(String.raw`^def ${name}\([\s\S]*?(?=^def |^[A-Z_]+ = |\Z)`, "m").exec(
    source,
  );
  if (!match) throw new Error(`Could not extract \`${name}\` from process_results.py`);
  return match[0].trimEnd();
}

/** A top-level `NAME = ...` line of the script. */
function extractConstant(source: string, name: string): string {
  const match = new RegExp(String.raw`^${name} = .*$`, "m").exec(source);
  if (!match) throw new Error(`Could not extract \`${name}\` from process_results.py`);
  return match[0];
}

type LogoCase = {
  alphabet: "aminoacid" | "nucleotide";
  /** One string: a single distinct member. Several: the alignment rows. */
  aligned: string[];
  weights?: number[];
  gapThreshold?: number;
  removeGaps?: boolean;
};
type Row = [position: number, residue: string, bits: number];
type Result = { rows: Row[]; maxBits: number; minBits: number; centroid: string };

/** Run the real derive_profile (and the centroid, for its length) over each case. */
function runLogo(python: string, cases: LogoCase[]): Result[] {
  const source = readFileSync(PY_SOURCE, "utf8");
  const driver = [
    "import json, math, sys",
    extractConstant(source, "PROFILE_LETTERS"),
    extractConstant(source, "PROFILE_MIN_BITS"),
    extractFunction(source, "_is_absent_column"),
    extractFunction(source, "_msa_consensus"),
    extractFunction(source, "derive_profile"),
    "out = []",
    "for c in json.load(sys.stdin):",
    "    letters = PROFILE_LETTERS[c['alphabet']]",
    "    max_bits = math.log2(len(letters))",
    "    gt, rg = c.get('gapThreshold', 0.5), c.get('removeGaps', True)",
    "    rows = c['aligned']",
    "    w = c.get('weights') or [1.0] * len(rows)",
    "    bundle = ('single', rows[0]) if len(rows) == 1 else ('msa', (rows, w))",
    "    centroid = rows[0] if len(rows) == 1 else _msa_consensus(rows, w, 0.6, gt, rg)",
    "    out.append({'rows': derive_profile(bundle, letters, max_bits, gt, rg),",
    "                'maxBits': max_bits, 'minBits': PROFILE_MIN_BITS, 'centroid': centroid})",
    "print(json.dumps(out))",
  ].join("\n\n");
  return JSON.parse(
    execFileSync(python, ["-c", driver], { input: JSON.stringify(cases), encoding: "utf8" }),
  ) as Result[];
}

/** Letter -> bits at one position. */
function at(result: Result, position: number): Record<string, number> {
  return Object.fromEntries(
    result.rows.filter(([p]) => p === position).map(([, residue, bits]) => [residue, bits]),
  );
}

function stack(result: Result, position: number): number {
  return Object.values(at(result, position)).reduce((a, b) => a + b, 0);
}

/** Information content of a column from its alphabet letters' weights. */
function info(maxBits: number, weights: number[]): number {
  const total = weights.reduce((a, b) => a + b, 0);
  return maxBits + weights.reduce((h, w) => h + (w / total) * Math.log2(w / total), 0);
}

const python = findPython();

describe.skipIf(!python)("residue logo heights (derive_profile)", () => {
  test("a conserved position reaches the alphabet's maximum", () => {
    const [aa, nt] = runLogo(python!, [
      { alphabet: "aminoacid", aligned: ["CASS", "CASS"] },
      { alphabet: "nucleotide", aligned: ["ACGT", "ACGT"] },
    ]);
    expect(aa.maxBits).toBeCloseTo(Math.log2(20), 12);
    expect(nt.maxBits).toBe(2);
    for (const p of [1, 2, 3, 4]) {
      expect(stack(aa, p)).toBeCloseTo(Math.log2(20), 12);
      expect(stack(nt, p)).toBeCloseTo(2, 12);
    }
  });

  test("all letters equally common: the floor, split by share", () => {
    const [r] = runLogo(python!, [{ alphabet: "nucleotide", aligned: ["A", "C", "G", "T"] }]);
    const heights = at(r, 1);
    expect(stack(r, 1)).toBeCloseTo(r.minBits, 15);
    expect(r.minBits).toBeGreaterThan(0); // Graph Maker's Normalize divides by the stack
    for (const letter of ["A", "C", "G", "T"]) {
      expect(heights[letter] / stack(r, 1)).toBeCloseTo(0.25, 12);
    }
  });

  test("N is drawn with its share but left out of the information content", () => {
    const [mixed, nearlyConserved] = runLogo(python!, [
      // A40 C20 G20 T10 N10
      { alphabet: "nucleotide", aligned: ["A", "C", "G", "T", "N"], weights: [4, 2, 2, 1, 1] },
      // A90 N10
      { alphabet: "nucleotide", aligned: ["A", "N"], weights: [9, 1] },
    ]);

    const expected = info(2, [4, 2, 2, 1]); // N not in the entropy
    expect(expected).toBeCloseTo(0.1634, 4);
    expect(stack(mixed, 1)).toBeCloseTo(expected, 12);
    const h = at(mixed, 1);
    expect(h.N).toBeCloseTo(0.1 * expected, 12);
    expect(h.A).toBeCloseTo(0.4 * expected, 12);
    expect(Math.max(...Object.values(h))).toBe(h.A); // A on top

    expect(stack(nearlyConserved, 1)).toBeCloseTo(2, 12);
    expect(at(nearlyConserved, 1)).toEqual({
      A: expect.closeTo(1.8, 12),
      N: expect.closeTo(0.2, 12),
    });
  });

  test("a gap is drawn with its share but left out of the information content", () => {
    // Column 2: A, -, A -> 1/3 gaps, kept at Gap Threshold 0.5; its letters are all A.
    const [r] = runLogo(python!, [{ alphabet: "nucleotide", aligned: ["AA", "A-", "AA"] }]);
    const h = at(r, 2);
    expect(stack(r, 2)).toBeCloseTo(2, 12);
    expect(h.A).toBeCloseTo((2 / 3) * 2, 12);
    expect(h["-"]).toBeCloseTo((1 / 3) * 2, 12);
  });

  test("columns the centroid drops are left out and the rest renumbered", () => {
    // Column 2 is 2/3 gaps: absent at Gap Threshold 0.5, kept at 1.0.
    const aligned = ["A-C", "A-C", "AGC"];
    const [dropped, kept] = runLogo(python!, [
      { alphabet: "nucleotide", aligned, gapThreshold: 0.5, removeGaps: true },
      { alphabet: "nucleotide", aligned, gapThreshold: 1.0, removeGaps: true },
    ]);

    expect(dropped.centroid).toBe("AC");
    expect(Math.max(...dropped.rows.map(([p]) => p))).toBe(dropped.centroid.length);
    expect(Object.keys(at(dropped, 2))).toEqual(["C"]); // position 2 is now the C column

    expect(kept.centroid).toHaveLength(3);
    expect(Math.max(...kept.rows.map(([p]) => p))).toBe(3);
    expect(at(kept, 2)).toHaveProperty("G");
  });

  test("a single member: alphabet letters at full height, N at the floor", () => {
    const [r] = runLogo(python!, [{ alphabet: "nucleotide", aligned: ["ACNG"] }]);
    expect(r.rows).toEqual([
      [1, "A", 2],
      [2, "C", 2],
      [3, "N", r.minBits],
      [4, "G", 2],
    ]);
  });
});
