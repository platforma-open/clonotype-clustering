import polars as pl
import polars_ds as pds
import argparse
import math
import re
import base64
import hashlib
import kalign

from reassign_singletons import reassign_singletons

# --- Computed-centroid (kalign MSA consensus) constants ---
# Each cluster's distinct member sequences are aligned with kalign (multiple
# sequence alignment); the centroid is the per-column majority residue over that
# MSA. By default each clonotype's summed abundance is applied as a per-row weight
# during the column vote (rather than by replicating sequences, so kalign sees each
# distinct sequence once). With --no-abundance-weighting every clonotype instead
# counts equally (weight 1), so the centroid reflects the cluster's sequence set
# rather than which clones expanded; column ties then break deterministically
# (non-gap over gap, then alphabetically). The same weight vector drives the
# profile-distance/medoid, so centroid and distance-to-centroid stay consistent.
#   MSA_MAX_DISTINCT — cap on distinct sequences per cluster fed to kalign, by alphabet
#                      (see _cap_clonotypes). kalign's memory grows with the square of the
#                      distinct nucleotide sequences and with their length (~1 GB at 1,000
#                      of 60 nt, ~5.6 GB at 1,000 of 300 nt, ~26 GB at 3,000 of 150 nt);
#                      amino acids stay near 0.1 GB at 10,000. Above ~16k distinct
#                      sequences kalign can overflow the stack.
# A column only commits a residue when its winning residue holds at least
# --consensus-threshold of the column's total weight; otherwise the position is
# ambiguous and emits "X". This keeps a 51/49 column from being reported with the
# same confidence as a 70/30 one.
MSA_MAX_DISTINCT = {"aminoacid": 5000, "nucleotide": 1000}

# --alignment-model auto: share of input sequences that must sit at one single length
# before the input counts as a fixed-length library and the ungapped layout is chosen.
# Exact uniformity is deliberately not demanded — a handful of odd lengths is normal —
# but the tolerance is narrow, because it is calibrated against how fast the ungapped
# layout degrades once members genuinely differ in length. On 15-mers at a 0.15
# substitution rate, with a fraction of the members carrying one deletion, the mean edit
# distance from the centroid to the true parent goes:
#
#   off-modal members   0%     12%    25%    38%    50%
#   gapped              0.27   0.29   0.36   0.47   0.46
#   ungapped            0.26   0.44   0.86   1.58   2.72
#
# At 12% off-modal (this constant) ungapped costs ~0.15 of an edit on average, which is
# the "a little spread is fine" range. By 25% it has more than doubled the error.
AUTO_UNIFORM_LENGTH_SHARE = 0.9

parser = argparse.ArgumentParser(description='Process clustering results and compute summaries')
parser.add_argument('--trim-start', type=int, default=0, help='Number of amino acids to remove from start')
parser.add_argument('--trim-end', type=int, default=0, help='Number of amino acids to remove from end')
parser.add_argument('--per-chain-trim', action='store_true', help='Apply trimming to each chain before computing distances and summaries')
parser.add_argument('--min-seq-id', type=float, default=1.0, help='Minimum sequence identity threshold (0-1) used by mmseqs2. Used for singleton reassignment post-processing.')
parser.add_argument('--high-precision', action='store_true', help='Enable high-precision post-processing (singleton reassignment). Should match the high-precision mmseqs2 mode.')
parser.add_argument('--consensus-threshold', type=float, default=0.6,
                    help='Minimum fraction (0-1) of a MSA column\'s total abundance weight '
                         'the winning residue must hold for the theoretical (consensus) centroid '
                         'to commit that residue; below it the position is ambiguous and emits "X". '
                         'Default 0.6.')
parser.add_argument('--gap-threshold', type=float, default=0.5,
                    help='Fraction (0-1) of an MSA column\'s total abundance weight that gaps '
                         'must EXCEED for the position to count as absent from the cluster: the '
                         'column then yields "-" instead of a residue. Mirrors HMMER hmmbuild '
                         '--symfrac stated in gap terms (gap-threshold = 1 - symfrac), same 0.5 '
                         'default. At 1.0 every column holding a residue is kept; at 0.0 any '
                         'column containing a gap is absent. Separate from --consensus-threshold, '
                         'which decides WHICH residue a present position carries. Default 0.5.')
parser.add_argument('--keep-gaps', action='store_true',
                    help='Keep the "-" symbols in the centroid sequences, so they stay in '
                         'alignment coordinates (one symbol per MSA column) like EMBOSS cons '
                         'or Jalview. Off by default: gaps are stripped, which is required for '
                         'the exported peptide dataset, since "-" is not a valid residue for '
                         'downstream sequence consumers.')
parser.add_argument('--alignment-model', choices=['auto', 'gapped', 'ungapped'],
                    default='gapped',
                    help='How a cluster\'s members are laid out in columns before the vote. '
                         '"gapped" (default) runs a kalign MSA, which may insert internal gaps '
                         'and widen the layout beyond the input length. "ungapped" forbids '
                         'internal gaps and allows only terminal offsets, the model FaSTPACE '
                         'uses for peptides and MEME for motifs; on a fixed-length library every '
                         'offset is 0, so the centroid keeps the input length exactly and is the '
                         'optimal median string under Hamming distance. "auto" picks ungapped '
                         'only for a --peptide-input whose lengths are dominated by one value '
                         '(see _resolve_alignment_model), gapped otherwise.')
parser.add_argument('--peptide-input', action='store_true',
                    help='The clustered sequences are a peptide library rather than a VDJ '
                         'repertoire. Only consulted by --alignment-model auto: VDJ junctions '
                         'carry real indels, so they always resolve to the gapped model.')
parser.add_argument('--emit-plurality-centroid', action='store_true',
                    help='Also emit plurality-centroid.tsv: per-cluster abundance-weighted per-column '
                         'majority residue (consensus at threshold 0.0, so no "X").')
parser.add_argument('--emit-cluster-profile', action='store_true',
                    help='Also emit cluster-profile.tsv: per-column sequence-logo heights in bits '
                         'from the tally the centroid vote already computes, one row per (cluster, '
                         'chain, position, residue).')
parser.add_argument('--sequence-alphabet', choices=['aminoacid', 'nucleotide'], default='aminoacid',
                    help='Alphabet of the clustered sequences; sets the alignment cap '
                         '(MSA_MAX_DISTINCT) and the letters the logo in cluster-profile.tsv '
                         'counts, with its maximum (log2 20 or log2 4 bits). Default aminoacid.')
parser.add_argument('--no-abundance-weighting', action='store_true',
                    help='Ignore clonotype abundance when building the centroid (and the profile '
                         'distance/medoid measured against it): every clonotype counts equally '
                         '(weight 1) instead of by its summed abundance. Column ties then break '
                         'deterministically (non-gap over gap, then alphabetically). '
                         'Default off (abundance-weighted).')
args = parser.parse_args()

trim_start = args.trim_start
trim_end = args.trim_end
per_chain_trim = args.per_chain_trim
min_seq_id = args.min_seq_id
consensus_threshold = args.consensus_threshold
gap_threshold = args.gap_threshold
remove_gaps = not args.keep_gaps
# Requested model; "auto" is resolved once the clone table is loaded and the clustered
# chains are known (see _resolve_alignment_model at the call site).
requested_alignment_model = args.alignment_model
peptide_input = args.peptide_input
emit_plurality = args.emit_plurality_centroid
emit_profile = args.emit_cluster_profile
# Letters the logo's information content counts (see derive_profile); its maximum is
# log2 of their number.
PROFILE_LETTERS = {"aminoacid": frozenset("ACDEFGHIKLMNPQRSTVWY"), "nucleotide": frozenset("ACGT")}
profile_letters = PROFILE_LETTERS[args.sequence_alphabet]
profile_max_bits = math.log2(len(profile_letters))
msa_max_distinct = MSA_MAX_DISTINCT[args.sequence_alphabet]
no_abundance_weighting = args.no_abundance_weighting

clustersTsv = "clusters.tsv"
cloneTableTsv = "cloneTable.tsv"
dedupMappingTsv = "dedup_mapping.tsv"
clusterToSeqTsv = "cluster-to-seq.tsv"
cloneToClusterTsv = "clone-to-cluster.tsv"
abundancesTsv = "abundances.tsv"
abundancesPerClusterTsv = "abundances-per-cluster.tsv"
clusterRadiusTsv = "cluster-radius.tsv"
clusterProfileTsv = "cluster-profile.tsv"
trimmedSequencesTsv = "trimmed-sequences.tsv"

# sampleId, clonotypeKey, clonotypeKeyLabel,sequence_..., 
# ...VGene, JGene
cloneTable = pl.read_csv(cloneTableTsv, separator="\t")

# Get all sequence columns if we have them
sequence_cols = [col for col in cloneTable.columns 
                 if col.startswith('sequence_')]

