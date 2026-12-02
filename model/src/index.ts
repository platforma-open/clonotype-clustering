import type { GraphMakerState } from "@milaboratories/graph-maker";
import strings from "@milaboratories/strings";
import type {
  ColumnRecipe,
  DatasetOption,
  PColumnIdAndSpec,
  PColumnSpec,
  PFrameHandle,
  PlDataTableStateV2,
  PlMultiSequenceAlignmentModel,
  PlRef,
  SUniversalPColumnId,
} from "@platforma-sdk/model";
import {
  BlockModelV3,
  Column,
  DataModelBuilder,
  buildDatasetOptions,
  createPFrameForGraphs,
  createPlDataTableStateV2,
  createPlDataTableV3,
  isPColumnSpec,
  splitByAxes,
} from "@platforma-sdk/model";
import { kind } from "@platforma-open/milaboratories.clonotype-clustering.kind";
export type * from "@milaboratories/helpers";

/** Map user-facing similarity type to mmseqs2 similarity type */
export const similarityTypeOptions = [
  { label: "Exact Match", value: "sequence-identity" },
  { label: "BLOSUM40", value: "blosum40" },
  { label: "BLOSUM50", value: "blosum50" },
  { label: "BLOSUM62", value: "blosum62" },
  { label: "BLOSUM80", value: "blosum80" },
  { label: "BLOSUM90", value: "blosum90" },
] as const;

export const centroidAlignmentOptions = [
  { label: "Automatic", value: "auto" },
  { label: "Gapped (MSA)", value: "gapped" },
  { label: "Ungapped (fixed length)", value: "ungapped" },
] as const;

export const clusteringToolOptions = [
  { label: "Easy Cluster", value: "easy-cluster" },
  { label: "Easy Linclust", value: "easy-linclust" },
] as const;

type OldArgs = {
  defaultBlockLabel: string;
  customBlockLabel: string;
  datasetRef?: PlRef;
  sequencesRef: SUniversalPColumnId[];
  // Added sequenceType here for future use in algorithm selection in workflow
  sequenceType: "aminoacid" | "nucleotide";
  identity: number;
  similarityType:
    | "sequence-identity"
    | "blosum40"
    | "blosum50"
    | "blosum62"
    | "blosum80"
    | "blosum90";
  coverageThreshold: number; // fraction of aligned residues required
  coverageMode: 0 | 1 | 2 | 3 | 4 | 5; // Complex option. Not available to user
  highPrecision: boolean; // use high-precision mmseqs2 settings (suitable for short sequences like CDR3)
  trimStart?: number; // number of amino acids to remove from the beginning
  trimEnd?: number; // number of amino acids to remove from the end
  clusteringTool: "easy-cluster" | "easy-linclust";
  mem?: number;
  cpu?: number;
};

type OldUiState = {
  tableState: PlDataTableStateV2;
  graphStateBubble: GraphMakerState;
  alignmentModel: PlMultiSequenceAlignmentModel;
  graphStateHistogram: GraphMakerState;
};

type BlockDataV1 = Omit<BlockData, "subtitleLabel"> & {
  defaultBlockLabel: string;
};

