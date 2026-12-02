# Speeding up the re-reco + metric calculation (grid scans and hyperopt trials)

Started 2026-12-02. Goal: at least a factor 2 per trial. This file tracks what was measured, what is already in the code,
and what still has to be ported to production (`configs/hgcalreco_cff_template.py`, `run_hgcalreco_hyperopt_submit.py`,
`run_hgcalreco_grid_submit.py`, `tools/hgcalrecotools.py`).

Test setup: the config of a real hyperopt trial (`output_20261124_.../run0/trial72/config.py`, PU200 `file_0`),
30 events, on condor (8-CPU slots, Intel Xeon Silver 4216, about 1.5x slower than the nodes of the hyperopt runs).
Experiment configs and logs: `/afs/cern.ch/work/l/llambrec/hgcalreco-profiling/`
(`config_base.py` = the trial config; `config_prof.py` = base + FastTimerService + the variants below, switched on with
environment variables; `config_pre.py` = the pre-step; `job*.sh` = the measurements; `log*`/`timing*.json` = results).

## Baseline (one hyperopt trial, 100 events)

About 16 min per trial: about 11.5 min cmsRun (single-threaded, about 7 s per event) and 4.5 min Python metric calculation
(`analysis/efficiency/calculate_associations.py`).

cmsRun CPU time per event (FastTimerService, 1 thread):
reading the input 1.7 s, writing the output 2.1 s, truth graph associators (Tracksters + LayerClusters) 1.3 s,
TICL (CLUE3D, candidates, linking) about 0.8 s, EE LayerClusters 0.36 s, HSi LayerClusters (CLUE, the tuned step) 0.04 s,
plus about 20-25 s of fixed initialization per job.
-> GPU (Alpaka CLUE) is not useful: the tuned step is about 1% of the time.

## Improvements

