import type { BlockParams } from "@platforma-open/milaboratories.clonotype-clustering.kind";
import type { BlockData } from "./index";

/**
 * The settings a block starts with, and what a setting the params leave out is set to.
 * Not the defaults of `datasetRef`, `filterRef`, `mem` and `cpu`: those start unset.
 */
export function defaultSettings() {
  return {
    customBlockLabel: "",
    sequencesRef: [],
    sequenceType: "aminoacid",
    identity: 0.8,
    similarityType: "blosum62",
    coverageThreshold: 0.8, // default value matching MMseqs2 default
    coverageMode: 0, // default to coverage of query and target
    highPrecision: false, // default to off, can be enabled manually in advanced settings
    trimStart: 0, // default to no trimming from start
    trimEnd: 0, // default to no trimming from end
    clusteringTool: "easy-cluster",
    consensusThreshold: 0.6, // default majority threshold for the theoretical centroid
    gapThreshold: 0.5, // HMMER --symfrac 0.5 default, stated in gap terms
    // Resolved in the workflow: ungapped for a peptide library of one length, else gapped
    centroidAlignment: "auto",
    weightByAbundance: false, // default to equal-weight centroid (abundance ignored)
    generateDataset: false, // off by default; peptide inputs only
  } satisfies Partial<BlockData>;
}

/**
 * Projects the data onto the params a project template carries — the inverse of
 * {@link applyParams}. The table's grid state, the two graph states and the alignment model
 * are view state and never cross the boundary. The block holds no file handles, so nothing
 * here is bound to the machine it was exported from.
 */
export function templateParams(data: BlockData): BlockParams {
  return {
    datasetRef: data.datasetRef,
    filterRef: data.filterRef,
    sequencesRef: data.sequencesRef,
    sequenceType: data.sequenceType,

    identity: data.identity,
    similarityType: data.similarityType,
    coverageThreshold: data.coverageThreshold,
    coverageMode: data.coverageMode,
    highPrecision: data.highPrecision,
    trimStart: data.trimStart,
    trimEnd: data.trimEnd,
    clusteringTool: data.clusteringTool,

    consensusThreshold: data.consensusThreshold,
    gapThreshold: data.gapThreshold,
    centroidAlignment: data.centroidAlignment,
    weightByAbundance: data.weightByAbundance,
    generateDataset: data.generateDataset,

    mem: data.mem,
    cpu: data.cpu,

    customBlockLabel: data.customBlockLabel,
  };
}

/**
 * Puts params onto block data — the inverse of {@link templateParams}. A block created from
 * params gets them on top of its defaults; a block reconfigured by them gets them on top of
 * its current data.
 *
 * Every field of the params is a whole value, written from the params: one they leave out
 * takes its default, and `datasetRef`, `filterRef`, `mem` and `cpu` become unset. The view
 * state (table, graphs, alignment) is kept. `subtitleLabel` names the chosen sequence columns
 * and is kept while they stay the same; for other columns it is cleared, and the UI fills it
 * again from the result pool, as it does after a pick.
 */
export function applyParams(data: BlockData, params: BlockParams): BlockData {
  const defaults = defaultSettings();
  const sequencesRef = params.sequencesRef ?? defaults.sequencesRef;
  return {
    ...data,
    subtitleLabel: sameItems(sequencesRef, data.sequencesRef) ? data.subtitleLabel : "",

    datasetRef: params.datasetRef,
    filterRef: params.filterRef,
    sequencesRef,
    sequenceType: params.sequenceType ?? defaults.sequenceType,

    identity: params.identity ?? defaults.identity,
    similarityType: params.similarityType ?? defaults.similarityType,
    coverageThreshold: params.coverageThreshold ?? defaults.coverageThreshold,
    coverageMode: params.coverageMode ?? defaults.coverageMode,
    highPrecision: params.highPrecision ?? defaults.highPrecision,
    trimStart: params.trimStart ?? defaults.trimStart,
    trimEnd: params.trimEnd ?? defaults.trimEnd,
    clusteringTool: params.clusteringTool ?? defaults.clusteringTool,

    consensusThreshold: params.consensusThreshold ?? defaults.consensusThreshold,
    gapThreshold: params.gapThreshold ?? defaults.gapThreshold,
    centroidAlignment: params.centroidAlignment ?? defaults.centroidAlignment,
    weightByAbundance: params.weightByAbundance ?? defaults.weightByAbundance,
    generateDataset: params.generateDataset ?? defaults.generateDataset,

    mem: params.mem,
    cpu: params.cpu,

    customBlockLabel: params.customBlockLabel ?? defaults.customBlockLabel,
  };
}

// Internals

function sameItems(a: readonly string[], b: readonly string[]): boolean {
  return a.length === b.length && a.every((item, i) => item === b[i]);
}
