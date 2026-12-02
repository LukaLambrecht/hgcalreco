# LayerCluster plots around truth particles

Event displays zoomed in on the local neighbourhood of individual truth particles, e.g. to visualize the effect of
different CLUE parameters on single showers (where the scans in `studies/` only show averages).

- `plot_truth_neighbourhood.py`: for each signal truth particle (truth graph level `--level`, default "signal")
  in a few events (`-n`, or `--events`) of a re-reco output (`-i`, see `run-hgcal-reco`; the sample must contain
  the truth graph), the LayerClusters of the TICLCandidates matched to it (each TICLCandidate is matched to the
  truth particle with which it has the highest purity, as in `efficiency/calculate_associations.py`),
  in three panels (x vs z, y vs z, and x vs y projected along the line from the interaction point onto the HGCAL front
  face), marker area proportional to the LayerCluster energy:
  - `event<i>_truth<id>_associated.png`: only the associated LayerClusters, coloured per matched TICLCandidate
    (primary, i.e. highest efficiency, first; legend with purity and efficiency of each; the efficiency is normalized
    to the truth particle's energy in all RecHits). The title gives the per-particle quantities of the hyperopt metric:
    the combined purity (raw-energy-weighted average purity of the matched TICLCandidates), the efficiency (sum over
    the matched TICLCandidates);
  - `event<i>_truth<id>_all.png`: all LayerClusters in the neighbourhood (the bounding box of the associated
    LayerClusters in projected coordinates plus `--margin`, default 5 cm, over their z range), with the others in
    dark grey (in another TICLCandidate) or light grey (in no TICLCandidate).

  The file names only depend on the event index and the truth particle, so plots for different re-reco settings
  on the same events can be compared directly (the neighbourhood is determined per setting, so the axis ranges can differ).

- `--metrics_only`: no plots; instead the per-particle quantities of the hyperopt metrics (weighted average purity and
  efficiency of all matched TICLCandidates and of the primary TICLCandidate, including truth particles without a matched
  TICLCandidate) are written to `<output dir>/metrics.csv` and their averages printed, to cross-check against the
  hyperopt results. (Checked on 2026-12-02 for the full file_0: identical, per particle and on average, to the hyperopt
  trials, see below.)

Example (re-reco outputs of the 100 events of the PU200 file_0, default and the best point of run0 of the 2026-11-24
hyperopt round, trial 72: δc = 2.67, δo = 16.98, δs = 8.37 in HSi,
see `run-hgcal-reco/modifiers/modifier_clue2d_hsi_hyperopt_v2_run0_best.py`):
```
W=/eos/home-l/llambrec/hgcalreco-data/rereco/cluster-plots-full
python3 plot_truth_neighbourhood.py -i $W/default/file_0/hgcalreco_out.root -o output_default -n -1
python3 plot_truth_neighbourhood.py -i $W/hyperopt_v2_run0_best/file_0/hgcalreco_out.root -o output_hyperopt_v2_run0_best -n -1
```