| # | Change | Gain (measured) | Results identical? | Status |
|---|--------|-----------------|--------------------|--------|
| 1 | 4 threads in cmsRun (`process.options.numberOfThreads = 4`, request 4 CPUs) | 1 -> 4 threads: 342 s -> 110 s (3.1x); 8 threads: 102 s (saturates: the input reading and output writing are serial) | yes (same events; but see the event order note) | ported |
| 2 | Pre-step per input file: EE + HSci LayerClusters (independent of the HSi parameters) computed once, stored with a slimmed copy of the input (no digis, no CaloParticles/SimClusters/MtdSimTracksters, no RECO HGCAL reco), LZ4 compression; the trials read it instead of the production file and skip EE/HSci (`config_pre.py`, `PRECLUE` variant) | with LZ4 output (#3), 1 thread: 321 s -> 227 s (1.4x); with 4 threads: 92 s (3.5x w.r.t. 1-thread baseline); pre-step itself: 241 s per 30 events (once per input file) | yes (all metric tables identical, 30 events) | ported |
| 3 | LZ4 compression of the trial output (`process.out.compressionAlgorithm = "LZ4"`, level 4) | output writing 2.1 -> 1.2 s per event | yes | ported (template, always) |
| 4 | Sparse TICLCandidate x truth matrices in the metric calculation (`get_ticl_candidate_matrices_sparse`, sparse-aware and loop-free `get_mapping`) | Python: 6.3 -> 2.6 s per event (matrix part 3 s -> 0.26 s), half the memory | bitwise identical (20 events) | **in the code** (default; `--dense_matrices` for the old version) |
| 5 | Truth cache: the level partition of the truth graph stored once per input file (`analysis/efficiency/make_truth_cache.py`, parquet), used with `calculate_associations.py --truth_cache` instead of reading the truth graph (0.6 s per event) and building the partition (0.5 s per event) | Python: 72 s -> 59 s for 20 events (incl. loading the full cache); making the cache: 142 s per file (once) | bitwise identical (20 events) | **in the code** (used with `--prepared`); cache for file_0 in `prepared_hsi/` next to the production files |
| 6 | Slim trial output: only the products read by the metric calculation (merged LayerClusters, ticlCandidate, pfTICL, and the three flattened truth graph maps that are read; no truth graph with #5), so unscheduled modules for the other products do not run (`SLIM_OUT` variant) | output file 33 -> 15 MB per event, output writing 1.2 -> 0.94 s per event; with #2-3, 4 threads: 165 s (4-thread baseline, same node) -> 108 s | yes (matched on event_number, 30 events) | ported |
| 7 | Truth graph Trackster associations only for ticlCandidate, not for CLUE3DHigh (not used by the metric) (`TC_ONLY` variant) | truthBranchTracksterAssociators 2.0 -> 1.2 s per event (CPU); with #2-3 and #6: 1 thread 270 s -> 235 s, 4 threads 108 s -> 102 s | yes (matched on event_number, 30 events) | ported |
| - | Dropping only the truth graph from the output (without #6) | no gain (output writing is dominated by the other products) | - | not useful alone |
| - | Copying the input to the worker node instead of reading it over the network | 342 s -> 283 s (1.2x, 1 thread) + 44 s copy per job (5 GB) | yes | worth it only once per job (hyperopt: all trials of a run on the same node) |

## Port to production (2026-12-02)

- `configs/hgcalreco_cff_template.py`: new placeholders `TEMPLATE_NTHREADS`, `TEMPLATE_PRECLUE`, `TEMPLATE_SLIM_OUTPUT`
  (filled by `tools/hgcalrecotools.py::build_config` from the context entries `nthreads`, `preclue`, `slim_output`;
  defaults reproduce the old behaviour); LZ4 output compression always. The slim output also restricts the truth graph
  Trackster associations to the TICLCandidates (#6 and #7 together).
- `prepare_inputs.py`: makes the pre-step file and the truth cache per input file (locally or as condor jobs);
  also provides the `--nthreads`, `--prepared`, `--no_slim_output` options of both submit scripts.
- `tools/hgcalrecotools.py::run_local_evaluation` passes the truth caches to the efficiency calculation.
- Analysis: `analysis/tools/compositiontools.py::read_metrics_parquet` (used by `load_composition`, `load_event_lc`
  and the hyperopt kinematic plots) makes the event identifier independent of the event order.
- Validated end to end (2 events, 2 threads, prepared inputs, through `run_hgcalreco_hyperopt.py`): the default trial
  is identical per particle (all columns) to the stored default trial of the 2026-11-24 round, with the events
  written in reverse order.
- `--prepare_in_job` (hyperopt submit only): the preparation runs at the start of each job in its scratch directory
  instead (validated locally: identical result to `--prepared`); preferred for future hyperopt runs (no files on EOS,
  local reading). Grid scans keep `--prepared` (one short trial per job).
- Prepared inputs for file_0: `/eos/home-l/llambrec/hgcalreco-data/production/SinglePion_201X_D127_PU200/prepared_hsi/`.

## Notes for the port to production

- **Event order with multiple threads:** cmsRun with several threads can write the events in a different order than the
  input file, so the event index (`event` column of the metric outputs, = position in the file) can differ between trials.
  The metric outputs now also contain `run`, `lumi` and `event_number` (from the event itself; in the code since 2026-12-02),
  and comparisons of individual events or truth particles between trials (e.g. the per-particle differences in
  `analysis/studies/hyperopt-results/plot_hyperopt_kinematic_dependence.py`, `analysis/cluster-plots`) must match on those
  instead of `event` once the trials run multi-threaded. Averages are not affected.
- The truth cache matches events by run, lumi and event number (not by position), so it works with any event order.
- The pre-step output is larger than the production file (about 60 MB per event with LZ4 vs 50 MB), so it should be made
  once per input file (e.g. next to it on EOS) and ideally copied to the worker node once per hyperopt job.
- The pre-step only applies when only HSi parameters are tuned; for EE or HSci parameters, the corresponding LayerCluster
  producer has to stay in the trial.
- The re-reco is deterministic: the full-file re-reco of the best point of run0 (2026-11-24 round) reproduced the
  hyperopt metric exactly (see `analysis/cluster-plots/README.md`), so these checks of identical results are meaningful.

## Overall summary

Measured on condor test nodes (30 events; the nodes of job 3 were about 1.5x slower than those of jobs 1-2, so only
ratios within a job are compared), extrapolated to one 100-event trial of the hyperopt runs (baseline: 11.5 min cmsRun
+ 4.5 min metric = 16 min).

**cmsRun (re-reco), all of #1-3 and #6-7:**
- same node (job 3): 4-thread baseline 165 s -> 102 s (1.6x); 1 -> 4 threads alone: 3.1x (job 1)
  -> about **5x in wall time** w.r.t. the single-threaded baseline (102 s vs about 3.1 x 165 s = 510 s);
- CPU time per event: 8.6 s (baseline, 1 thread, job 1) / 11.4 s (baseline, 4 threads, job 3) -> 5.9-6.8 s,
  i.e. about **1.5x less CPU** in total (the remaining factor in wall time comes from the 4 threads);
- remaining per event (CPU): truth graph associators 2.2-2.6 s (LayerClusters 1.0-1.2 s, Tracksters 1.2-1.3 s;
  in CMSSW, not ours), output writing 0.9 s, reading the input 0.5-0.6 s, TICL about 0.8 s, plus about 20-25 s
  initialization per cmsRun job.

**Metric calculation (Python), #4-5 (single process):**
- same node (job 3), 30 events: 162 s (dense) -> 105 s (sparse) -> 75 s (sparse + truth cache)
  -> 62 s (sparse + truth cache, on the slim output), all identical results: **2.6x** (about 4x per event, excluding
  the fixed startup of about 20-25 s).

**Per trial (100 events):** about 11.5 min -> 2.5 min (cmsRun) and 4.5 min -> 1.5 min (metric), i.e. **16 min -> about
4 min, about 4x faster**, using 4 CPUs per trial instead of 1 (about 1.5-2x more trials per CPU hour).
One-off costs per input file (100 events): pre-step about 8-10 min (4 threads, about 6 GB output with LZ4),
truth cache about 2.5 min (280 MB).

**Not pursued:** GPU (the tuned CLUE step is about 1% of the time); dropping only the truth graph from the output
(no gain without #6).

**Possible further steps:** run the metric calculation in parallel over events (about 4 processes, it is
single-threaded); copy the pre-step file to the worker node once per hyperopt job; a single TPE optimization with
parallel workers instead of independent runs (better use of the trials rather than faster trials).