export type BlockData = {
  customBlockLabel: string;
  // Labels of the chosen sequence columns as the result pool shows them, kept in sync
  // by the UI; feeds the subtitle only, never the workflow.
  subtitleLabel?: string;
  datasetRef?: PlRef;
  // Optional `pl7.app/isSubset` column picked alongside the dataset (e.g. a
  // repertoire-labeling label). Only clonotypes present in it are clustered.
  filterRef?: PlRef;
  sequencesRef: SUniversalPColumnId[];
  sequenceType: "aminoacid" | "nucleotide";
  identity: number;
  similarityType:
    | "sequence-identity"
    | "blosum40"
    | "blosum50"
    | "blosum62"
    | "blosum80"
    | "blosum90";
  coverageThreshold: number; // fraction of aligned residues required
  coverageMode: 0 | 1 | 2 | 3 | 4 | 5; // Complex option. Not available to user
  highPrecision: boolean; // use high-precision mmseqs2 settings (suitable for short sequences like CDR3)
  trimStart?: number; // number of amino acids to remove from the beginning
  trimEnd?: number; // number of amino acids to remove from the end
  clusteringTool: "easy-cluster" | "easy-linclust";
  // Consensus threshold for the theoretical (consensus) centroid: minimum
  // abundance-weighted fraction a residue must reach in an MSA column to be emitted,
  // otherwise "X". Range 0-1, default 0.6.
  consensusThreshold: number;
  // Fraction of an MSA column's abundance weight that gaps must EXCEED for the position
  // to count as absent from the cluster; such a column yields "-" instead of a residue.
  // Mirrors HMMER hmmbuild --symfrac stated in gap terms (gapThreshold = 1 - symfrac),
  // same 0.5 default. At 1.0 every column holding a residue is kept; at 0.0 any column
  // containing a gap is absent. The comparison is strict so both endpoints stay usable.
  // Separate from consensusThreshold, which decides WHICH residue a present position has.
  gapThreshold: number;
  // How a cluster's members are laid out in columns before the vote. "gapped" runs a
  // kalign MSA, which may insert internal gaps and widen the layout past the input
  // length. "ungapped" forbids internal gaps and allows only terminal offsets — the
  // model FaSTPACE uses for peptides and MEME for motifs. On a fixed-length library
  // every offset is 0, so the centroid keeps the input length exactly and is the optimal
  // median string under Hamming distance. "auto" (the default) leaves the pick to the
  // workflow, which chooses ungapped only for a peptide library whose sequence lengths sit
  // at one value — a fact about the library, which only the data can answer, so the
  // resolved value is not known here.
  centroidAlignment: "auto" | "gapped" | "ungapped";
  // Whether the centroid (and the profile distance / reference centroid measured
  // against it) is weighted by clonotype abundance. When false every clonotype
  // counts equally and column ties break deterministically (alphabetically), so the
  // centroid reflects the cluster's sequence set rather than which clones expanded.
  // Default false (equal weight).
  weightByAbundance: boolean;
  // Additionally expose a dataset of per-cluster plurality-consensus centroid sequences
  // (weighted per-column argmax, no threshold, no 'X' — the theoretical centroid at
  // threshold 0). Peptide inputs only. Default false.
  generateDataset: boolean;
  mem?: number;
  cpu?: number;
  tableState: PlDataTableStateV2;
  graphStateBubble: GraphMakerState;
  alignmentModel: PlMultiSequenceAlignmentModel;
  graphStateHistogram: GraphMakerState;
};

/** Settings part of the block label, shared by the trace label and the subtitle. */
export function labelFromParams(data: BlockData): string {
  const parts: string[] = [];
  parts.push(
    similarityTypeOptions.find((o) => o.value === data.similarityType)?.label ?? "BLOSUM62",
  );
  parts.push(`ident:${data.identity}`);
  parts.push(`cov:${data.coverageThreshold}`);
  if ((data.trimStart ?? 0) > 0) {
    parts.push(`trimStart: ${data.trimStart}`);
  }
  if ((data.trimEnd ?? 0) > 0) {
    parts.push(`trimEnd: ${data.trimEnd}`);
  }
  // Included so two blocks placed side by side to compare centroid settings do not end up
  // with identical labels. Only the non-default value is appended, keeping the label
  // short for the common case.
  if (data.centroidAlignment !== "auto") {
    parts.push(data.centroidAlignment);
  }
  return parts.join(", ");
}

/** Subtitle shown when the user has not set a custom block label. */
export function defaultSubtitle(data: BlockData): string {
  return [data.subtitleLabel, labelFromParams(data)].filter(Boolean).join(", ");
}

/**
 * Split [sampleId, clusterId] columns along sampleId into one clusterId-keyed column per sample.
 * `undefined` while the data is not ready. The workflow imports these columns with
 * `partitionKeyLength: 1`, so sampleId is always a partition axis; any split error is unexpected
 * and reaches the table's output status.
 */
