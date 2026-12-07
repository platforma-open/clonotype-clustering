import type { BlockParams } from "@platforma-open/milaboratories.clonotype-clustering.kind";
import type { PlRef, SUniversalPColumnId } from "@platforma-sdk/model";
import {
  BlockStorageFacadeCallbacks,
  createBlockStorage,
  stringifyJson,
} from "@platforma-sdk/model";
import { describe, expect, test } from "vitest";
import type { BlockData } from "./index";
import { applyParams, templateParams } from "./params";

// The model registers its callbacks when it loads. Loaded here, before the cases below are
// collected, because they are built from the block's own defaults.
const callbackRegistry: Record<string, (...args: string[]) => unknown> = {};
Object.assign(globalThis, { cfgRenderCtx: { callbackRegistry } });
await import("./index");

const datasetRef: PlRef = {
  __isRef: true,
  blockId: "7d0c6a52-3f2e-4b8a-9c1d-0e5f4a3b2c10",
  name: "pf.abundance",
};
const filterRef: PlRef = {
  __isRef: true,
  blockId: "1a2b3c4d-5e6f-4a7b-8c9d-0e1f2a3b4c5d",
  name: "pf.isSubset",
};

const cdr3Heavy = columnId("CDR3", "A");
const cdr3Light = columnId("CDR3", "B");
const vdjHeavy = columnId("VDJRegion", "A");

/** Every setting away from its default, both refs and the resource limits set. */
const fullParams: BlockParams = {
  datasetRef,
  filterRef,
  sequencesRef: [cdr3Heavy, cdr3Light],
  sequenceType: "nucleotide",
  identity: 0.9,
  similarityType: "blosum80",
  coverageThreshold: 0.7,
  coverageMode: 2,
  highPrecision: true,
  trimStart: 2,
  trimEnd: 1,
  clusteringTool: "easy-linclust",
  consensusThreshold: 0.75,
  gapThreshold: 0.3,
  centroidAlignment: "ungapped",
  weightByAbundance: true,
  generateDataset: true,
  mem: 32,
  cpu: 8,
  customBlockLabel: "Heavy and light",
};

/** A dataset and one sequence column picked, the rest left at its defaults. */
const partialParams: BlockParams = { datasetRef, sequencesRef: [vdjHeavy], identity: 0.95 };

describe("applyParams(d, templateParams(d)) is d", () => {
  test.each(dataCases())("%s", (_, data) => {
    expect(applyParams(data, viaJson(templateParams(data)))).toEqual(data);
  });
});

describe("templateParams(applyParams(d, p)) does not depend on d", () => {
  const paramsCases: [string, BlockParams][] = [
    ["empty params", {}],
    ["partial params", partialParams],
    ["full params", fullParams],
  ];
  for (const [paramsName, params] of paramsCases) {
    test.each(dataCases())(`${paramsName} onto %s`, (_, data) => {
      const p = viaJson(params);
      expect(viaJson(templateParams(applyParams(data, p)))).toEqual(
        viaJson(templateParams(applyParams(defaults(), p))),
      );
    });
  }
});

describe("applyParams", () => {
  test("writes every setting the params carry", () => {
    expect(templateParams(applyParams(edited(), viaJson(fullParams)))).toEqual(fullParams);
  });

  test("sets a setting the params leave out to its default and unsets the refs and limits", () => {
    const applied = applyParams(edited(), viaJson(partialParams));
    const fromDefaults = defaults();
    expect(applied).toMatchObject({
      datasetRef,
      sequencesRef: [vdjHeavy],
      identity: 0.95,
      similarityType: fromDefaults.similarityType,
      trimStart: 0,
      centroidAlignment: "auto",
      customBlockLabel: "",
    });
    expect(viaJson(applied)).not.toHaveProperty("filterRef");
    expect(viaJson(applied)).not.toHaveProperty("mem");
    expect(viaJson(applied)).not.toHaveProperty("cpu");
  });

  test("keeps the table, graph and alignment view state", () => {
    const data = edited();
    const applied = applyParams(data, viaJson(partialParams));
    expect(applied.tableState).toEqual(data.tableState);
    expect(applied.graphStateBubble).toEqual(data.graphStateBubble);
    expect(applied.graphStateHistogram).toEqual(data.graphStateHistogram);
    expect(applied.alignmentModel).toEqual(data.alignmentModel);
  });

  test("keeps the subtitle label while the sequence columns stay the same", () => {
    const data = edited();
    const params = { ...templateParams(data), identity: 0.5 };
    expect(applyParams(data, viaJson(params)).subtitleLabel).toBe(data.subtitleLabel);
  });

  test("clears the subtitle label when the sequence columns change", () => {
    const data = edited();
    const params = { ...templateParams(data), sequencesRef: [cdr3Light, cdr3Heavy] };
    expect(applyParams(data, viaJson(params)).subtitleLabel).toBe("");
  });
});

