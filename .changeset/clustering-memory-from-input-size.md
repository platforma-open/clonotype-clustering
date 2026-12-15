---
"@platforma-open/milaboratories.clonotype-clustering": patch
"@platforma-open/milaboratories.clonotype-clustering.workflow": patch
"@platforma-open/milaboratories.clonotype-clustering.ui": patch
"@platforma-open/milaboratories.clonotype-clustering.software": patch
---

Clustering steps request memory from their input size; the Memory setting, when set, is a minimum, and a step still requests more when its input needs more. With the setting below 64 GiB, FASTA preparation and result processing no longer take a fixed 16 and 32 GiB.