# Create trimmed versions of sequence columns if needed
def make_trimmed_expr(col_name: str) -> pl.Expr:
    expr = pl.col(col_name).fill_null("")
    if trim_start > 0:
        expr = expr.str.slice(trim_start)
    if trim_end > 0:
        # compute remaining length after end-trim; ensure non-negative
        rem_len = pl.when(expr.str.len_chars() > trim_end).then(
            (expr.str.len_chars() - pl.lit(trim_end))
        ).otherwise(pl.lit(0))
        expr = expr.str.slice(0, rem_len)
    return expr

trimmed_cols = []
if sequence_cols and (trim_start > 0 or trim_end > 0):
    # Generate trimmed columns for each sequence column
    with_exprs = []
    for c in sequence_cols:
        tcol = f"trim_{c}"
        trimmed_cols.append(tcol)
        with_exprs.append(make_trimmed_expr(c).alias(tcol))
    cloneTable = cloneTable.with_columns(with_exprs)
else:
    trimmed_cols = [f"trim_{c}" for c in sequence_cols]
    # If no trimming, just mirror originals for downstream uniformity
    with_exprs = [pl.col(c).fill_null("").alias(f"trim_{c}") for c in sequence_cols]
    if with_exprs:
        cloneTable = cloneTable.with_columns(with_exprs)

# Create a 'fullSequence' column by concatenating sequence_cols if they exist
if not sequence_cols:
    print("Warning: No sequence columns (e.g., 'sequence_0') found. Sequence-based distance calculation might fail or be incorrect.")
else:
    sorted_sequence_cols = sorted(sequence_cols)
    sorted_trimmed_cols = sorted(trimmed_cols)
    # Build original concatenation
    cloneTable = cloneTable.with_columns(
        pl.concat_str([pl.col(c).fill_null("") for c in sorted_sequence_cols], separator="====").alias('fullSequence')
    )
    # Build trimmed concatenation (per-chain trimming already applied into trim_* columns)
    cloneTable = cloneTable.with_columns(
        pl.concat_str([pl.col(c).fill_null("") for c in sorted_trimmed_cols], separator="====").alias('trimmed_fullSequence')
    )

# Transform clonotypeKeyLabel from "C-XXXXXX" (clonotype, MiXCR-side) or "P-XXXXXX"
# (peptide, peptide-extraction-side) into "CL-XXXXXX" (the cluster label).
# The computed centroid's own "Peptide Id" is NOT derived here — it is a hash of the
# consensus sequence itself, computed once the plurality centroid is known (see the
# peptideLabel derivation on plurality_df below).
# Labels with no recognised prefix — an imported set's labels are the scientist's own
# identifiers, e.g. "AB-001" — get "CL-" prepended rather than rewritten. Without it the cluster
# is shown under a bare record name and reads as a record rather than a cluster. Prepending
# keeps the representative's identity visible, which a generated index would lose, and needs no
# ordering decision, which a generated index would (see the determinism note in the MSA feed
# order below: anything derived per cluster has to be stable run-to-run).
cloneTable = cloneTable.with_columns(
    pl.when(pl.col('clonotypeKeyLabel').str.contains(r'^[CP]-'))
    .then(pl.col('clonotypeKeyLabel').str.replace(r'^[CP]-', 'CL-'))
    .otherwise(pl.concat_str([pl.lit('CL-'), pl.col('clonotypeKeyLabel')]))
    .alias('clusterLabel'),
)

# clusterId, clonotypeKey (both are representative keys from de-duplicated FASTA)
clusters = pl.read_csv(clustersTsv, separator="\t", has_header=False,
                       new_columns=["clusterId", "clonotypeKey"])

# Remove the "s-" prefix from clusterId and clonotypeKey. This prefix is added
# during FASTA preparation for mmseqs and needs to be removed to match keys
# in other tables like cloneTable.
clusters = clusters.with_columns(
    pl.col("clusterId").str.strip_prefix("s-"),
    pl.col("clonotypeKey").str.strip_prefix("s-")
)


# --- Reassign singleton representatives to nearby non-singleton clusters ---
if not args.high_precision:
    print("Singleton reassignment: skipped (high-precision mode is off)")
elif min_seq_id >= 1.0:
    print("Singleton reassignment: skipped (min-seq-id=1.0, exact matching only)")
else:
    clusters = reassign_singletons(clusters, cloneTable, min_seq_id)

# --- Expand de-duplicated clusters back to all original clonotypeKeys ---
# The FASTA contained only unique sequences (one representative per group of
# identical sequences). MMseqs2 clustered those representatives. Now we expand
# each representative back to all original clonotypeKeys that share its sequence.
dedup_mapping = pl.read_csv(dedupMappingTsv, separator="\t")
# dedup_mapping has columns: representativeKey, clonotypeKey

num_representatives = clusters.select(pl.col("clonotypeKey").n_unique()).item()
clusters = clusters.rename({"clonotypeKey": "representativeKey"}).join(
    dedup_mapping,
    on="representativeKey",
    how="inner"
).drop("representativeKey")
print(f"Expanded clusters: {num_representatives} representatives -> {clusters.height} total clonotype-cluster assignments")

# --- Calculate cluster sizes directly in the clusters dataframe ---
clusters = clusters.with_columns(
    pl.col('clonotypeKey').count().over('clusterId').alias('size')
)

# Merge clusters with cloneTable to get clusterLabel for the centroid
# This 'clusterLabel' is the transformed "CL-XXXX" label of the centroid.
labelsTable_for_join = cloneTable.select(
    pl.col('clonotypeKey').alias('clusterId'), # Alias to 'clusterId' to match the left table's key name
    'clusterLabel', # The "CL-XXXX" label associated with this key in cloneTable
).unique(subset=['clusterId'], keep='first') # Unique on the new 'clusterId' column

clusters = clusters.join(
    labelsTable_for_join,
    on='clusterId', # Join on 'clusterId', present in both DataFrames with the same meaning
    how='left'
)

# --- Compute per-clonotype abundance weight ---
# Weight = abundance summed over sampleId per clonotypeKey. If there is no
# abundance column, or --no-abundance-weighting is set, every clonotype gets
# weight 1 so it contributes equally to the centroid/medoid.
if "abundance" in cloneTable.columns and not no_abundance_weighting:
    clonotype_weights = (
        cloneTable
        .group_by("clonotypeKey")
        .agg(pl.sum("abundance").cast(pl.Float64).alias("weight"))
        .with_columns(
            # Guard against null / non-positive total abundance -> fall back to 1.0
            pl.when(pl.col("weight").is_null() | (pl.col("weight") <= 0))
              .then(pl.lit(1.0, dtype=pl.Float64))
              .otherwise(pl.col("weight"))
              .alias("weight")
        )
    )
else:
    clonotype_weights = (
        cloneTable
        .select("clonotypeKey")
        .unique("clonotypeKey", keep="first")
        .with_columns(pl.lit(1.0, dtype=pl.Float64).alias("weight"))
    )

# --- Per-clonotype abundance for the MSA cap ---
# Abundance summed over sampleId per clonotypeKey, whatever the weighting setting: the cap
# keeps the most abundant clonotypes (see _cap_clonotypes).
clonotype_abundances = (
    cloneTable
    .group_by("clonotypeKey")
    .agg(pl.sum("abundance").alias("abundance"))
)


# kalign only understands biological-sequence letters. A stray non-letter — a stop
# codon "*", an underscore, a space (the one that actually bit us before) — either makes
# kalign choke or, worse, gets silently rewritten in its aligned output. The silent case
# corrupts the profile distance: _msa_profile_distances keys each member by its
# gap-stripped aligned row, and the caller looks that up with the original sequence, so
# any byte kalign changes makes the lookup miss and the member is charged full distance
# (and excluded from the medoid). To keep the round-trip exact, every non-letter is mapped
# to "X" (unknown residue) up front and that sanitized form is used as the canonical key
# everywhere — kalign feed, dedup key, and distance lookup. Length-preserving (1 char ->
# 1 char), so member lengths are unaffected. Letters are uppercased, so a and A are one
# residue in the dedup, the vote and the logo. A no-op on clean input.
_NON_ALPHA_RE = re.compile(r"[^A-Za-z]")


def _sanitize_seq(seq: str) -> str:
    """Replace any non-letter character with 'X' so kalign never sees stray bytes, then uppercase."""
    return _NON_ALPHA_RE.sub("X", seq).upper()


