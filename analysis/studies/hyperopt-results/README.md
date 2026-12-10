# Results of the hyperopt runs of the CLUE parameters

Plotting scripts for the output of `run-hgcal-reco-scan/run_hgcalreco_hyperopt_submit.py`
(one subdirectory `run<i>` per independent run, each with `trials.pkl` and one subdirectory `trial<i>` per trial).
They reuse the tools of the grid scan studies in `../clue-parameter-sensitivity` (loading, metrics, flat plots),
and only use the hyperopt outputs themselves.
The default parameter point is shown if it is in the hyperopt output: runs submitted with default values in their
grid file evaluate it as their first trial (flagged with `is_default`).

Common options: `-i <hyperopt output dir>` (default: the latest 5D HSi run, see `hyperoptutils.py`),
`-o <output dir>` (default: `output_<name of the input dir>` next to the scripts).

- `plot_hyperopt_progress.py`: the metric (hyperopt objective, see `--metric` in
  `run-hgcal-reco-scan/run_hgcalreco_hyperopt_submit.py`, read from the context of the runs: by default the average of
  the combined purity and the efficiency normalized to the RecHit energy, or the same for the primary TICLCandidate)
  of all trials of all runs, vs the trial number (`metric_vs_trial`, chronological,
  with the running best per run as lines) and sorted by increasing metric per run (`metric_vs_trial_sorted`),
  each with all trials (`_all`) and without the worst 10% (`_best90`), with the average best result
  and the default point as horizontal lines;
  also writes a table with all trials (`trials.csv`).
- `plot_hyperopt_runs.py`: per run (`-r <runs>`, default all), the flat plots of the grid scans with the trials
  as points, sorted by the hyperopt metric of the run (the `average` or `average_primary` sorting) and in chronological order
  (`<run>/<plot>_flat_average[_<subdet>].png` and `<run>/<plot>_flat_chronological[_<subdet>].png`, see `--flat_sort`),
  for the metrics (`metrics`; and `metrics_primary`: the purity and efficiency of the primary TICLCandidate only,
  with those of all matched TICLCandidates for comparison) and, relative to the default point, the metric changes, LayerCluster quantities and combined plots (`combined`, and `combined_primary` for the primary TICLCandidate)
  (see `--plots`),
  and a summary table per run (`<run>/summary_<truth type>.csv`, usable with
  `../clue-parameter-sensitivity/plot_param_distributions.py`).
- `plot_hyperopt_param_distributions.py`: the distributions of the parameter values of the best trials of each run
  (`--best_percent`, default 10 and 5, one plot each), overlaid for all runs (`param_distributions_best<x>.png`; histograms of the continuous
  values with logarithmic bins over the search range, one bin per value for a discrete search space),
  with the default value as a dashed line, to see whether the runs converge to consistent values.
- `plot_hyperopt_kinematic_dependence.py`: per run (`-r <runs>`, default all), the mean efficiency (w.r.t. energy in RecHits)
  and weighted average purity per truth particle in linear bins (`--nbins`, default 6) of the truth particle pT,
  energy and |eta| (between the minimum and maximum in the data),
  for the default point and the best trial of the run, with their ratio best / default below
  (`<run>/dependence_<pt/energy/abseta>.png`; `..._primary.png` for the primary TICLCandidate).
  The plotting is shared with `../point-comparison/compare_points.py`.
  Error bars: std / sqrt(N).
  `-t <truth type>` for another truth type than `truthbranch-signal`, e.g. `truthbranch-caloboundary`
  (plot names get the suffix `_<truth type>`); `plot_hyperopt_runs.py -t` likewise (plots in `<run>/<truth type>/`).
- `hyperoptutils.py`: common tools (finding the runs, reading the trials in chronological order).
