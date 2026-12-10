# Run HGCAL reconstruction over many parameter variations


At first try simple grid scans (in one and multiple dimensions),
later try more directed searches using e.g. expected improvement criterion.


### Multiple input files

Each grid point (job) runs the re-reco and the efficiency calculation
(see `tools/hgcalrecotools.py::run_local_evaluation`).
With multiple input files (`-i file_0.root file_1.root ...`), by default both steps run separately per input file,
and the efficiency outputs are combined at the end, with the event numbers of the i-th file offset by i x 1000000
(the same convention as `analysis/efficiency/calculate_associations.py` uses for multiple input files);
`-n`/`--max_events` then applies per input file.
With `--no_per_file`, a single re-reco runs over all input files instead, followed by a single efficiency calculation
on its output. Note: in November 2026, this failed for about 20% of the grid points with three PU200 input files
(std::bad_alloc in FWLite when reading the first event of the second input file; cause not understood).


### Truth reference

The default truth reference is the MC-truth graph: `--gen_level` defaults to `truthbranch-signal`
(see `analysis/efficiency/calculate_associations.py`), and the main metric in `result.json` (`metric`, `loss` = -`metric`)
is the one for the first requested truth type: the average of the mean combined purity of the TICLCandidates
matched to each truth object and the mean efficiency w.r.t. all matched TICLCandidates
(see `tools/hgcalrecotools.py::extract_tc_metric`; the same as the "average" sorting in
`analysis/studies/clue-parameter-sensitivity`).
The metric can be chosen with `--metric` (in both submit scripts, stored in `context.json` and as `metric_name` in
`result.json`; see `tools/hgcalrecotools.py::TC_METRICS`): `average` (default, the metric above, i.e. using all matched
TICLCandidates) or `primary` (the average of the mean purity and the mean efficiency of the primary TICLCandidate,
the matched one with the highest efficiency; the "average_primary" sorting in `analysis/studies/clue-parameter-sensitivity`). For truth Branches, the efficiency normalized to the truth
particle's energy in all RecHits is used (RecHit energy x its energy fraction, summed over all its HGCAL cells;
`eff_sum_rechits`), so energy lost in the LayerClustering is counted as inefficiency
(the outputs also contain the efficiency normalized to its energy in all TICLCandidates, `eff_sum_tc`).
CaloParticles (`cp`) and SimClusters (`sc`) are opt-in: only if they are requested with `--gen_level`,
the CaloParticle/SimCluster-based associations are also run in the re-reco (`useCaloTruth` in the config templates,
set via `tools/hgcalrecotools.py::uses_calo_truth`), CaloParticles/SimClusters are stored in its output,
and the corresponding efficiency output files are written.
In November 2026, leaving them out made the re-reco about 2.7 times faster on PU200 samples (14.4 to 5.4 s per event),
with identical truth-graph-based results.
The output files keep mentioning the truth type explicitly (e.g. `metrics_tc_truthbranch-signal.parquet`).

Optional (not the default): truth Branches at the `caloBoundary` level of the truth graph, with
`--gen_level truthbranch-caloboundary` (or `--gen_level truthbranch-signal truthbranch-caloboundary` for both, the first
one being the optimized metric). These are the particles crossing the calorimeter boundary, so a gun pion that
interacts before HGCAL is replaced by its secondaries. In a 20-event PU200 test (December 2026), there were
about 23 signal caloBoundary particles per event (14 with energy in RecHits; median 2 GeV) instead of 2 pions,
with the same total energy. The plain mean over truth particles is then dominated by soft secondaries
(mean efficiency 0.13, primary purity 0.15, against 0.76 and 0.94 for the signal pions).
The analysis scripts take the truth type with `-t` (`scan_sensitivity.py`, `plot_hyperopt_runs.py` and
`plot_hyperopt_kinematic_dependence.py`; plots for a truth type other than `truthbranch-signal` go into a subdirectory or
get a suffix), and the cluster plots take `--level caloBoundary`.


### Performance options (December 2026)

See `speedup-notes.md` for the measurements (about 4 times faster per trial with all options, identical results).
In both submit scripts:
- `--nthreads` (default 4): number of threads of cmsRun per trial, and number of requested CPUs per job.
  With several threads, the events can be written in a different order than in the input; the efficiency outputs
  therefore also contain `run`, `lumi` and `event_number`, and the analysis tools match events between trials on those
  (see `analysis/tools/compositiontools.py::read_metrics_parquet`).