def _is_absent_column(tally: dict[str, float], gap_threshold: float) -> bool:
    """Does this MSA column represent a position most cluster members do not have?

    Mirrors HMMER's `hmmbuild --symfrac` (default 0.5): a column is a consensus
    position when the abundance-weighted residue fraction clears the bar, and an
    insertion — i.e. not a consensus position — otherwise. `gap_threshold` states the
    same bar in gap terms (gap_threshold = 1 - symfrac), so the position is absent
    when the weighted gap fraction EXCEEDS it.

    The comparison is strict, which is what makes both endpoints meaningful and
    matches HMMER at each of them:
      1.0 — absent needs > 100% gaps, so every column holding a residue is a
            consensus position (HMMER --symfrac 0.0).
      0.5 — the default. A half-gap column is still a consensus position, the same
            way the previous rule let a residue win a tie against the gap.
      0.0 — any column containing a gap at all is absent (HMMER --symfrac 1.0).
    A non-strict comparison would instead make 0.0 mark EVERY column absent, gap-free
    ones included, and empty the centroid outright.

    This replaces the earlier "gap wins the weighted argmax" rule, which was not a
    threshold at all: on a diverse column where every residue appears once, two gaps
    out of six already outvoted each residue, so a position present in 67% of members
    was discarded. Terminal gaps count the same as internal ones — HMMER excludes
    fragment-end gaps, but that only suits alignments of a shared domain; on clusters
    whose members barely overlap it marks every column a consensus position.
    """
    total = sum(tally.values())
    if total <= 0:
        return True
    return tally.get("-", 0.0) / total > gap_threshold


def _msa_consensus(aligned: list[str], weights: list[float], threshold: float,
                   gap_threshold: float, remove_gaps: bool) -> str:
    """Abundance-weighted column consensus over a kalign MSA, one symbol per column.

    `aligned` are equal-length gap-padded rows from kalign; `weights[i]` is the
    abundance weight of row i. Every column yields exactly one symbol, so the result
    lives in alignment coordinates and its length is the alignment width — the same
    contract as EMBOSS `cons`, Jalview's consensus row and MiXCR's contigs. Columns
    are never silently dropped.

    Three outcomes per column, deliberately distinguishable:
      "-"  the position is absent from most members (see _is_absent_column).
      "X"  the position exists but no residue reaches `threshold`, so which residue
           it carries is ambiguous.
      else the winning residue.

    `threshold` is measured against the NON-GAP weight only. The gaps already had
    their say in deciding whether the position exists; charging them again here would
    count the same evidence twice and flood a gappy-but-real column with "X".

    `remove_gaps` strips the "-" symbols as an explicit last step. It changes only the
    rendering of this string — never which columns are consensus positions — so the
    profile distance and L_cons (see _msa_profile_distances) are unaffected by it.
    """
    out = []
    for col in range(len(aligned[0])):
        tally: dict[str, float] = {}
        for row, w in zip(aligned, weights):
            c = row[col]
            tally[c] = tally.get(c, 0.0) + w
        if _is_absent_column(tally, gap_threshold):
            out.append("-")
            continue
        non_gap = {a: w for a, w in tally.items() if a != "-"}
        if not non_gap:
            out.append("-")
            continue
        # Greatest non-gap weight; on ties prefer the smaller letter (deterministic).
        best = max(non_gap.items(), key=lambda kv: (kv[1], -ord(kv[0])))
        non_gap_total = sum(non_gap.values())
        # Commit the residue only when it clears the threshold, else mark ambiguous.
        out.append(best[0] if best[1] / non_gap_total >= threshold else "X")
    consensus = "".join(out)
    return consensus.replace("-", "") if remove_gaps else consensus


def _ungapped_layout(seqs: list[str], weights: list[float]) -> list[str]:
    """Column layout with NO internal gaps — only terminal offsets (FaSTPACE's model).

    FaSTPACE, the current tool for peptide alignment and consensus extraction, performs
    "ungapped global alignments between all pairs of sequences (external gaps are
    permitted, but no gaps are added within either peptide)", on the grounds that
    variable-length gaps cost exponential time and "would likely introduce more noise".
    MEME likewise models fixed-length ungapped motifs and defers gapped motifs to a
    separate tool. For a fixed-length peptide library that is the right model: position
    i means position i, and a gapped MSA only invents shifts the chemistry does not have.

    Two cases:

    - All members the same length (a genuine fixed-length library): every offset is 0 and
      the layout is the members stacked as-is. This is not a heuristic — for equal-length
      strings under Hamming distance the per-column mode of that stack is EXACTLY the
      optimal length-L median string, because the distance sum decomposes per position
      and so the minimisation decomposes into an independent per-column argmax. Searching
      windows or substrings cannot beat it.

    - Lengths differ (mmseqs can cluster different lengths together at coverage < 1, and
      upstream need not be perfectly uniform): place each member at the terminal offset
      that best matches the profile built from the members placed before it, greedily, in
      the caller's already-deterministic order (descending weight, then lexicographic).
      Total width is capped at the longest member, so an ungapped layout can never widen
      the way a gapped MSA does. Scoring is weighted identity, matching the column vote;
      a substitution-matrix score would be the refinement here.
    """
    width = max(len(s) for s in seqs)
    if min(len(s) for s in seqs) == width:
        return list(seqs)  # equal length: offset 0 for all, exact

    # counts[col][residue] -> accumulated weight of the members placed so far
    counts: list[dict[str, float]] = [{} for _ in range(width)]
    placed: list[str] = []
    for seq, weight in zip(seqs, weights):
        span = width - len(seq)
        best_offset = 0
        best_score = None
        for offset in range(span + 1):
            score = sum(
                counts[offset + i].get(residue, 0.0) for i, residue in enumerate(seq)
            )
            # Strict >, so ties keep the smallest offset and the layout stays deterministic.
            if best_score is None or score > best_score:
                best_score, best_offset = score, offset
        row = "-" * best_offset + seq + "-" * (span - best_offset)
        placed.append(row)
        for i, residue in enumerate(seq):
            column = counts[best_offset + i]
            column[residue] = column.get(residue, 0.0) + weight
    return placed


def _modal_length_share(values: pl.Series) -> tuple[float, int, int]:
    """(share of sequences at the single most common length, that length, n measured).

    Empty strings are excluded: a member missing this chain says nothing about the
    library's length design. Returns (0.0, 0, 0) when nothing is left to measure.
    """
    lengths = (
        values.fill_null("").str.len_chars()
        .to_frame("length").filter(pl.col("length") > 0)
    )
    n = lengths.height
    if n == 0:
        return (0.0, 0, 0)
    histogram = lengths.group_by("length").len().sort(["len", "length"],
                                                     descending=[True, False])
    modal_length = int(histogram.item(0, "length"))
    modal_count = int(histogram.item(0, "len"))
    return (modal_count / n, modal_length, n)


def _choose_alignment_model(modal_shares: list[float], peptide_input: bool) -> str:
    """The whole auto rule, as a pure function of measured evidence.

    "ungapped" is only correct when the input CANNOT contain indels, and that is a fact
    about how the library was made, not something a cluster's residues can be asked. Two
    conditions stand in for it, both cheap:

    1. The input is a peptide library (`peptide_input`). VDJ repertoires have real
       junctional indels, so a gapped MSA is the right model there regardless of how the
       lengths happen to fall.
    2. Every clustered chain's length distribution is dominated by ONE length, at or above
       AUTO_UNIFORM_LENGTH_SHARE. Exact uniformity is not required — see the constant. All
       chains must qualify: peptide input is single-chain in practice, but a chain with
       mixed lengths is exactly where an unwarranted ungapped layout does damage.

    Anything else is "gapped", including a peptide input with no measurable length
    (`modal_shares` empty). Deliberately NOT used as evidence: how far the gapped MSA
    widened past the input length. That is the one signal that looks like it separates
    "kalign inserted gaps because there are real indels" from "kalign inserted gaps
    because of substitution noise", and measurement shows it does not — the artefact
    scales with cluster size, so substitution-only clusters (zero indels) widen by up to
    +11 columns at 128 members while genuinely offset clusters can widen by as little as
    +0..+2. The ranges overlap, absolutely and relative to the sequence length alike.
    """
    if not peptide_input or not modal_shares:
        return "gapped"
    return "ungapped" if min(modal_shares) >= AUTO_UNIFORM_LENGTH_SHARE else "gapped"


def _resolve_alignment_model(clone_table: pl.DataFrame, trim_cols: list[str],
                             requested: str, peptide_input: bool) -> str:
    """Turn --alignment-model auto into a concrete "gapped" / "ungapped", with a log.

    Gathers the evidence _choose_alignment_model needs — one vectorized length pass per
    chain over a table already in memory — and prints what was measured, so the resolved
    model can be checked against the input rather than taken on faith.
    """
    if requested != "auto":
        return requested
    if not peptide_input:
        print("  alignment model: auto -> gapped (input is not a peptide library)")
        return "gapped"
    modal_shares = []
    for col in trim_cols:
        share, modal_length, n = _modal_length_share(clone_table[col])
        if n == 0:
            print(f"  alignment model: no measurable length in {col}")
            continue
        print(f"  alignment model: {col} — {share:.1%} of {n} sequences are "
              f"{modal_length} aa")
        modal_shares.append(share)
    resolved = _choose_alignment_model(modal_shares, peptide_input)
    if not modal_shares:
        print("  alignment model: auto -> gapped (no measurable peptide length)")
    elif resolved == "ungapped":
        print(f"  alignment model: auto -> ungapped (peptide library, one length holds "
              f"{min(modal_shares):.1%} >= {AUTO_UNIFORM_LENGTH_SHARE:.0%} on every chain)")
    else:
        print(f"  alignment model: auto -> gapped (peptide lengths too spread out, modal "
              f"length holds only {min(modal_shares):.1%} < "
              f"{AUTO_UNIFORM_LENGTH_SHARE:.0%})")
    return resolved