describe("a block created from params", () => {
  test("without params is the defaults", () => {
    expect(initialDataFromParams({})).toEqual(defaults());
  });

  // Before `applyParams`, `init(params)` spread the params over the defaults: each field the
  // params carried replaced the default, the others kept it.
  test.each([
    ["partial params", partialParams],
    ["full params", fullParams],
  ])("from %s is what init(params) gave", (_, params) => {
    expect(initialDataFromParams(params)).toEqual(viaJson({ ...defaults(), ...params }));
  });

  test("the applyParams callback keeps view state on live data", () => {
    const data = edited();
    const storageJson = stringifyJson(createBlockStorage(data, currentVersion()));
    const result = callback(BlockStorageFacadeCallbacks.StorageApplyParams)(
      storageJson,
      JSON.stringify(partialParams),
    ) as { error?: string; storageJson?: string };
    expect(result.error).toBeUndefined();
    const applied = JSON.parse(result.storageJson!).__data as BlockData;
    expect(applied.graphStateBubble).toEqual(data.graphStateBubble);
    expect(applied.sequencesRef).toEqual([vdjHeavy]);
  });
});

// Internals

/** Params as the block receives them: they cross a JSON boundary, which drops undefined keys. */
function viaJson<T>(value: T): T {
  return JSON.parse(JSON.stringify(value)) as T;
}

function callback(name: string): (...args: string[]) => unknown {
  const fn = callbackRegistry[name];
  if (fn === undefined) throw new Error(`The ${name} callback is not registered`);
  return fn;
}

function initialStorage(): { __data: BlockData; __dataVersion: string } {
  return JSON.parse(callback(BlockStorageFacadeCallbacks.StorageInitial)() as string);
}

/** The block's own defaults, from its data model's `init`. */
function defaults(): BlockData {
  return initialStorage().__data;
}

function currentVersion(): string {
  return initialStorage().__dataVersion;
}

function initialDataFromParams(params: BlockParams): BlockData {
  const result = callback(BlockStorageFacadeCallbacks.StorageInitialFromParams)(
    JSON.stringify(params),
    "{}",
  ) as { error?: string; storageJson?: string };
  if (result.error !== undefined) throw new Error(result.error);
  return JSON.parse(result.storageJson!).__data;
}

/** A configured block a user has looked at: every setting changed, view state edited. */
function edited(): BlockData {
  const data = defaults();
  return {
    ...data,
    ...viaJson(fullParams),
    subtitleLabel: "CDR3 nt Heavy - CDR3 nt Light",
    tableState: {
      ...data.tableState,
      pTableParams: { ...data.tableState.pTableParams, hiddenColIds: [] },
    } as BlockData["tableState"],
    graphStateBubble: { ...data.graphStateBubble, title: "Top clusters by abundance" },
    graphStateHistogram: { ...data.graphStateHistogram, currentTab: "settings" },
    alignmentModel: { ...data.alignmentModel, sequenceColumnIds: [cdr3Heavy] },
  } as BlockData;
}

function dataCases(): [string, BlockData][] {
  const withoutRefs = edited();
  delete withoutRefs.datasetRef;
  delete withoutRefs.filterRef;
  delete withoutRefs.mem;
  delete withoutRefs.cpu;
  return [
    ["defaults", defaults()],
    ["edited data", edited()],
    ["edited data with no refs or limits", withoutRefs],
  ];
}

/** A sequence column id as the result pool's canonical options mint it: an anchored key. */
function columnId(feature: string, chain: string): SUniversalPColumnId {
  return JSON.stringify({
    axes: [{ anchor: "main", idx: 1 }],
    domain: {
      "pl7.app/alphabet": "aminoacid",
      "pl7.app/vdj/feature": feature,
      "pl7.app/vdj/scClonotypeChain": chain,
    },
    name: "pl7.app/vdj/sequence",
  }) as SUniversalPColumnId;
}
