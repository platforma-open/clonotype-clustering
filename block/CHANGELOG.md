# @platforma-open/milaboratories.clonotype-clustering

## 4.10.1

### Patch Changes

- bb80a87: Clustering steps request memory from their input size; the Memory setting, when set, is a minimum, and a step still requests more when its input needs more. With the setting below 64 GiB, FASTA preparation and result processing no longer take a fixed 16 and 32 GiB.

## 4.10.0

### Patch Changes

- 659027d: The block declares `applyParams`: params from a template or an agent set the clustering settings and inputs and keep the table, graph and alignment view state.
- 947fe98: Update the Platforma SDK to 1.97.

## 4.9.0

### Minor Changes

- 1faff70: For peptide inputs, the residue logo now shows letter heights in bits: conserved positions stand tall, variable ones low.

  - The logo column is now "Residue logo height (bits)" and replaces "Residue frequency", so a saved logo graph needs it picked again as Y. Turn on Normalize in the logo to see each position's shares, as before.
  - The logo follows the centroid: positions the centroid leaves out by Gap Threshold are left out of the logo too, so each logo position matches a centroid letter.
  - Clusters with more than 1,000 different sequences now use the most abundant ones for the centroid: up to 5,000 for amino acids, 1,000 for nucleotides.
  - Updating re-runs the block, and centroids and logos in existing projects can change.

## 4.8.3

### Patch Changes

- 2a38432: Exported columns keep the same name in every run. The names carry the column's position (`pf.abundance0`), and the position came from the order Tengo walks a map in, which is random: the abundance column was `pf.abundance0` in one run and `pf.abundance1` in another. A block below that had saved the name, or a project made from a template, then failed with "Anchor 'main' is not unmarshalled … BResolveSingleNoResult". The columns are now walked by sorted key, so the abundance column is always `pf.abundance0`.

## 4.8.2

### Patch Changes

- 1b6e630: Republish the software: the 4.3.0 binary packages were not uploaded and still carry the previous scripts, so clustering failed on local (binary) backends with "unrecognized arguments: --emit-cluster-profile".

## 4.8.1

## 4.8.0

### Minor Changes

- f703b52: For peptide inputs, the block exports the residue frequencies of every cluster (`pl7.app/clustering/residueFrequency`, axes cluster × chain × position × residue, values 0–1, gap rows kept), so a sequence logo can be drawn per cluster. The frequencies come from the per-column vote the block already runs to build each cluster's consensus, with the same abundance weighting, so no extra alignment is run. Non-peptide inputs get no new column. graph-maker is updated to 1.10.7.

## 4.7.8

### Patch Changes

- 706f036: Give the centroid dataset its own identity when the clustered dataset came from Amplicon Profiling. The centroid key axis now overrides `pl7.app/repertoire/extractionRunId` with the clustering block id, as it already did for `pl7.app/peptide/extractionRunId`. Before, the centroid axis still matched the parent dataset's axis, so the parent's columns attached to it: Sequence Properties failed to build its results table on a centroid dataset ("is not a valid canonical column id").

## 4.7.7

### Patch Changes

- ab8cd89: Centroid datasets are named after their clustering block ("Centroids <block label>"), so centroid datasets from different clustering blocks no longer share one name in dataset pickers. The plot pages no longer add extra space above the chart title.

## 4.7.6

### Patch Changes

- 906992f: Per-sample cluster abundance columns no longer carry pl7.app/isAnchor, so cluster axes are not mistaken for dataset axes.

## 4.7.5

### Patch Changes

- 2e96085: Update the SDK and build the dataset list with buildDatasetOptions (requireEnrichments: false), replacing the custom merge of datasets and their subset filters.

## 4.7.4

### Patch Changes

- 9c6021a: - Fix the Multiple Sequence Alignment for datasets from Redefine Clonotypes
  - Update the SDK and the charts

## 4.7.3

### Patch Changes

- 5671ca6: Show export button for main table

## 4.7.2

### Patch Changes

- e7d9f19: Release every package through npm trusted publishing (OIDC) so each package's trusted publisher is used before it expires.

## 4.7.1