def _align_chain(values: list[str], weights: list[float], alignment_model: str = "gapped"):
    """Build one cluster's per-chain kalign MSA ONCE; everything else derives from it.

    The alignment is a pure function of the (deduplicated, ordered) sequence
    set — the abundance weights only matter to the column vote downstream, not to the
    alignment. So this runs kalign a single time and the consensus (theoretical
    centroid), the plurality consensus (threshold 0) and the profile distances/medoid
    all read the SAME result, instead of re-aligning the same sequences 2-4× (the
    redundancy was worst in single-cell, one extra pass per chain). See derive_consensus
    / derive_distances.

    - Drops empty sequences (a member missing this chain contributes nothing here).
    - Deduplicates identical sequences, summing their abundance weights, so kalign
      aligns each distinct sequence once and the weight still drives the column vote.
    - Sanitizes (see _sanitize_seq) before keying so stray non-letters never reach kalign.
    The caller applies the alignment cap to the clonotypes before calling (see _cap_clonotypes).

    Returns a (mode, payload) bundle:
      - ("empty", None)               — 0 non-empty members.
      - ("single", seq)               — exactly one distinct member (kalign needs >= 2).
      - ("msa", (aligned, weights))   — gap-padded rows + their member weights.
    """
    # Collapse identical sequences, summing weights (one row per distinct sequence).
    weight_by_seq: dict[str, float] = {}
    for v, w in zip(values, weights):
        if v:
            s = _sanitize_seq(v)
            weight_by_seq[s] = weight_by_seq.get(s, 0.0) + w
    if not weight_by_seq:
        return ("empty", None)

    # Deterministic feed order for kalign (§4): descending weight, then lexicographic
    # on the sequence. This fixes the MSA — and hence the centroid, the medoid and the
    # clusterId labels derived from them — run-to-run, removing the CID-conflict risk.
    pairs = sorted(weight_by_seq.items(), key=lambda p: (-p[1], p[0]))

    if len(pairs) == 1:
        return ("single", pairs[0][0])

    seqs = [s for s, _ in pairs]
    member_weights = [w for _, w in pairs]
    if alignment_model == "ungapped":
        return ("msa", (_ungapped_layout(seqs, member_weights), member_weights))
    aligned = kalign.align(seqs, seq_type="auto")
    return ("msa", (aligned, member_weights))


def derive_consensus(bundle, threshold: float, gap_threshold: float,
                     remove_gaps: bool) -> str:
    """Abundance-weighted column consensus from an _align_chain bundle.

    0 members -> ""; a single distinct member -> that sequence unchanged (it has no
    gaps, so `remove_gaps` is moot); otherwise the weighted consensus over the shared
    MSA (see _msa_consensus). At threshold 0.0 the "X" branch is unreachable, giving
    the X-free plurality centroid — "-" can still appear when `remove_gaps` is off,
    since absence is decided by `gap_threshold`, not by `threshold`.
    """
    mode, payload = bundle
    if mode == "empty":
        return ""
    if mode == "single":
        return payload
    aligned, member_weights = payload
    return _msa_consensus(aligned, member_weights, threshold, gap_threshold, remove_gaps)


def _cap_clonotypes(row: dict, seq_cols: list[str], cluster_id: str,
                    max_distinct: int) -> list[int] | None:
    """Indices of the clonotypes fed to the alignment; None when the cluster is under the cap.

    kalign's cost is in distinct sequences, so the cap counts distinct combinations of the
    untrimmed sequences (one per chain). Trimming can only merge sequences, so this also
    bounds the trimmed alignments. The `max_distinct` combinations with the highest summed
    abundance, whatever the weighting, are kept with every clonotype that carries one, so
    every chain is aligned on the same clonotypes. Ties go by summed weight, then sequence.
    """
    keys = row["__keys"]
    # Fewer clonotypes than the cap: nothing to drop.
    if len(keys) <= max_distinct:
        return None
    abunds, wts = row["__abundances"], row["__weights"]
    # One string per clonotype: its untrimmed sequences, all chains joined.
    joined = ["====".join(row[f"__vals_{sc}"][i] for sc in sorted(seq_cols)) for i in range(len(keys))]
    # Summed abundance and weight per distinct combination.
    abund_by_seq: dict[str, float] = {}
    wt_by_seq: dict[str, float] = {}
    for i, s in enumerate(joined):
        abund_by_seq[s] = abund_by_seq.get(s, 0.0) + abunds[i]
        wt_by_seq[s] = wt_by_seq.get(s, 0.0) + wts[i]
    if len(abund_by_seq) <= max_distinct:
        return None
    # Most abundant first; ties by weight, then by sequence.
    ranked = sorted(abund_by_seq, key=lambda s: (-abund_by_seq[s], -wt_by_seq[s], s))
    kept_seqs = set(ranked[:max_distinct])
    # Every clonotype that carries a kept combination, in input order.
    kept = [i for i, s in enumerate(joined) if s in kept_seqs]
    print(f"  cluster {cluster_id}: capped to the {max_distinct} most abundant of "
          f"{len(abund_by_seq)} distinct sequences, {len(kept)} of {len(keys)} clonotypes kept")
    return kept


def _take(values: list, idx: list[int] | None) -> list:
    """The values at `idx`; all of them when `idx` is None (cluster under the cap)."""
    return values if idx is None else [values[i] for i in idx]


# Lowest information content of a logo position. Graph Maker's Normalize divides each
# letter by its position's total, and a total of 0 draws the letters unscaled.
PROFILE_MIN_BITS = 1e-6


def derive_profile(bundle, letters: frozenset, max_bits: float, gap_threshold: float,
                   remove_gaps: bool) -> list[tuple[int, str, float]]:
    """Per-position sequence-logo heights, in bits, from an _align_chain bundle.

    The same column tally the consensus vote runs on (see _msa_consensus). One entry per
    (position, residue) actually observed:

        (position, residue, bits)

    `position` is 1-based in centroid coordinates: with `remove_gaps`, the columns the
    consensus drops (see _is_absent_column) are left out and the rest renumbered, so
    position k is letter k of the centroid. A position's information content is
    `max_bits` (uniform background) minus the Shannon entropy of its `letters`, floored at
    PROFILE_MIN_BITS. The gap "-" and letters outside `letters` (N, X, ...) are left out of
    the entropy. Each residue, the gap included, gets its share of the column's vote weight
    times that, so normalizing a position gives the vote shares, gaps included.

    0 members -> no rows. A single distinct member -> that sequence at `max_bits`, letters
    outside `letters` at PROFILE_MIN_BITS.
    """
    mode, payload = bundle
    if mode == "empty":
        return []
    if mode == "single":
        # One member: alphabet letters at full height, N/X at the floor.
        return [(i + 1, c, max_bits if c in letters else PROFILE_MIN_BITS)
                for i, c in enumerate(payload)]
    aligned, member_weights = payload
    rows: list[tuple[int, str, float]] = []
    position = 0
    for col in range(len(aligned[0])):
        # Summed member weight per character in this column ("-" = gap).
        tally: dict[str, float] = {}
        for row, w in zip(aligned, member_weights):
            c = row[col]
            tally[c] = tally.get(c, 0.0) + w
        total = sum(tally.values())
        residue_total = total - tally.get("-", 0.0)
        # The consensus writes "-" for this column; remove_gaps strips it from the centroid.
        if remove_gaps and (residue_total <= 0 or _is_absent_column(tally, gap_threshold)):
            continue
        # Position in centroid coordinates.
        position += 1
        # Only gaps: nothing to draw.
        if residue_total <= 0:
            continue
        # Entropy over the alphabet's letters only; "-", N and X are left out.
        known = [w for c, w in tally.items() if c in letters and w > 0]
        known_total = sum(known)
        entropy = (-sum(w / known_total * math.log2(w / known_total) for w in known)
                   if known_total > 0 else max_bits)
        # Stack height: max_bits when one letter, 0 when all equally common; never below the floor.
        info = max(PROFILE_MIN_BITS, max_bits - entropy)
        # Each character, "-" and N/X included, gets its share of the column times the height.
        # Deterministic row order: descending weight, then by residue.
        for residue, w in sorted(tally.items(), key=lambda kv: (-kv[1], kv[0])):
            rows.append((position, residue, w / total * info))
    return rows


