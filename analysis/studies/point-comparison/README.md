# Comparison of a few parameter points

`compare_points.py`: efficiency and purity per truth particle in bins of the truth particle pT, energy and |eta|,
for a few parameter points (e.g. the default and the best points of hyperopt runs), with the ratio to a reference
point; see the header of the script for the definitions.
Input: the output directory of a grid with explicit points (see `run-hgcal-reco-scan/README.md`, all its points with
their names), or a list of efficiency output directories with labels (`-e ... -l ...`).
Output: `dependence_<pt/energy/abseta>[_primary].png`, the overall means per point (`summary_<truth type>.csv`) and the
merged per-truth-particle table of all points (`truth_<truth type>.parquet`).
Outputs with and without stored event numbers (older outputs) cannot be mixed (this is checked).

The plotting is shared with `../hyperopt-results/plot_hyperopt_kinematic_dependence.py`.

Example:
```
python3 compare_points.py -i /eos/home-l/llambrec/hgcalreco-data/gridscans/output_20261210_201X_D127_PU200_file0_compare/compare_hyperopt_best \
    -o output_20261210_201X_D127_PU200_file0_compare
```