### Patch Changes

- c978d8d: Add per-sample cluster abundance (count and within-sample fraction) to the main clusters table, one column per sample, hidden by default. The table is now built with `createPlDataTableV3`. Fix the descriptions of the per-sample cluster abundance columns: they are sums over the cluster's clonotypes, not per-clonotype values.

## 3.8.0

### Minor Changes

- f86716a: Update input subset domain annotation

## 3.7.0

### Minor Changes

- 58d1cb9: Update MMseqs2 software to 1.19.0

## 3.6.0

### Minor Changes

- 4fdc145: Add filter ID stamp to cluster axis

## 3.5.0

### Minor Changes

- b2546cb: Allow selection of filtered data as input

## 3.4.1

### Patch Changes

- cee1c9d: Update SDK: PlAgDataTable no longer recreates its grid in an endless loop

## 3.4.0

### Minor Changes

- b748238: Hide the multiple sequence alignment entry point for peptide datasets, including the table cell button.

## 3.3.5

### Patch Changes

- 1b8a391: Move to workflow-tengo 6.10.5

## 3.3.4

### Patch Changes

- 6f6264d: update msa version

## 3.3.3

### Patch Changes

- aade6a4: Update SDK and MSA

## 3.3.2

### Patch Changes

- b30eef3: Fix an empty "Sequence column" dropdown for bulk datasets. The probe that decides whether a
  dataset is paired searched the whole result pool for a `pl7.app/vdj/sequence` column with
  `pl7.app/vdj/scClonotypeChain/index: "primary"`. In a project that also contains a single-cell
  block, the probe matched that block's columns and marked every bulk dataset as paired. The
  paired matcher then found no sequence column on the bulk `clonotypeKey` axis, so
  `sequenceOptions` was empty and Run stayed disabled. The `isSingleCell` output was wrong in the
  same projects. The pairing probe and the scFv probe are now scoped to the dataset's clonotype
  axis, in the same way as the matchers that follow them.

## 3.3.1

### Patch Changes

- 0f89145: Prefix cluster labels that carry no recognised record prefix

  A cluster is labelled from its representative record's label, with a leading `C-` (MiXCR) or `P-`
  (peptide) rewritten to `CL-`. An imported set's labels are the scientist's own identifiers —
  `AB-001`, `trastuzumab` — so nothing was rewritten and the cluster appeared under a bare record
  name, reading as a record rather than a cluster.

  Such labels now get `CL-` prepended: `AB-001` becomes `CL-AB-001`. MiXCR and peptide labels are
  unchanged.

  A label already shaped like `CL-01` is prepended too, giving `CL-CL-01`. An imported set's labels
  are arbitrary, so `CL-01` is a record the scientist named that way; leaving it alone would show a
  cluster and a record under one identical string — the confusion this change exists to remove.

- f80609f: Support imported antibody sets on the variantKey axis

  Two tests read the record axis's name where they should have read its domain or its columns.

  **Modality.** Three producers key on `pl7.app/variantKey` and only the run-id in the axis domain
  separates them. A receptor set from import-vdj-data was read as peptide, so with consensus export
  enabled its centroid dataset came out stamped `pl7.app/peptide/extractionRunId` — an antibody set
  re-emitted as peptide, which every downstream reader then believes. The model already got this
  right; the workflow and the model's `modality` output did not.

  **Paired chains.** `isSingleCell` meant "the axis is `pl7.app/vdj/scClonotypeKey`". Imported
  paired sets hold their chains the same way — in the `pl7.app/vdj/scClonotypeChain` column domain
  — but on `pl7.app/variantKey`, so `trimStart` / `trimEnd` applied to the joined `VH====VL` string
  instead of to each chain, cutting into the first chain's head and the last chain's tail only. It
  now asks for a chain-domain column in both the workflow and the model. Cell barcodes and per-cell
  counts are optional attributes rather than what makes data single-cell.

  Clustering itself was never affected — every selected column is joined and clustered as one
  string either way — and trimming defaults to `0`, so this only reached anyone who set a trim.

## 3.3.0

### Minor Changes