def _msa_profile_distances(aligned: list[str], weights: list[float],
                           gap_threshold: float) -> tuple[dict[str, float], int]:
    """Positional profile distance of each aligned row to the column profile (§3).

    `aligned` are equal-length gap-padded rows from kalign; `weights[i]` is the
    abundance weight of row i. For each column j build the abundance-weighted
    fraction p_j(a) = w_j(a) / W over residues a (the gap "-" is treated as a
    residue, so Σ_a p_j(a) = 1). The cost of a residue in a column is 1 - p_j(a),
    applied on EVERY column (gap columns included), so a row's distance is

        D = Σ_j ( 1 - p_j( row[j] ) ).

    Returns (D_by_seq, L_cons) where D_by_seq maps each aligned row's sequence
    string (with gaps stripped, i.e. the original member sequence) to its profile
    distance D, and L_cons is the number of non-gap-majority consensus columns
    (the column count that contributes to the centroid; used for normalization).
    """
    n_cols = len(aligned[0])
    W = sum(weights)
    # Per-column fractions p_j(a) and the gap-majority flag (mirrors _msa_consensus).
    col_fracs: list[dict[str, float]] = []
    l_cons = 0
    for col in range(n_cols):
        tally: dict[str, float] = {}
        for row, w in zip(aligned, weights):
            c = row[col]
            tally[c] = tally.get(c, 0.0) + w
        col_fracs.append({a: (wa / W if W > 0 else 0.0) for a, wa in tally.items()})
        # Same absence rule as the consensus, so centroid and distance stay consistent.
        if not _is_absent_column(tally, gap_threshold):
            l_cons += 1  # consensus position: part of the centroid length

    # Each member's distance is the sum over columns of 1 - p_j(its residue).
    d_by_seq: dict[str, float] = {}
    for row in aligned:
        d = 0.0
        for col in range(n_cols):
            d += 1.0 - col_fracs[col].get(row[col], 0.0)
        d_by_seq[row.replace("-", "")] = d
    return d_by_seq, l_cons


def derive_distances(bundle, gap_threshold: float) -> tuple[dict[str, float], int]:
    """Per-distinct-member profile distance (§3) from an _align_chain bundle.

    Because it reads the SAME alignment as derive_consensus, the distance is computed
    over exactly the alignment that underlies the centroid — no second kalign pass.
    Returns (D_by_seq, L_cons):
      - D_by_seq maps each distinct (gap-stripped, sanitized) member sequence to its
        profile distance D^(s) for this chain. The caller looks up with the same
        sanitized form.
      - L_cons is the number of consensus positions for this chain, decided by the same
        `gap_threshold` the centroid uses (see _is_absent_column). It is independent of
        the `remove_gaps` rendering flag.
    A sequence carried only by clonotypes the cap dropped is not in D_by_seq; the caller
    charges it full length.

    Edge cases: 0 non-empty members -> ({}, 0); a single distinct member -> distance 0
    against itself, L_cons = its length.
    """
    mode, payload = bundle
    if mode == "empty":
        return {}, 0
    if mode == "single":
        seq = payload
        return {seq: 0.0}, len(seq)
    aligned, member_weights = payload
    return _msa_profile_distances(aligned, member_weights, gap_threshold)