function splitPerSample(columns: ColumnRecipe[]): ColumnRecipe[] | undefined {
  if (columns.length === 0) return [];
  return splitByAxes(columns, [{ idx: 0 }]);
}

const defaultSimilarityType = similarityTypeOptions[3];

const dataModel = new DataModelBuilder({ kind })
  .from<BlockDataV1>("v1")
  .upgradeLegacy<OldArgs, OldUiState>(({ args, uiState }) => ({
    ...args,
    similarityType:
      (args.similarityType as string) === "alignment-score" ? "blosum62" : args.similarityType,
    consensusThreshold: 0.6,
    gapThreshold: 0.5,
    // Not "auto": a project made before this setting existed ran the gapped layout, and
    // reopening it should not silently switch the model underneath its results.
    centroidAlignment: "gapped",
    weightByAbundance: false,
    generateDataset: false,
    tableState: uiState.tableState,
    graphStateBubble: uiState.graphStateBubble,
    alignmentModel: uiState.alignmentModel,
    graphStateHistogram: uiState.graphStateHistogram,
  }))
  // The old label mixed column labels from the result pool with settings; the settings part
  // is recomputed from data, and the column part returns on the next sequence pick.
  .migrate<BlockData>("v2", ({ defaultBlockLabel: _, ...rest }) => ({
    ...rest,
    subtitleLabel: "",
  }))
  // `params` is absent when a block is created by hand rather than from a
  // template, so every field the contract carries keeps its own default.
  .init(({ params }) => ({
    ...params,
    customBlockLabel: params?.customBlockLabel ?? "",
    subtitleLabel: "",
    sequencesRef: params?.sequencesRef ?? [],
    sequenceType: params?.sequenceType ?? "aminoacid",
    identity: params?.identity ?? 0.8,
    similarityType: params?.similarityType ?? defaultSimilarityType.value,
    coverageThreshold: params?.coverageThreshold ?? 0.8, // default value matching MMseqs2 default
    coverageMode: params?.coverageMode ?? 0, // default to coverage of query and target
    highPrecision: params?.highPrecision ?? false, // default to off, can be enabled manually in advanced settings
    trimStart: params?.trimStart ?? 0, // default to no trimming from start
    trimEnd: params?.trimEnd ?? 0, // default to no trimming from end
    clusteringTool: params?.clusteringTool ?? "easy-cluster",
    consensusThreshold: params?.consensusThreshold ?? 0.6, // default majority threshold for the theoretical centroid
    gapThreshold: params?.gapThreshold ?? 0.5, // HMMER --symfrac 0.5 default, stated in gap terms
    // Resolved in the workflow: ungapped for a peptide library of one length, else gapped
    centroidAlignment: params?.centroidAlignment ?? "auto",
    weightByAbundance: params?.weightByAbundance ?? false, // default to equal-weight centroid (abundance ignored)
    generateDataset: params?.generateDataset ?? false, // off by default; peptide inputs only
    tableState: createPlDataTableStateV2(),
    graphStateBubble: {
      title: "Most abundant clusters",
      template: "bubble",
      currentTab: null,
      layersSettings: {
        bubble: {
          normalizationDirection: null,
        },
      },
    },
    alignmentModel: {},
    graphStateHistogram: {
      title: strings.titles.histogram,
      template: "bins",
      currentTab: null,
      layersSettings: {
        bins: { fillColor: "#99e099" },
      },
      axesSettings: {
        axisY: {
          axisLabelsAngle: 90,
          scale: "log",
        },
        other: { binsCount: 30 },
      },
    },
  }));

// Key axes of the datasets this block clusters: bulk and single-cell clonotypes, and variants.
const DATASET_KEY_AXES: ReadonlySet<string> = new Set([
  "pl7.app/vdj/clonotypeKey",
  "pl7.app/vdj/scClonotypeKey",
  "pl7.app/variantKey",
]);