- 9b0830f: Add the mandatory block kind and upgrade the SDK

  The block now declares a `kind/` package carrying its identity and its
  init-params contract — the fields a project template supplies to seed a new
  instance. The model consumes them in `init` and projects the same set back out
  via `templateParams`, so export and apply are inverses. The contract covers the
  input dataset, the picked sequence columns, every clustering and centroid
  setting, the per-process memory and CPU limits, and the block labels; the table
  grid state, the two graph states and the alignment model stay out of it, being
  what the user is looking at rather than the recipe a template reproduces.

  The SDK upgrade that comes with it clears `types` from the structurer-owned test
  tsconfig, so the Python parity test pulls the node typings in by reference
  instead.

## 3.2.6

### Patch Changes

- bc725ae: Release software

## 3.2.5

### Patch Changes

- 7ce8605: SDK Update

## 3.2.4

### Patch Changes

- d67bd8d: Export sequence length for the consensus centroid dataset so downstream peptide blocks accept it as input.

## 3.2.3

### Patch Changes

- bfe9840: MILAB-6582: release singleton-reassignment OOM fix. The fix's original changeset (consumed in 82726a6) bumped only `.software`, which the block reaches transitively via `.workflow` (2 hops), so it never cascaded a block version bump — the block stayed at 3.2.2 and the fix went unreleased. This explicit block bump cuts a clean release (3.2.3) that ships the already-published software/workflow fix.

## 3.2.2

### Patch Changes

- 723023b: Adapt clustering to new variant (dms) data
  SDK Update

## 3.2.1

### Patch Changes

- Updated dependencies [681f901]
  - @platforma-open/milaboratories.clonotype-clustering.model@3.2.1
  - @platforma-open/milaboratories.clonotype-clustering.workflow@4.2.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@4.2.1

## 3.2.0

### Minor Changes