def compute_centroid_and_distance(clusters_df: pl.DataFrame,
                                  cloneTable: pl.DataFrame,
                                  weights_df: pl.DataFrame,
                                  abundances_df: pl.DataFrame,
                                  seq_cols: list[str],
                                  trim_cols: list[str],
                                  threshold: float,
                                  gap_threshold: float,
                                  remove_gaps: bool,
                                  alignment_model: str,
                                  emit_plurality: bool,
                                  emit_profile: bool,
                                  no_trim: bool):
    """Single per-cluster pass: align each chain ONCE and derive everything from it.

    Replaces the previous three separate kalign passes — theoretical consensus,
    plurality consensus (threshold 0) and profile distance/medoid — which each
    re-aligned the same per-cluster, per-chain sequences (up to 4x redundant work, worst
    in single-cell: one extra pass per chain). Here every (cluster, chain) is aligned a
    single time via _align_chain and all three results read that one alignment.

    seq_cols[i] and trim_cols[i] are the untrimmed / trimmed columns of the SAME chain
    (trim_cols[i] == "trim_" + seq_cols[i]). The trimmed centroid, the plurality centroid
    and the distance/medoid all use trim_cols (the chains the distance has always used);
    the untrimmed centroid uses seq_cols. When trimming is off (`no_trim`) the trim_
    column is a byte copy of the original, so the untrimmed centroid reuses the trimmed
    alignment instead of aligning again.

    Returns (centroid_df, plurality_df, distance_df, medoid_df) with the same columns and
    schemas the old compute_consensus / compute_profile_distance_and_medoid produced:
      - centroid_df:  [clusterId, centroid_<seq_cols>, centroid_<trim_cols>,
                       centroid_trimmed_fullSequence]
      - plurality_df: [clusterId, plurality_centroid_<trim_cols>,
                       plurality_centroid_trimmed_fullSequence] (None values when not
                       emit_plurality)
      - distance_df:  [clusterId, clonotypeKey, distanceToCentroid]
      - medoid_df:    [clusterId, medoid_key]
      - profile_df:   [clusterId, chain, position, residue, logoHeight] (empty when not
                       emit_profile)
    """
    # One row per (clusterId, clonotypeKey) carrying every chain value (untrimmed +
    # trimmed) and the weight; grouped into per-cluster lists in a single pass. All list
    # aggregations in one .agg() share the same per-group row order, so __keys / __weights
    # / __vals_* stay index-aligned (the distance assembly relies on this).
    all_cols = seq_cols + trim_cols
    value_lookup = cloneTable.select(
        [pl.col("clonotypeKey")]
        + [pl.col(c).fill_null("").alias(f"__v_{c}") for c in all_cols]
    ).unique("clonotypeKey", keep="first")

    members = (
        clusters_df
        .select(["clusterId", "clonotypeKey"])
        .unique(subset=["clusterId", "clonotypeKey"], keep="first")
        .join(value_lookup, on="clonotypeKey", how="left")
        .join(weights_df, on="clonotypeKey", how="left")
        .join(abundances_df.rename({"abundance": "__abundance"}), on="clonotypeKey", how="left")
        .with_columns(
            [pl.col(f"__v_{c}").fill_null("") for c in all_cols]
            + [pl.col("weight").fill_null(1.0), pl.col("__abundance").fill_null(0)]
        )
    )

    grouped = (
        members
        .group_by("clusterId")
        .agg(
            pl.col("clonotypeKey").alias("__keys"),
            pl.col("weight").alias("__weights"),
            pl.col("__abundance").alias("__abundances"),
            *[pl.col(f"__v_{c}").alias(f"__vals_{c}") for c in all_cols],
        )
    )

    # Output column accumulators (lists, one entry per cluster row).
    centroid_out = {"clusterId": []}
    for c in seq_cols:
        centroid_out[f"centroid_{c}"] = []
    for c in trim_cols:
        centroid_out[f"centroid_{c}"] = []
    centroid_out["centroid_trimmed_fullSequence"] = []

    plurality_out = {"clusterId": []}
    for c in trim_cols:
        plurality_out[f"plurality_centroid_{c}"] = []
    plurality_out["plurality_centroid_trimmed_fullSequence"] = []
    # Per-chain residue count of the plurality centroid (gap-free, X-free consensus),
    # exported as the dataset's pl7.app/sequenceLength.
    for c in trim_cols:
        plurality_out[f"plurality_centroid_length_{c}"] = []

    dist_clusters = []
    dist_keys = []
    dist_values = []
    medoid_clusters = []
    medoid_keys = []

    # Per-column logo heights, one row per (cluster, chain, position, residue).
    # Long format rather than a dense matrix: a cluster's alignment width varies, and
    # most (position, residue) pairs are never observed.
    prof_clusters: list[str] = []
    prof_chains: list[str] = []
    prof_positions: list[int] = []
    prof_residues: list[str] = []
    prof_bits: list[float] = []

    # centroid_trimmed_fullSequence / plurality_* join the trim chains in sorted chain
    # order (mirrors trimmed_fullSequence).
    sorted_trim_cols = sorted(trim_cols)

    for row in grouped.iter_rows(named=True):
        cluster_id = row["clusterId"]
        keys = row["__keys"]
        wts = row["__weights"]
        # Clonotypes fed to the alignment (all of them under the cap).
        kept = _cap_clonotypes(row, seq_cols, cluster_id, msa_max_distinct)
        kept_wts = _take(wts, kept)
        # Chains the cluster has, over all members (the cap can drop every carrier of one).
        has_chain = {tc: any(row[f"__vals_{tc}"]) for tc in trim_cols}

        cons_trim: dict[str, str] = {}            # trim_col -> theoretical centroid (@ threshold)
        plur_trim: dict[str, str] = {}            # trim_col -> plurality centroid (@ 0.0) or None
        d_by_seq_chain: dict[str, dict] = {}      # trim_col -> {sanitized seq: D^(s)}
        l_cons_chain: dict[str, int] = {}         # trim_col -> L_cons^(s)
        cons_seq: dict[str, str] = {}             # seq_col -> untrimmed centroid

        for sc, tc in zip(seq_cols, trim_cols):
            # Align the trimmed chain ONCE; consensus, plurality and distance share it.
            vals_t = _take(row[f"__vals_{tc}"], kept)
            bundle_t = _align_chain(vals_t, kept_wts, alignment_model)
            cons_trim[tc] = derive_consensus(bundle_t, threshold, gap_threshold, remove_gaps)
            plur_trim[tc] = (derive_consensus(bundle_t, 0.0, gap_threshold, remove_gaps)
                             if emit_plurality else None)
            d_by_seq_chain[tc], l_cons_chain[tc] = derive_distances(bundle_t, gap_threshold)

            # The column tally the consensus vote just ran, kept rather than discarded.
            if emit_profile:
                for position, residue, bits in derive_profile(bundle_t, profile_letters,
                                                              profile_max_bits, gap_threshold,
                                                              remove_gaps):
                    prof_clusters.append(cluster_id)
                    prof_chains.append(tc)
                    prof_positions.append(position)
                    prof_residues.append(residue)
                    prof_bits.append(bits)

            # Untrimmed centroid: identical to the trimmed one when trimming is off (the
            # trim_ column is a byte copy of the original), else align separately.
            if no_trim:
                cons_seq[sc] = cons_trim[tc]
            else:
                bundle_u = _align_chain(_take(row[f"__vals_{sc}"], kept), kept_wts, alignment_model)
                cons_seq[sc] = derive_consensus(bundle_u, threshold, gap_threshold, remove_gaps)

        # --- centroid row ---
        centroid_out["clusterId"].append(cluster_id)
        for c in seq_cols:
            centroid_out[f"centroid_{c}"].append(cons_seq[c])
        for c in trim_cols:
            centroid_out[f"centroid_{c}"].append(cons_trim[c])
        centroid_out["centroid_trimmed_fullSequence"].append(
            "====".join(cons_trim[c] for c in sorted_trim_cols)
        )

        # --- plurality row (values only when --emit-plurality-centroid is set) ---
        plurality_out["clusterId"].append(cluster_id)
        if emit_plurality:
            for c in trim_cols:
                plurality_out[f"plurality_centroid_{c}"].append(plur_trim[c])
            plurality_out["plurality_centroid_trimmed_fullSequence"].append(
                "====".join(plur_trim[c] for c in sorted_trim_cols)
            )
            for c in trim_cols:
                # Residue count, never the gap-padded width. The model forbids exporting the
                # dataset with gaps kept, so this is belt-and-braces for a hand-built args set.
                plurality_out[f"plurality_centroid_length_{c}"].append(
                    len(plur_trim[c].replace("-", "")))
        else:
            for c in trim_cols:
                plurality_out[f"plurality_centroid_{c}"].append(None)
            plurality_out["plurality_centroid_trimmed_fullSequence"].append(None)
            for c in trim_cols:
                plurality_out[f"plurality_centroid_length_{c}"].append(None)

        # --- profile distance (§3) + medoid (§2) over the trimmed chains ---
        # weight is per clonotypeKey (constant across the cluster's chains).
        weight_by_key: dict[str, float] = {}
        seq_by_key: dict[str, str] = {}
        d_total_by_key: dict[str, float] = {}
        norm_by_key: dict[str, float] = {}
        complete_by_key: dict[str, bool] = {}   # has every chain the cluster actually has
        for idx, k in enumerate(keys):
            weight_by_key[k] = wts[idx]
            sum_d = 0.0          # Σ_s D_i^(s) (raw numerator, also the medoid key)
            sum_norm = 0.0       # Σ_s max(L_cons^(s), ℓ_i^(s))
            joined_parts = []
            complete = True      # member carries every chain present in the cluster
            for tc in trim_cols:
                seq = row[f"__vals_{tc}"][idx]
                joined_parts.append(seq)
                member_len = len(seq)
                if seq:
                    # d_by_seq is keyed by the sanitized sequence (see _sanitize_seq); look
                    # up with the same form or stray-char members would miss and be charged
                    # full distance. Sanitizing is length-preserving, so member_len is
                    # unchanged. A sequence only dropped-by-cap clonotypes carry is absent
                    # from d_by_seq -> charge full length.
                    d_s = d_by_seq_chain[tc].get(_sanitize_seq(seq), float(member_len))
                    sum_d += d_s
                    sum_norm += max(l_cons_chain[tc], member_len)
                else:
                    # Missing chain. A dropout is a sequencing artifact, not biology, so we
                    # do NOT penalize it: the chain is dropped from BOTH the numerator and the
                    # denominator, leaving its absence neutral to the distance. But a member
                    # missing a chain the cluster actually has (has_chain[tc]) is an
                    # incomplete clone and must not be picked as the reference centroid, so
                    # flag it (see medoid below). When no member has this chain at all
                    # the chain simply doesn't exist for the cluster.
                    if has_chain[tc]:
                        complete = False
            seq_by_key[k] = "====".join(joined_parts)
            d_total_by_key[k] = sum_d
            norm_by_key[k] = min(1.0, sum_d / sum_norm) if sum_norm > 0 else 0.0
            complete_by_key[k] = complete

        for k in keys:
            dist_clusters.append(cluster_id)
            dist_keys.append(k)
            dist_values.append(norm_by_key[k])

        # Medoid (reference centroid): argmin D_i, tie-break (min D_i, -w_i, seq, key), but ONLY
        # over COMPLETE members — a clone missing a chain (now unpenalized in the distance)
        # must not be chosen as the biological reference. A clonotype the cap dropped is
        # charged full distance on each chain whose sequence was not aligned. Fall back to
        # all members only if no member is complete (degenerate cluster where every member
        # lacks some chain).
        candidate_keys = [k for k in keys if complete_by_key[k]] or keys
        best_key = min(
            candidate_keys,
            key=lambda k: (d_total_by_key[k], -weight_by_key[k], seq_by_key[k], k)
        )
        medoid_clusters.append(cluster_id)
        medoid_keys.append(best_key)

    centroid_schema = {"clusterId": clusters_df.schema["clusterId"]}
    for c in seq_cols:
        centroid_schema[f"centroid_{c}"] = pl.String
    for c in trim_cols:
        centroid_schema[f"centroid_{c}"] = pl.String
    centroid_schema["centroid_trimmed_fullSequence"] = pl.String
    centroid_df = pl.DataFrame(centroid_out, schema=centroid_schema)

    plurality_schema = {"clusterId": clusters_df.schema["clusterId"]}
    for c in trim_cols:
        plurality_schema[f"plurality_centroid_{c}"] = pl.String
    plurality_schema["plurality_centroid_trimmed_fullSequence"] = pl.String
    for c in trim_cols:
        plurality_schema[f"plurality_centroid_length_{c}"] = pl.Int64
    plurality_df = pl.DataFrame(plurality_out, schema=plurality_schema)

    distance_df = pl.DataFrame(
        {
            "clusterId": dist_clusters,
            "clonotypeKey": dist_keys,
            "distanceToCentroid": dist_values,
        },
        schema={
            "clusterId": clusters_df.schema["clusterId"],
            "clonotypeKey": clusters_df.schema["clonotypeKey"],
            "distanceToCentroid": pl.Float64,
        },
    )
    medoid_df = pl.DataFrame(
        {"clusterId": medoid_clusters, "medoid_key": medoid_keys},
        schema={"clusterId": clusters_df.schema["clusterId"], "medoid_key": pl.String},
    )
    profile_df = pl.DataFrame(
        {
            "clusterId": prof_clusters,
            "chain": prof_chains,
            "position": prof_positions,
            "residue": prof_residues,
            "logoHeight": prof_bits,
        },
        schema={
            "clusterId": clusters_df.schema["clusterId"],
            "chain": pl.String,
            "position": pl.Int64,
            "residue": pl.String,
            "logoHeight": pl.Float64,
        },
    )
    return centroid_df, plurality_df, distance_df, medoid_df, profile_df


# --- Theoretical centroid + plurality centroid + profile distance/medoid ---
# All three derive from a SINGLE per-cluster, per-chain kalign MSA (see
# compute_centroid_and_distance), instead of re-aligning the same sequences in three
# separate passes. The theoretical centroid (abundance-weighted consensus) drives the
# distance/radius metrics; the reference centroid (medoid) is computed from the same
# alignment and kept purely as a reference. trim_sequence_N equals sequence_N when no
# trimming is configured, so the untrimmed centroid reuses the trimmed alignment then.
no_trim = (trim_start == 0 and trim_end == 0)

centroid_df = None
distance_member_df = None    # [clusterId, clonotypeKey, distanceToCentroid]
reference_df = None          # reference_centroid_* per clusterId
reference_cluster_to_seq_cols = []

if sequence_cols:
    # Resolve "auto" against the clustered chains themselves — trimming included, since
    # those are the sequences the layout will actually see. One vectorized length pass
    # per chain over a table already in memory, so there is nothing to sample.
    alignment_model = _resolve_alignment_model(
        cloneTable, trimmed_cols, requested_alignment_model, peptide_input,
    )
    centroid_df, plurality_df, distance_member_df, medoid_df, profile_df = compute_centroid_and_distance(
        clusters, cloneTable, clonotype_weights, clonotype_abundances,
        sequence_cols, trimmed_cols, consensus_threshold, gap_threshold, remove_gaps,
        alignment_model, emit_plurality, emit_profile, no_trim,
    )