export const platforma = BlockModelV3.create({ dataModel, kind })

  // Inverse of `init` — the same fields, projected back out for template export.
  // The table's grid state, the two graph states and the alignment model are
  // view state and never cross the boundary. The block holds no file handles, so
  // nothing here is bound to the machine it was exported from.
  .templateParams((data) => ({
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
  }))

  .args((data) => {
    if (!data.datasetRef) throw new Error("Dataset is required");
    if (!data.sequencesRef.length) throw new Error("Sequences are required");
    return {
      customBlockLabel: data.customBlockLabel,
      paramsLabel: labelFromParams(data),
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
    };
  })

  // Datasets, each with its subset columns (`pl7.app/isSubset`, e.g. repertoire-labeling labels
  // or Lead Selection picks) as filters.
  .output(
    "datasetOptions",
    (ctx): DatasetOption[] =>
      buildDatasetOptions(ctx, {
        primary: (spec) => {
          if (!isPColumnSpec(spec) || spec.annotations?.["pl7.app/isAnchor"] !== "true")
            return false;
          const [sampleAxis, keyAxis] = spec.axesSpec;
          return (
            spec.axesSpec.length === 2 &&
            sampleAxis.name === "pl7.app/sampleId" &&
            DATASET_KEY_AXES.has(keyAxis.name) &&
            // Exclude this block's OWN exported centroid dataset from the input picker
            keyAxis.domain?.["pl7.app/clustering/algorithm"] === undefined
          );
        },
        // Only subsets keyed by the clonotype axis alone. The SDK already limits filter axes to
        // the dataset's; a sample axis would add rows per sample to the per-clonotype tables.
        filter: (spec) =>
          isPColumnSpec(spec) &&
          spec.axesSpec.length === 1 &&
          DATASET_KEY_AXES.has(spec.axesSpec[0].name),
        requireEnrichments: false,
      }) ?? [],
  )

  // Hides the multiple sequence alignment button for Peptide Profiling data and for variantKey
  // inputs with no run id; Amplicon Profiling data keeps it in both modes.
  .output("hideMsa", (ctx): boolean => {
    const ref = ctx.data.datasetRef;
    if (ref === undefined) return false;
    const keyAxis = ctx.resultPool.getPColumnSpecByRef(ref)?.axesSpec[1];
    if (keyAxis?.name !== "pl7.app/variantKey") return false;
    const domain = keyAxis.domain ?? {};
    const declared = domain["pl7.app/modality"];
    if (declared === "vdj" || declared === "amplicon") return false;
    if (domain["pl7.app/peptide/extractionRunId"] !== undefined) return true;
    if (domain["pl7.app/repertoire/extractionRunId"] !== undefined) return false;
    if (domain["pl7.app/vdj/clonotypingRunId"] !== undefined) return false;
    return true;
  })

  .output("sequenceOptions", (ctx) => {
    const ref = ctx.data.datasetRef;
    if (ref === undefined) return undefined;

    const keyAxis = ctx.resultPool.getPColumnSpecByRef(ref)?.axesSpec[1];
    const axis1Name = keyAxis?.name;
    const keyAxisDomain = keyAxis?.domain ?? {};

    // Both peptide-extraction and synthetic-repertoire-profiler key sequences on
    // the pl7.app/variantKey axis; the axis domain distinguishes the two modalities:
    //   peptide-extraction           -> pl7.app/peptide/extractionRunId    (feature "peptide")
    //   synthetic-repertoire-profiler -> pl7.app/repertoire/extractionRunId (feature "amplicon-sequence")
    const isPeptide =
      axis1Name === "pl7.app/variantKey" &&
      keyAxisDomain["pl7.app/peptide/extractionRunId"] !== undefined;
    const isAmplicon =
      axis1Name === "pl7.app/variantKey" &&
      keyAxisDomain["pl7.app/repertoire/extractionRunId"] !== undefined;
    // Paired chains live in the scClonotypeChain column domain. Imported paired sets have them
    // on pl7.app/variantKey, so ask for such a column rather than trusting the axis name.
    //
    // Scoped to the dataset's clonotype axis, like the matchers below. A selector without `axes`
    // carries no anchor reference at all, so it is matched against the whole result pool: a
    // single-cell block anywhere in the project would mark every bulk dataset as paired, and the
    // paired matcher would then find no sequence columns on the bulk axis.
    const perChainColumns = ctx.resultPool.getAnchoredPColumns({ main: ref }, [
      {
        axes: [{ anchor: "main", idx: 1 }],
        name: "pl7.app/vdj/sequence",
        domain: { "pl7.app/vdj/scClonotypeChain/index": "primary" },
      },
    ]);
    const isSingleCell =
      axis1Name === "pl7.app/vdj/scClonotypeKey" || (perChainColumns?.length ?? 0) > 0;

    const sequenceMatchers = [];

    if (isPeptide) {
      sequenceMatchers.push({
        axes: [{ anchor: "main", idx: 1 }],
        name: "pl7.app/sequence",
        domain: {
          "pl7.app/feature": "peptide",
          "pl7.app/alphabet": ctx.data.sequenceType,
        },
      });
    } else if (isAmplicon) {
      // Feature-agnostic discovery (mirrors the VDJ branch below): match every
      // pl7.app/sequence on the variant axis regardless of pl7.app/feature, so the
      // whole-variant sequence (feature "amplicon-sequence") and each region
      // subsequence (feature = region name) all surface as options. Each column
      // carries a distinct feature in its derived id, so the workflow's
      // addSingle(ref) resolves the picked sequence uniquely.
      sequenceMatchers.push({
        axes: [{ anchor: "main", idx: 1 }],
        name: "pl7.app/sequence",
        domain: {
          "pl7.app/alphabet": ctx.data.sequenceType,
        },
      });
    } else {
      // const allowedFeatures = ['CDR1', 'CDR2', 'CDR3', 'FR1', 'FR2',
      //   'FR3', 'FR4', 'FR4InFrame', 'VDJRegion', 'VDJRegionInFrame'];
      // for (const feature of allowedFeatures) {
      if (isSingleCell) {
        sequenceMatchers.push({
          axes: [{ anchor: "main", idx: 1 }],
          name: "pl7.app/vdj/sequence",
          domain: {
            // 'pl7.app/vdj/feature': feature,
            "pl7.app/vdj/scClonotypeChain/index": "primary",
            "pl7.app/alphabet": ctx.data.sequenceType,
          },
        });
      } else {
        sequenceMatchers.push({
          axes: [{ anchor: "main", idx: 1 }],
          name: "pl7.app/vdj/sequence",
          domain: {
            // 'pl7.app/vdj/feature': feature,
            "pl7.app/alphabet": ctx.data.sequenceType,
          },
        });
      }

      // Check if any PColumns in the dataset have the name "pl7.app/vdj/scFv-sequence"
      const scfvColumns = ctx.resultPool.getAnchoredPColumns({ main: ref }, [
        {
          axes: [{ anchor: "main", idx: 1 }],
          name: "pl7.app/vdj/scFv-sequence",
        },
      ]);
      if (scfvColumns && scfvColumns.length > 0) {
        sequenceMatchers.push({
          axes: [{ anchor: "main", idx: 1 }],
          name: "pl7.app/vdj/scFv-sequence",
          domain: {
            "pl7.app/alphabet": ctx.data.sequenceType,
          },
        });
      }
    }

    return ctx.resultPool.getCanonicalOptions({ main: ref }, sequenceMatchers, {
      ignoreMissingDomains: true,
      labelOps: {
        includeNativeLabel: true,
      },
    });
  })

  .output("isSingleCell", (ctx) => {
    if (ctx.data.datasetRef === undefined) return undefined;

    const spec = ctx.resultPool.getPColumnSpecByRef(ctx.data.datasetRef);
    if (spec === undefined) {
      return undefined;
    }

    // Same test as in sequenceOptions above, including the axis scoping.
    const perChainColumns = ctx.resultPool.getAnchoredPColumns({ main: ctx.data.datasetRef }, [
      {
        axes: [{ anchor: "main", idx: 1 }],
        name: "pl7.app/vdj/sequence",
        domain: { "pl7.app/vdj/scClonotypeChain/index": "primary" },
      },
    ]);
    return (
      spec.axesSpec[1].name === "pl7.app/vdj/scClonotypeKey" || (perChainColumns?.length ?? 0) > 0
    );
  })

  .output(
    "modality",
    (ctx) => {
      const spec = ctx.data.datasetRef
        ? ctx.resultPool.getPColumnSpecByRef(ctx.data.datasetRef)
        : undefined;
      if (!spec) return undefined;
      for (const ax of spec.axesSpec) {
        if (ax.name === "pl7.app/variantKey") {
          // Same rule as the workflow's isPeptide (main.tpl.tengo): a peptide or repertoire
          // extraction run id, unless Amplicon Profiling declares the run "vdj". The UI shows the
          // logo text, the consensus-export checkbox and the short-peptide warning on it.
          const domain = ax.domain ?? {};
          const isWholeSequence =
            domain["pl7.app/peptide/extractionRunId"] !== undefined ||
            domain["pl7.app/repertoire/extractionRunId"] !== undefined;
          return isWholeSequence && domain["pl7.app/modality"] !== "vdj"
            ? "peptide"
            : "antibody_tcr";
        }
        if (ax.name === "pl7.app/vdj/clonotypeKey" || ax.name === "pl7.app/vdj/scClonotypeKey")
          return "antibody_tcr";
      }
      // Fallback when the input is resolved but unrecognized.
      return "antibody_tcr";
    },
    { retentive: true },
  )

  .output("inputState", (ctx): boolean | undefined => {
    // Not-ready-safe read — getDataAsJson throws mid-run here on remote backends (MILAB-6318).
    const inputState = ctx.outputs?.resolve("isEmpty")?.getDataAsJsonOrUndefined<unknown>();
    if (typeof inputState === "boolean") {
      return inputState;
    }
    return undefined;
  })

  .output("minPeptideLength", (ctx): number | undefined => {
    // Not-ready-safe read — getDataAsJson throws mid-run here on remote backends (MILAB-6318).
    const data = ctx.outputs
      ?.resolve({ field: "minPeptideLength", allowPermanentAbsence: true })
      ?.getDataAsJsonOrUndefined<{ min_len: number | null }>();
    return data?.min_len ?? undefined;
  })

  .outputWithStatus("clustersTable", (ctx) => {
    const pCols = ctx.outputs?.resolve("clustersPf")?.getPColumns();
    if (pCols === undefined) return undefined;
    const primaryColumns = pCols.map((c) => Column(c)).filter((c) => c !== undefined);

    // Per-sample cluster abundance lives on [sampleId, clusterId] in the plots frame.
    // Split it along sampleId into one column per sample, keyed on clusterId alone.
    // The table waits for the split: the grid saves its hidden-column list on first render,
    // and columns that join later are shown even though they are optional.
    const pfCols = ctx.outputs?.resolve("pf")?.getPColumns();
    if (pfCols === undefined) return undefined;
    const perSampleAbundance = pfCols
      .filter(
        (c) =>
          c.spec.axesSpec.length === 2 &&
          c.spec.axesSpec[1].name === "pl7.app/clusterId" &&
          c.spec.annotations?.["pl7.app/isAbundance"] === "true",
      )
      .map((c) => Column(c))
      .filter((c) => c !== undefined);
    const perSampleColumns = splitPerSample(perSampleAbundance);
    if (perSampleColumns === undefined) return undefined;

    return createPlDataTableV3(ctx, {
      primaryColumns,
      columns: perSampleColumns,
      tableState: ctx.data.tableState,
    });
  })

  .output("mmseqsOutput", (ctx) => ctx.outputs?.resolve("mmseqsOutput")?.getLogHandle())

  .output("msaPf", (ctx) => {
    const msaCols = ctx.outputs?.resolve("msaPf")?.getPColumns();
    if (!msaCols) return undefined;

    // When trimming is enabled, use trimmed sequences from msaPf only
    const trimEnabled = (ctx.data.trimStart ?? 0) > 0 || (ctx.data.trimEnd ?? 0) > 0;
    if (trimEnabled) {
      return createPFrameForGraphs(ctx, msaCols);
    }

    const datasetRef = ctx.data.datasetRef;
    if (datasetRef === undefined) return undefined;

    const sequencesRef = ctx.data.sequencesRef;
    if (sequencesRef.length === 0) return undefined;

    const seqCols = ctx.resultPool.getAnchoredPColumns(
      { main: datasetRef },
      sequencesRef.map((s) => JSON.parse(s) as never),
    );
    if (seqCols === undefined) return undefined;

    return createPFrameForGraphs(ctx, [...msaCols, ...seqCols]);
  })

  .output("linkerColumnId", (ctx) => {
    const pCols = ctx.outputs?.resolve("msaPf")?.getPColumns();
    if (!pCols) return undefined;
    return pCols.find((p) => p.spec.annotations?.["pl7.app/isLinkerColumn"] === "true")?.id;
  })

  .output("clusterAbundanceSpec", (ctx) => {
    // Not-ready-safe read — getDataAsJson throws mid-run here on remote backends (MILAB-6318).
    return ctx.outputs?.resolve("clusterAbundanceSpec")?.getDataAsJsonOrUndefined<PColumnSpec>();
  })

  .output("inputSpec", (ctx) => {
    const anchor = ctx.data.datasetRef;
    if (anchor === undefined) return undefined;
    const anchorSpec = ctx.resultPool.getPColumnSpecByRef(anchor);
    if (anchorSpec === undefined) return undefined;
    return anchorSpec;
  })

  .outputWithStatus("clustersPf", (ctx): PFrameHandle | undefined => {
    const pCols = ctx.outputs?.resolve("pf")?.getPColumns();
    if (pCols === undefined) {
      return undefined;
    }

    return createPFrameForGraphs(ctx, pCols);
  })

  .outputWithStatus("centroidDatasetPf", (ctx): PFrameHandle | undefined => {
    // centroidDatasetPf is only exported by the workflow when the "Generate centroid
    // dataset" checkbox is on (peptide inputs); allowPermanentAbsence so resolving it
    // when off returns undefined instead of throwing "input field not found".
    const pCols = ctx.outputs
      ?.resolve({ field: "centroidDatasetPf", allowPermanentAbsence: true })
      ?.getPColumns();
    if (pCols === undefined) {
      return undefined;
    }

    return createPFrameForGraphs(ctx, pCols);
  })

  .outputWithStatus("bubblePlotPf", (ctx): PFrameHandle | undefined => {
    const pCols = ctx.outputs?.resolve("bubblePlotPf")?.getPColumns();
    if (pCols === undefined) {
      return undefined;
    }

    return createPFrameForGraphs(ctx, pCols);
  })

  .output("bubblePlotPfPcols", (ctx) => {
    const pCols = ctx.outputs?.resolve("bubblePlotPf")?.getPColumns();
    if (pCols === undefined) {
      return undefined;
    }

    return pCols.map(
      (c) =>
        ({
          columnId: c.id,
          spec: c.spec,
        }) satisfies PColumnIdAndSpec,
    );
  })

  // Returns a list of Pcols for plot defaults
  .output("clustersPfPcols", (ctx) => {
    const pCols = ctx.outputs?.resolve("pf")?.getPColumns();
    if (pCols === undefined || pCols.length === 0) {
      return undefined;
    }

    return pCols.map(
      (c) =>
        ({
          columnId: c.id,
          spec: c.spec,
        }) satisfies PColumnIdAndSpec,
    );
  })

  .output("isRunning", (ctx) => ctx.outputs?.getIsReadyOrError() === false)

  .title(() => "Sequence Clustering")

  .subtitle((ctx) => ctx.data.customBlockLabel || defaultSubtitle(ctx.data))

  .sections((_ctx) => [
    { type: "link", href: "/", label: strings.titles.main },
    { type: "link", href: "/bubble", label: "Most Abundant Clusters" },
    { type: "link", href: "/histogram", label: "Cluster Size Histogram" },
  ])

  .done();