- ab47ea4: Cluster centroid confidence and distance are now computed from the abundance-weighted multiple sequence alignment (MSA) profile rather than by Levenshtein comparison against a single centroid string:

  - **Profile distance (1−p)** — `distanceToCentroid` and `clusterRadius` are derived from the kalign MSA: each column contributes a cost of `1 − p_j(residue)` (where `p_j(a)` is the abundance fraction of residue `a` in column `j`, gaps included) for every aligned member. The per-member distance is the sum over chains of these costs, normalized and clamped to `[0, 1]`. This replaces the previous representative-string Levenshtein metric and is measured against the theoretical (consensus) centroid.
  - **Reference centroid (medoid)** — a new `reference_centroid_sequence_0`, `reference_centroid_trim_sequence_0`, and `reference_centroid_trimmed_fullSequence` set of columns expose the real cluster member with minimum total profile distance (the medoid). These are always emitted and kept as a reference.
  - **Longer-sequence normalization** — per-member distance is normalized by `max(L_cons, ℓ_i)` per chain (the consensus non-gap-majority length versus the member's own non-gap length), so longer members are not unfairly penalized.
  - **Missing chains (single-cell)** — a chain dropout is a sequencing artifact rather than biology, so a member lacking a chain is no longer penalized: the missing chain is dropped from both the numerator and the denominator, leaving its absence neutral to the distance. To avoid an incomplete clone being chosen as the reference, the medoid / reference centroid is now selected only among members that carry every chain the cluster actually has (falling back to all members only if none is complete).
  - **Deterministic ordering** — members are sorted by `(−weight, sequence)` before the MSA member cap and the kalign feed, making the kept set, the consensus, the medoid, and the radius stable run-to-run.
  - **Consensus threshold** — the existing `--consensus-threshold` argument (default 0.6) controls when a column emits `X` instead of a majority residue in the computed consensus.

- 137afb4: Add a **Residue Weighting** option to the Centroid settings, controlling how each clonotype counts when voting on the consensus residue at every alignment column (and in the profile distance / Reference Centroid measured against it):

  - **Equal weight** (default) — every clonotype counts once, so the centroid reflects the cluster's sequence set regardless of clonal expansion. Column ties break deterministically (non-gap over gap, then alphabetically).
  - **By abundance** — each clonotype's vote is weighted by its summed abundance, so expanded clones dominate (the previous behaviour).

- ab47ea4: Each cluster now exposes two centroid sequence columns, both always computed (no user selection):

  - **Theoretical Centroid** — a per-chain consensus built by aligning the cluster's distinct members with kalign (multiple sequence alignment) and taking the abundance-weighted per-column majority residue, so it need not match any observed member. Distance-to-centroid and cluster radius are measured against this theoretical centroid.
  - **Reference Centroid** — the medoid: the real member sequence closest to the cluster profile ("closest to centroid"), kept purely as a reference.

  The **Consensus Threshold** setting controls the minimum abundance-weighted fraction a residue must reach in an alignment column for the theoretical centroid to emit it (otherwise "X"). Both centroid columns keep the original sequence spec, so downstream blocks consume them unchanged.

- ab47ea4: A new **Generate centroid dataset** checkbox (off by default) additionally exports a downstream dataset of per-cluster centroid sequences:

  - Each centroid is the abundance-weighted per-column majority residue of the cluster's MSA (plurality consensus, threshold 0), so it contains no `X` and need not match any observed member.
  - The dataset is surfaced as a separately-addressable export, selectable as a downstream input dataset.
  - It carries a linker column connecting the centroid axis to the cluster axis, so a downstream block can follow it to every cluster property the consensus derives from (abundance, radius, distance, theoretical/reference centroids).
  - The block's own input dataset picker excludes this exported centroid dataset, so it cannot be selected as the clustering input of the same block.
  - The feature is computed only when the box is checked, so the extra alignment pass is skipped when it is off.

### Patch Changes

- ab47ea4: The **Generate centroid dataset** feature is now restricted to peptide inputs:

  - The exported centroid dataset is produced only when the input is a peptide dataset (axis `pl7.app/variantKey`); it is skipped for antibody/TCR (VDJ) inputs even if the box was checked.
  - The **Generate centroid dataset** checkbox is hidden unless the input modality is peptide.
  - The exported dataset is keyed on the standard peptide clonotype axis `pl7.app/variantKey` (inheriting the parent dataset's domain, including `pl7.app/peptide/extractionRunId`) and separated from the parent by the clustering content tag already on the cluster axis. Downstream peptide blocks (sequence-properties, antibody-sequence-liabilities, antibody-tcr-lead-selection) therefore detect it as a peptide dataset by axis name with no special-casing — no dedicated centroid axis is introduced.
  - The exported dataset now mirrors a real peptide dataset's shape (a `pl7.app/variantKey` axis plus a `Peptide Id` label column) so downstream blocks treat it identically to a selected dataset.

- Updated dependencies [ceac7b2]
- Updated dependencies [ab47ea4]
- Updated dependencies [ab47ea4]
- Updated dependencies [137afb4]
- Updated dependencies [843b05b]
- Updated dependencies [ab47ea4]
- Updated dependencies [ab47ea4]
- Updated dependencies [137afb4]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@4.2.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@4.2.0
  - @platforma-open/milaboratories.clonotype-clustering.model@3.2.0

## 3.1.3

### Patch Changes

- Updated dependencies [e1e1b32]
  - @platforma-open/milaboratories.clonotype-clustering.model@3.1.2
  - @platforma-open/milaboratories.clonotype-clustering.ui@4.1.2

## 3.1.2

### Patch Changes

- 138e9af: Migrate block onto the structurer (block-tools 2.10.19) — full SDK upgrade: model/ui-vue 1.79.6, workflow-tengo 6.6.1, tengo-builder 4.0.8, test 1.79.10. Adopts the canonical tool-managed layout (oxlint/oxfmt, tsconfig, turbo, block index, managed package.json + catalog).
- Updated dependencies [138e9af]
  - @platforma-open/milaboratories.clonotype-clustering.model@3.1.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@4.1.1
  - @platforma-open/milaboratories.clonotype-clustering.workflow@4.1.1

## 3.1.1

### Patch Changes

- 9688057: Update dependencies and workspace configuration

## 3.1.0

### Minor Changes

- 058d322: Adapt to short peptides
- 0642e10: Adapt to short peptides

### Patch Changes

- Updated dependencies [058d322]
- Updated dependencies [0642e10]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@4.1.0
  - @platforma-open/milaboratories.clonotype-clustering.model@3.1.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@4.1.0

## 3.0.5

### Patch Changes

- ef85b2f: Set clustering block order

## 3.0.4

### Patch Changes

- fdb4061: Update SDK
- Updated dependencies [fdb4061]
- Updated dependencies [f446d40]
  - @platforma-open/milaboratories.clonotype-clustering.model@3.0.2
  - @platforma-open/milaboratories.clonotype-clustering.ui@4.0.3

## 3.0.3

### Patch Changes

- Updated dependencies [7c5abe0]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@4.0.1

## 3.0.2

### Patch Changes

- Updated dependencies [8e4b279]
  - @platforma-open/milaboratories.clonotype-clustering.model@3.0.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@4.0.2

## 3.0.1

### Patch Changes

- 3d96459: Universalize tooltips
- Updated dependencies [3d96459]
  - @platforma-open/milaboratories.clonotype-clustering.ui@4.0.1

## 3.0.0

### Major Changes

- 0be1c80: Support peptides

### Patch Changes

- Updated dependencies [0be1c80]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@4.0.0
  - @platforma-open/milaboratories.clonotype-clustering.model@3.0.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@4.0.0

## 2.7.17

### Patch Changes

- Updated dependencies [80abf64]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.28.0

## 2.7.16

### Patch Changes

- Updated dependencies [20a0069]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.16.2
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.14.3

## 2.7.15

### Patch Changes

- Updated dependencies [225bfce]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.27.1

## 2.7.14

### Patch Changes

- Updated dependencies [49dcfec]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.27.0

## 2.7.13

### Patch Changes

- Updated dependencies [12fbc72]
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.14.2

## 2.7.12

### Patch Changes

- Updated dependencies [0d34b13]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.16.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.14.1

## 2.7.11

### Patch Changes

- Updated dependencies [1789fc2]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.26.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.16.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.14.0

## 2.7.10

### Patch Changes

- Updated dependencies [692ebdf]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.25.4

## 2.7.9

### Patch Changes

- Updated dependencies [de2362d]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.25.3
  - @platforma-open/milaboratories.clonotype-clustering.model@2.15.4
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.13.7

## 2.7.8

### Patch Changes

- Updated dependencies [5242e98]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.25.2
  - @platforma-open/milaboratories.clonotype-clustering.model@2.15.3
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.13.6

## 2.7.7

### Patch Changes

- Updated dependencies [21bb46a]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.15.2
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.13.5
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.25.1

## 2.7.6

### Patch Changes

- Updated dependencies [dd451d1]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.15.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.13.4

## 2.7.5

### Patch Changes

- Updated dependencies [deb333e]
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.13.3

## 2.7.4

### Patch Changes

- Updated dependencies [8811443]
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.13.2

## 2.7.3

### Patch Changes

- Updated dependencies [10c8e0f]
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.13.1

## 2.7.2

### Patch Changes

- 09a440a: Remove sequence trace

## 2.7.1

### Patch Changes

- 0c16288: Adjust trace priority

## 2.7.0

### Minor Changes

- c56955f: Added support for running state and labels

### Patch Changes

- Updated dependencies [c56955f]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.25.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.15.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.13.0

## 2.6.2

### Patch Changes

- 28a4098: fix incorrect table headers
- Updated dependencies [28a4098]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.14.2
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.12.2

## 2.6.1

### Patch Changes

- fdec994: Use BLOSUM Alignment score by default
- Updated dependencies [fdec994]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.14.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.12.1

## 2.6.0

### Minor Changes

- 836e038: Deduplication and migration to latest layout

### Patch Changes

- Updated dependencies [836e038]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.24.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.14.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.12.0

## 2.5.15

### Patch Changes

- Updated dependencies [b6a187e]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.23.0

## 2.5.14

### Patch Changes

- Updated dependencies [9835e4a]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.22.5

## 2.5.13

### Patch Changes

- e652be3: Update SDK

## 2.5.12

### Patch Changes

- Updated dependencies [96aa1ed]
- Updated dependencies [ff8ac39]
- Updated dependencies [938e2f0]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.22.4
  - @platforma-open/milaboratories.clonotype-clustering.model@2.13.6
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.11.8

## 2.5.11

### Patch Changes

- 8af1a18: Block metadata updated.

## 2.5.10

### Patch Changes

- Updated dependencies [ef7d568]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.22.3

## 2.5.9

### Patch Changes

- Updated dependencies [247d501]
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.11.7

## 2.5.8

### Patch Changes

- f228ca1: update SDK

## 2.5.7

### Patch Changes

- Updated dependencies [c2f4dea]
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.11.6

## 2.5.6

### Patch Changes

- @platforma-open/milaboratories.clonotype-clustering.workflow@3.22.2

## 2.5.5

### Patch Changes

- Updated dependencies [8f3a04e]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.22.1

## 2.5.4

### Patch Changes

- Updated dependencies [17b1920]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.22.0

## 2.5.3

### Patch Changes

- 13758de: technical release
- 008f95c: technical release
- b8c8bc3: technical release
- bffa615: technical release
- Updated dependencies [13758de]
- Updated dependencies [008f95c]
- Updated dependencies [b8c8bc3]
- Updated dependencies [bffa615]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.13.5
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.11.5
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.21.6

## 2.5.2

### Patch Changes

- 2065c11: [blocks] no message about unsupported OS
- Updated dependencies [2065c11]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.13.4
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.11.4
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.21.5

## 2.5.1

### Patch Changes

- 666689a: technical release
- Updated dependencies [666689a]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.13.3
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.11.3
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.21.4

## 2.5.0

### Minor Changes

- d1ae791: Update dependencies

## 2.4.17

### Patch Changes

- c0bb670: technical release
- Updated dependencies [c0bb670]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.13.2
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.11.2
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.21.3

## 2.4.16

### Patch Changes

- @platforma-open/milaboratories.clonotype-clustering.workflow@3.21.2

## 2.4.15

### Patch Changes

- c7f0a1c: os limitations

## 2.4.14

### Patch Changes

- Updated dependencies [823ff69]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.13.1
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.21.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.11.1

## 2.4.13

### Patch Changes

- Updated dependencies [45969f6]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.21.0

## 2.4.12

### Patch Changes

- Updated dependencies [c722cfb]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.20.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.13.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.11.0

## 2.4.11

### Patch Changes

- Updated dependencies [d689179]
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.10.5

## 2.4.10

### Patch Changes

- 7092f34: Updated SDK to support polars.
- Updated dependencies [7092f34]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.12.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.10.4
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.19.2

## 2.4.9

### Patch Changes

- Updated dependencies [ba0abb1]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.12.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.10.3

## 2.4.8

### Patch Changes

- Updated dependencies [7c4541c]
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.10.2

## 2.4.7

### Patch Changes

- @platforma-open/milaboratories.clonotype-clustering.workflow@3.19.1

## 2.4.6

### Patch Changes

- Updated dependencies [afa7944]
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.10.1

## 2.4.5

### Patch Changes

- Updated dependencies [6a8a756]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.19.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.11.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.10.0

## 2.4.4

### Patch Changes

- Updated dependencies [cc86997]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.18.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.10.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.9.0

## 2.4.3

### Patch Changes

- Updated dependencies [ac0d0e0]
- Updated dependencies [469d0b6]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.17.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.9.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.8.0

## 2.4.2

### Patch Changes

- Updated dependencies [8bfffe9]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.16.0

## 2.4.1

### Patch Changes

- Updated dependencies [ed6141c]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.15.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.8.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.7.0

## 2.4.0

### Minor Changes

- ab7d0d5: allow prepare venv on Windows

## 2.3.4

### Patch Changes

- Updated dependencies [091bc1c]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.7.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.6.1

## 2.3.3

### Patch Changes

- Updated dependencies [565a46a]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.14.0

## 2.3.2

### Patch Changes

- Updated dependencies [7ebded3]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.13.0

## 2.3.1

### Patch Changes

- Updated dependencies [08fa82f]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.12.0

## 2.3.0

### Minor Changes

- bbf758f: Update workflow-tengo

## 2.2.2

### Patch Changes

- Updated dependencies [1bcfe85]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.11.0

## 2.2.1

### Patch Changes

- 259125b: chore: fix version

## 2.2.0

### Minor Changes

- 9de5d19: chore: revert for MSA

## 2.1.9

### Patch Changes

- Updated dependencies [5ed8b53]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.10.0

## 2.1.8

### Patch Changes

- @platforma-open/milaboratories.clonotype-clustering.workflow@3.9.3

## 2.1.7

### Patch Changes

- Updated dependencies [e4317b5]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.7.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.6.0

## 2.1.6

### Patch Changes

- 15ffee5: SDK Upgrade, excessive CPU usage fix
- Updated dependencies [15ffee5]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.6.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.5.1
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.9.2

## 2.1.5

### Patch Changes

- @platforma-open/milaboratories.clonotype-clustering.workflow@3.9.1

## 2.1.4

### Patch Changes

- Updated dependencies [d536272]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.9.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.6.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.5.0

## 2.1.3

### Patch Changes

- d3cd2c1: SDK and Python Env Upgade
- Updated dependencies [d3cd2c1]
  - @platforma-open/milaboratories.clonotype-clustering.model@2.5.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.4.1
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.8.1

## 2.1.2

### Patch Changes

- Updated dependencies [0e2c545]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.8.0

## 2.1.1

### Patch Changes

- Updated dependencies [d5a09ff]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.7.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.5.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.4.0

## 2.1.0

### Minor Changes

- 33ea3aa: Allow separate input for heavy and light

### Patch Changes

- Updated dependencies [33ea3aa]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.6.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.4.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.3.0

## 2.0.9

### Patch Changes

- Updated dependencies [f7cf11a]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.5.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.3.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.2.0

## 2.0.8

### Patch Changes

- Updated dependencies [3e98e66]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.4.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.1.4

## 2.0.7

### Patch Changes

- Updated dependencies [317ac08]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.4.0

## 2.0.6

### Patch Changes

- Updated dependencies [9647842]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.3.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.1.3

## 2.0.5

### Patch Changes

- Updated dependencies [74545ab]
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.1.2

## 2.0.4

### Patch Changes

- Updated dependencies [f121dfa]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.3.0

## 2.0.3

### Patch Changes

- Updated dependencies [9a8e64d]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.2.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.2.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.1.1

## 2.0.2

### Patch Changes

- Updated dependencies [fb91da8]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.1.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.1.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.1.0

## 2.0.1

### Patch Changes

- Updated dependencies [d1f13ee]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.0.1
  - @platforma-open/milaboratories.clonotype-clustering.model@2.0.1
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.0.1

## 2.0.0

### Major Changes

- 717e08e: Switched to mmseqs2

### Patch Changes

- Updated dependencies [ef2564b]
- Updated dependencies [717e08e]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@3.0.0
  - @platforma-open/milaboratories.clonotype-clustering.model@2.0.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@3.0.0

## 1.2.0

### Minor Changes

- 0eea3f6: Package updates

## 1.1.4

### Patch Changes

- Updated dependencies [d299403]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@2.0.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@2.0.0

## 1.1.3

### Patch Changes

- Updated dependencies [e94a414]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@1.3.0

## 1.1.2

### Patch Changes

- Updated dependencies [ed9c62b]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@1.2.1

## 1.1.1

### Patch Changes

- Updated dependencies [3e1260c]
  - @platforma-open/milaboratories.clonotype-clustering.workflow@1.2.0

## 1.1.0

### Minor Changes

- 6a05554: MVA

### Patch Changes

- Updated dependencies [6a05554]
  - @platforma-open/milaboratories.clonotype-clustering.model@1.1.0
  - @platforma-open/milaboratories.clonotype-clustering.ui@1.1.0
  - @platforma-open/milaboratories.clonotype-clustering.workflow@1.1.0