else:
    # No sequence columns: still write a header-only plurality file (the clustering
    # workflow always saveFiles/getFiles it), matching create-empty-files.py's schema.
    plurality_df = (
        clusters.select("clusterId").unique("clusterId", keep="first")
        .with_columns(pl.lit(None, dtype=pl.Utf8).alias("plurality_centroid_trimmed_fullSequence"))
    )
    profile_df = pl.DataFrame(
        schema={
            "clusterId": clusters.schema["clusterId"],
            "chain": pl.String,
            "position": pl.Int64,
            "residue": pl.String,
            "logoHeight": pl.Float64,
        },
    )

# clusterLabel: the CL-XXXX label, imported as the variantKey axis's own label column so the
# exported dataset's axis displays "CL-..." instead of the raw clusterId value (and merges with
# the same label reached through the linker, instead of showing as a duplicate column).
# Linker source: a duplicate of clusterId plus a constant link value. The exported dataset lives
# on the variantKey axis (values = clusterId); the linker column carries both that axis and the
# cluster-properties clusterId axis, so a downstream block anchoring the consensus dataset can
# reach every cluster property (all on the clusterId axis). clusterIdLink feeds the second axis
# (the import projects each axis by its own column name, so the two axes need distinct columns).
plurality_df = plurality_df.join(
    clusters.select(["clusterId", "clusterLabel"]).unique("clusterId", keep="first"),
    on="clusterId", how="left",
).with_columns(
    pl.col("clusterId").alias("clusterIdLink"),
    pl.lit(1, dtype=pl.Int64).alias("link"),
)

# peptideLabel: the computed centroid's human-readable "Peptide Id", exposed on the variantKey
# axis as "PC-XXXXX" (Peptide Consensus). Users memorize and track these ids across blocks/
# projects, so the centroid id must follow the SAME logic and form as a real peptide id (a
# sequence-derived property). We mirror peptide-extraction's peptide-label algorithm exactly,
# applied to the centroid's OWN consensus sequence: sha256 -> base64 (alphanumeric) -> drop
# digits -> first 5 letters -> uppercase. The "PC-" prefix marks it as the theoretical centroid
# and keeps it distinct from the real "P-XXXXX" ids in the original dataset. Same consensus
# sequence -> same body, deterministically and cross-project. The body is a function of the
# consensus only; like real peptide ids, the "-N" tie-break (below) is the only dataset-dependent
# part.
def _peptide_code(seq):
    # Mirror of peptide-extraction's hash("sha256", "base64_alphanumeric", ...) + strip-digits +
    # first-5 + uppercase. Taking the first 5 letters from the front makes the 120-bit truncation
    # in the original irrelevant to the result, so it is omitted here.
    digest = hashlib.sha256(seq.encode("utf-8")).digest()
    b64 = base64.b64encode(digest).decode("ascii")          # standard base64 (mixed case)
    alnum = re.sub(r"[^A-Za-z0-9]", "", b64)                 # base64_alphanumeric: drop + / =
    letters = re.sub(r"\d", "", alnum)                       # drop digits -> letters only
    return letters[:5].upper()

plurality_df = plurality_df.with_columns(
    pl.col("plurality_centroid_trimmed_fullSequence")
      .map_elements(lambda s: _peptide_code(s) if s else None, return_dtype=pl.String)
      .alias("_consensusBody")
)
# Disambiguate 5-letter-body collisions exactly like the peptide-label pipeline: rank distinct
# consensus sequences sharing a body (dense rank, ordered by the sequence), and append "-N" for
# rank > 1. Identical consensus sequences share a body AND a rank, so they get the same id.
plurality_df = plurality_df.with_columns(
    pl.col("plurality_centroid_trimmed_fullSequence")
      .rank("dense")
      .over("_consensusBody")
      .alias("_consensusRank")
).with_columns(
    pl.when(pl.col("_consensusBody").is_null())
      .then(None)
      .otherwise(pl.concat_str([
          pl.lit("PC-"),
          pl.col("_consensusBody"),
          pl.when(pl.col("_consensusRank") > 1)
            .then(pl.concat_str([pl.lit("-"), pl.col("_consensusRank").cast(pl.String)]))
            .otherwise(pl.lit("")),
      ]))
      .alias("peptideLabel")
).drop(["_consensusBody", "_consensusRank"])

# plurality-centroid.tsv is ALWAYS written; values are present only when
# --emit-plurality-centroid is set (the threshold-0, X-free plurality consensus), and the
# workflow only imports it when the "Generate centroid dataset" checkbox is on. Computing
# it from the already-built MSA adds no extra kalign pass.
plurality_df.write_csv("plurality-centroid.tsv", separator="\t")

# cluster-profile.tsv follows the same contract: always written so the workflow can
# getFiles it unconditionally, populated only when --emit-cluster-profile is set. It is
# the column tally the centroid vote already performs, so it costs no extra alignment.
profile_df.write_csv(clusterProfileTsv, separator="\t")
print(f"Generated {clusterProfileTsv} ({profile_df.height} rows)")

# Ordered list of centroid columns emitted into cluster-to-seq.tsv.
centroid_cluster_to_seq_cols = (
    [f"centroid_{c}" for c in sequence_cols]
    + [f"centroid_{c}" for c in trimmed_cols]
    + (["centroid_trimmed_fullSequence"] if sequence_cols else [])
)

# --- Reference centroid (medoid) columns from the medoid computed above ---
if sequence_cols:
    # Reference centroid = the medoid member's own per-chain sequences (a real member),
    # mirroring the centroid_* set: reference_centroid_<sequence_N> /
    # reference_centroid_<trim_sequence_N> / reference_centroid_trimmed_fullSequence.
    ref_source_cols = sequence_cols + trimmed_cols + ["trimmed_fullSequence"]
    ref_lookup = (
        cloneTable
        .select(
            [pl.col("clonotypeKey").alias("medoid_key")]
            + [pl.col(c).fill_null("").alias(f"reference_centroid_{c}") for c in ref_source_cols]
        )
        .unique("medoid_key", keep="first")
    )
    reference_df = medoid_df.join(ref_lookup, on="medoid_key", how="left").drop("medoid_key")

    reference_cluster_to_seq_cols = (
        [f"reference_centroid_{c}" for c in sequence_cols]
        + [f"reference_centroid_{c}" for c in trimmed_cols]
        + ["reference_centroid_trimmed_fullSequence"]
    )

# --- Generate cluster-to-seq.tsv ---
# Prepare the right DataFrame for the join, ensuring 'clusterId' and 'size' are treated as payload.
# The 'clusterLabel' here is the centroid's transformed label.
# We also need the centroid's sequence columns for this file.

# First, ensure 'clusters' has 'clusterLabel' (it should from the join above)
# Then, get sequence columns from the centroid.
# Centroid's key is 'clusterId' in the 'clusters' table.
# We need to join 'clusters' with 'cloneTable' (where 'clonotypeKey' is centroid's key)
# to fetch the sequence_cols for the centroid.

# Select sequence columns and 'clonotypeKey' from cloneTable for centroids
centroid_sequences_for_cts = cloneTable.select(
    [pl.col('clonotypeKey').alias("centroid_key_cts")] + sequence_cols + trimmed_cols + (["trimmed_fullSequence"] if sequence_cols else [])
).unique("centroid_key_cts", keep="first")

# Join clusters with centroid_sequences_for_cts
# 'clusters' has: clusterId (centroid key), clonotypeKey (member key), size, clusterLabel (centroid's CL-label)
temp_cluster_to_seq_data = clusters.join(
    centroid_sequences_for_cts,
    left_on="clusterId",
    right_on="centroid_key_cts",
    how="left" # Keep all clusters
)

required_cols_cts = ['clusterId', 'clusterLabel', 'size'] + sequence_cols + trimmed_cols + (['trimmed_fullSequence'] if sequence_cols else [])
# Select necessary columns. The sequence_cols will be from the centroid.
# We need to ensure we pick one row per clusterId.
# The join above might create multiple rows if a clusterId appeared multiple times in clusters
# (e.g. if clusters wasn't unique by clusterId before, though size calculation implies it's grouped by clusterId)
# However, the goal is one centroid sequence per cluster.
# The 'clusters' table after size calculation effectively lists members and their clusterId.
# For cluster-to-seq, we need one entry per clusterId, with its centroid's details.

# Let's use the 'clusterId' (centroid key) and its 'clusterLabel' and 'size' from the 'clusters' table,
# then join to get the centroid's sequences from 'cloneTable'.
# Create a base for cluster_to_seq from unique clusterIds and their already determined labels/sizes.
# Note: 'clusters' contains member clonotypeKeys. We need unique clusterIds.
unique_clusters_info = clusters.select(["clusterId", "clusterLabel", "size"]).unique(subset=["clusterId"], keep="first")