- `--prepared <dir>`: use prepared inputs, made once per input file with `prepare_inputs.py`
  (e.g. `python3 prepare_inputs.py -i <production dir>/file_0.root -o <production dir>/prepared_hsi --proxy <proxy> --submit`):
  - `<name>_preclue.root`: the EE and HSci LayerClusters (which do not depend on the HSi CLUE parameters) computed once
    and stored with a slimmed copy of the input; the trials read these files instead of the input files
    and only run the HSi LayerClusters and everything after them (only for grids of HSi parameters, which is checked);
  - `<name>_truthcache.parquet`: the truth cache (see `analysis/efficiency/make_truth_cache.py`), used in the
    efficiency calculation instead of reading the truth graph. It contains the truth levels of the truth types given to
    `prepare_inputs.py` with `--gen_level` (default `truthbranch-signal`; e.g. add `truthbranch-caloboundary` for
    caloBoundary scans), listed in `<name>_preclue_metadata.json`. The submit scripts check that the levels they need
    are there (older prepared inputs only have the signal level). With `--prepare_in_job` the levels follow from the
    scan's `--gen_level`.
  - with these, the re-reco output only contains the products needed for the efficiency calculation
    (`--no_slim_output` to store the full output).
- `--prepare_in_job` (hyperopt only): the same as `--prepared`, but the inputs are prepared at the start of each job
  in its local scratch directory (about 10-15 min per 100-event input file with 4 threads, i.e. a few % of a 15 h job;
  log in `prepare.log` of each run), so nothing is stored on EOS and the trials read from local disk.
  Not useful for grid scans (one short trial per job); use `--prepared` there.
- Independently of these options, the efficiency calculation uses sparse TICLCandidate - truth matrices,
  and the re-reco output is written with LZ4 compression.


### Grids with explicit points (December 2026)

Besides the usual product grids (a list of parameters with their values, all combinations are run), a grid file can
list explicit, named points, e.g. to compare a few known parameter sets without rerunning a scan
(see `tools/gridtools.py::get_grid_points`):
```
{"parameters": [<parameter definitions as usual, with "default"; "values" not needed>],
 "points": {"default": {}, "<name>": {"<parameter>": <value>, ...}, ...}}
```
Parameters not listed in a point take their default value. The jobs are numbered as usual (`job0`, `job1`, ... in the
given order, so all scan tools work unchanged); the names are in `points.json` in the grid output directory and as
`point_name` in each job's `context.json`.
Example: `grids/clue2d/splitparams/compare_hyperopt_best.json` (default, best trial of run0 of the hyperopt round
optimized for all matched TICLCandidates (20261124) and of the one for the primary TICLCandidate (20261202)):
```
python3 run_hgcalreco_grid_submit.py -i <input files> -g ../grids/clue2d/splitparams/compare_hyperopt_best.json \
    --do_composition --proxy <proxy> -w <output dir> --submit
```
The points can then be compared with `analysis/studies/point-comparison/compare_points.py -i <output dir>/compare_hyperopt_best`
(efficiency and purity vs. truth pT, energy and |eta|), or with `scan_sensitivity.py --flat`.


### Hyperopt runs

`run_hgcalreco_hyperopt_submit.py` runs a hyperopt (TPE) optimization of the re-reco parameters instead of a grid scan,
with one condor job per independent run (`--nruns`, in subdirectories `run<i>` of the working directory).
The search space is defined by the same grid files as the grid scans (`-g`), with `--space`:
`discrete` (default; choice between the listed values), or `uniform`/`loguniform` between the minimum and maximum
listed value of each parameter (`loguniform` falls back to `uniform` for parameters with a minimum <= 0).
Each trial runs `tools/hgcalrecotools.py::run_local_evaluation` and is stored in `trial<i>` (with its `result.json`);
the loss is minus the main metric (see "Truth reference" above).
All trials are stored in `trials.pkl` after each trial, so a resubmitted job continues where it stopped:
`--max_trials` is the total number of trials per run, and `--max_hours` an optional time budget per job
(no new trial is started if it would likely end after it; keep it below the wall time of `--job_flavour`,
e.g. 60 hours with `testmatch` = 3 days).
If all parameters in the grid file have a default value (`"default"`), each run evaluates the default point
as its first trial (flagged with `"is_default": true` in its result; `--no_default` to skip this).
Example (5D HSi search space, 4 independent runs on one input file):
```
python3 run_hgcalreco_hyperopt_submit.py -i file_0.root -g grids/clue2d/splitparams/all_hsi_5d.json \
    --space loguniform --nruns 4 --max_trials 1000 --max_hours 60 --job_flavour testmatch \
    --do_composition --proxy $PROXY -w <output directory> --submit
```
Requires the `hyperopt` package for the CMSSW python version; for `CMSSW_20_1_0_pre5` (python 3.12, setuptools 83),
hyperopt 0.3.0 works (0.2.7 fails, since it needs `pkg_resources`), e.g. `python3 -m pip install --user --no-deps hyperopt==0.3.0`
(its dependencies are part of CMSSW).
