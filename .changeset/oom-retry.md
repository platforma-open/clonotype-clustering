---
"@platforma-open/milaboratories.clonotype-clustering": patch
"@platforma-open/milaboratories.clonotype-clustering.workflow": patch
---

On backends that retry a job after an out-of-memory failure, the heavy steps ask for less memory at first (1.4x the estimated need instead of 2x) and retry with 2x, then 4x that. Other backends keep the current requests. The Memory setting is still a minimum.