cluster_to_seq_df = unique_clusters_info.join(
    centroid_sequences_for_cts, # Contains centroid_key_cts and its sequence_cols
    left_on="clusterId",
    right_on="centroid_key_cts",
    how="left"
)

# Attach theoretical centroid (consensus) columns, keyed by clusterId.
if centroid_df is not None:
    cluster_to_seq_df = cluster_to_seq_df.join(centroid_df, on="clusterId", how="left")

# Attach reference centroid (medoid) columns, keyed by clusterId. Always emitted.
if reference_df is not None:
    cluster_to_seq_df = cluster_to_seq_df.join(reference_df, on="clusterId", how="left")

cluster_to_seq = cluster_to_seq_df.select(
    required_cols_cts + centroid_cluster_to_seq_cols + reference_cluster_to_seq_cols
)
cluster_to_seq.write_csv(clusterToSeqTsv, separator="\t")


# --- Generate clone-to-cluster.tsv ---
# 'clusters' should have: clusterId (centroid key), clonotypeKey (member key), clusterLabel (centroid's CL-label)
clone_to_cluster = clusters.select(['clusterId',
                                    'clonotypeKey',
                                    'clusterLabel']
                                   ).with_columns(pl.lit(1).alias('link'))
clone_to_cluster.write_csv(cloneToClusterTsv, separator="\t")


# --- Generate abundances.tsv ---
# Merge cloneTable and clusters to link abundances to clusters
# We need 'clusterId' from the 'clusters' table.
merged_abundances = cloneTable.select(['sampleId', 'clonotypeKey', 'abundance']).join(
    clusters.select(['clusterId', 'clonotypeKey']).unique(subset=["clonotypeKey"], keep="first"), # Ensure one cluster per clonotypeKey
    left_on='clonotypeKey', 
    right_on='clonotypeKey', 
    how='inner'
)

cluster_abundances = merged_abundances.group_by(['sampleId', 'clusterId']).agg(
    pl.sum('abundance').alias('abundance')
)

cluster_abundances = cluster_abundances.with_columns(
    pl.sum('abundance').over('sampleId').alias('total_sample_abundance')
)
cluster_abundances = cluster_abundances.with_columns(
    (pl.col('abundance') / pl.col('total_sample_abundance')).alias('abundance_normalized')
)
cluster_abundances = cluster_abundances.drop('total_sample_abundance')

cluster_abundances.write_csv(abundancesTsv, separator="\t")

# --- Generate abundances-per-cluster.tsv ---
abundances_per_cluster = cluster_abundances.group_by(
    'clusterId').agg(pl.sum('abundance').alias('abundance_per_cluster'))

# Calculate abundance fraction per cluster (fraction of total abundance across all clusters)
total_abundance = abundances_per_cluster.select(pl.sum('abundance_per_cluster')).item()
abundances_per_cluster = abundances_per_cluster.with_columns(
    pl.when(pl.lit(total_abundance) > 0)
      .then(pl.col('abundance_per_cluster') / pl.lit(total_abundance))
      .otherwise(pl.lit(0.0, dtype=pl.Float64))
      .alias('abundance_fraction_per_cluster')
)

abundances_per_cluster.write_csv(abundancesPerClusterTsv, separator="\t")

# --- Get top clusters for bubble plot ---
top_cluster_ids_df = abundances_per_cluster.sort(
    'abundance_per_cluster', descending=True
).head(100).select('clusterId')

# --- Export per-clonotype trimmed sequences ---
if sequence_cols:
    # Ensure trimmed_fullSequence and per-chain trimmed columns exist (created earlier)
    select_exprs = [pl.col("clonotypeKey")]
    if "trimmed_fullSequence" in cloneTable.columns:
        select_exprs.append(pl.col("trimmed_fullSequence"))
    elif "fullSequence" in cloneTable.columns:
        select_exprs.append(pl.col("fullSequence").alias("trimmed_fullSequence"))

    for c in sorted(trimmed_cols):
        if c in cloneTable.columns:
            select_exprs.append(pl.col(c))

    (
        cloneTable
        .select(select_exprs)
        .unique(subset=["clonotypeKey"], keep="first")
    ).write_csv(trimmedSequencesTsv, separator="\t")
else:
    # No sequences — write empty file with headers
    pl.DataFrame({
        "clonotypeKey": [],
        "trimmed_fullSequence": []
    }).write_csv(trimmedSequencesTsv, separator="\t")

# --- Generate distance_to_centroid.tsv (New Segmented Approach) ---

# Base DataFrame: member's key and original label
# 'clonotypeKey' is the member's key.
# 'clonotypeKeyLabel' is the member's original label (e.g., "C-YYYY").
# 'clusterId' is the centroid's key.
# 'clusterLabel' is the centroid's transformed label (e.g., "CL-XXXX"), already in 'clusters' table.

# Start with the member-to-centroid assignments from the 'clusters' table.
# 'clusters' has: clonotypeKey (member), clusterId (centroid), size, clusterLabel (centroid's CL-label).
distance_df_base = clusters.select([
    pl.col("clonotypeKey"),             # Member's key
    pl.col("clusterId"),               # Centroid's key
    pl.col("clusterLabel")             # Centroid's transformed "CL-" label
])

# Add member's original 'clonotypeKeyLabel'
member_original_labels = cloneTable.select([
    pl.col("clonotypeKey").alias("member_key_for_label_join"),
    pl.col("clonotypeKeyLabel")        # Member's original "C-" label
]).unique("member_key_for_label_join", keep="first")

distance_df = distance_df_base.join(
    member_original_labels,
    left_on="clonotypeKey",
    right_on="member_key_for_label_join",
    how="left" # Should always find a match if clonotypeKey comes from cloneTable initially
)


if not sequence_cols:
    print("No sequence columns found. Setting distanceToCentroid to 0.0 for all entries.")
    distance_df = distance_df.with_columns(
        pl.lit(0.0, dtype=pl.Float64).alias("distanceToCentroid")
    )
else:
    # distanceToCentroid is the positional profile distance (§3), precomputed per
    # member over the same per-cluster MSA as the centroid (see
    # compute_centroid_and_distance). Attach it by (clusterId, clonotypeKey);
    # this replaces the previous whole-string pds.str_leven against the centroid.
    distance_df = distance_df.join(
        distance_member_df,
        on=["clusterId", "clonotypeKey"],
        how="left"
    ).with_columns(
        pl.col("distanceToCentroid").fill_null(0.0)
    )


# Select final columns for the output TSV
# Ensure all these columns exist in distance_df at this point
# clonotypeKey, clusterId, clusterLabel, clonotypeKeyLabel, distanceToCentroid
output_columns = [
    "clonotypeKey",        # Member's key
    "clusterId",           # Centroid's key
    "clonotypeKeyLabel",   # Member's original "C-" label
    "clusterLabel",        # Centroid's transformed "CL-" label
    "distanceToCentroid"
]
# Reorder/select columns if necessary, ensuring they exist
# If any are missing (e.g. if clonotypeKeyLabel was not joined correctly), this would error.
# The construction of distance_df above should ensure these are present.
distance_df_to_write = distance_df.select(output_columns)


# Drop duplicate rows based on clonotypeKey (member's key), keeping the first occurrence.
# This ensures one distance entry per member clonotype.
distance_df_to_write = distance_df_to_write.unique(subset=["clonotypeKey"], keep="first")

# Output to TSV
output_distance_tsv = "distance_to_centroid.tsv"
distance_df_to_write.write_csv(output_distance_tsv, separator="\t")

print(f"Generated {output_distance_tsv}")

if distance_df_to_write.height == distance_df_to_write.select(pl.col("clonotypeKey").n_unique()).item():
    print(f"Verified: All clonotypeKey values in the written {output_distance_tsv} are unique.")
else:
    print(f"WARNING: clonotypeKey values in the written {output_distance_tsv} are still not unique. This is unexpected after dropping duplicates.")

# --- Generate cluster-radius.tsv ---
# Calculate max normalized distance per cluster
cluster_radius_df = distance_df_to_write.group_by("clusterId").agg(
    pl.max("distanceToCentroid").alias("clusterRadius")
)

# Write to TSV
cluster_radius_df.write_csv(clusterRadiusTsv, separator="\t")
print(f"Generated {clusterRadiusTsv}")

# --- Generate files for top clusters for bubble plotting ---
cluster_abundances_top_df = cluster_abundances.join(top_cluster_ids_df, on="clusterId", how="inner")
cluster_abundances_top_df.write_csv("abundances-top.tsv", separator="\t")

cluster_to_seq_top_df = cluster_to_seq.join(top_cluster_ids_df, on="clusterId", how="inner")
cluster_to_seq_top_df.write_csv("cluster-to-seq-top.tsv", separator="\t")

cluster_radius_top_df = cluster_radius_df.join(top_cluster_ids_df, on="clusterId", how="inner")
cluster_radius_top_df.write_csv("cluster-radius-top.tsv", separator="\t")
