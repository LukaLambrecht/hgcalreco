# Kinematic dependence of the metrics of the hyperopt runs: per run, the mean efficiency and the mean
# weighted average purity per truth particle in linear bins of a truth particle variable (pT, energy, |eta|), for the default point
# (the first trial of each run, flagged with is_default, see hyperoptutils.py::get_default_point)
# and the best trial of the run (highest value of the metric optimized in the run).
#
# Binning: linear, between the minimum and maximum of the variable for the truth particles in the data;
# the pion gun samples are flat in pT (FlatRandomPtGunProducer), so for the signal pions the pT bins contain similar
# numbers of truth particles (logarithmic bins would have only few truth particles at low pT).
#
# Truth particles: truth Branches at the "signal" level by default (-t, e.g. truthbranch-caloboundary; the trials
# must have been run with that truth type, see --gen_level in run_hgcalreco_hyperopt_submit.py). For a truth type
# other than the default, the plot names get the suffix _<truth type>.
#
# Plots (in <output dir>/<run>/):
# - dependence_<variable>.png: all matched TICLCandidates (efficiency = sum over the matched TICLCandidates, normalized to the
#   truth particle's energy in RecHits; purity = raw-energy-weighted average purity of the matched TICLCandidates),
#   i.e. the ingredients of the "average" metric;
# - dependence_<variable>_primary.png: the same for the primary TICLCandidate (ingredients of the "primary" metric).
# Top row: the mean per bin for both trials; bottom row: their ratio best / default per bin
# (the same truth particles in both trials). Error bars: std / sqrt(N) per bin; for the ratio,
# std / sqrt(N) of the per-particle differences best - default (paired), divided by the default mean.
# Truth particles without a matched TICLCandidate count as efficiency 0 and are not included in the purity
# (as in the metric).
#
# (The plotting is shared with ../point-comparison/compare_points.py, for comparing arbitrary points.)
#
# Example: python3 plot_hyperopt_kinematic_dependence.py -i <hyperopt output dir> -r run0
#
# Note: the best trial is the one with the highest hyperopt metric, i.e. for the truth type the run was optimized for
# (the first --gen_level of the run).


import os
import sys
import argparse
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

thisdir = os.path.dirname(os.path.abspath(__file__))
sys.path.append(thisdir)

from hyperoptutils import DEFAULT_INPUT, get_default_outputdir
from hyperoptutils import get_runs, load_trials, get_default_point, get_metric_name
sys.path.append(os.path.join(thisdir, '../point-comparison'))
from compare_points import load_point_truth, merge_points, plot_dependence, VARIABLES, VERSIONS

DEFAULT_TRUTH_TYPE = 'truthbranch-signal'


def load_trial_truth(trial, truth_type=DEFAULT_TRUTH_TYPE):
    '''Per-truth-particle metrics of a trial (as in the hyperopt plots, see load_job), with the truth particle kinematics.'''
    return load_point_truth(os.path.join(trial['trial_dir'], 'efficiency'), truth_type)


if __name__=='__main__':

    parser = argparse.ArgumentParser(description='Plot the kinematic dependence of the metrics for the default and best trial')
    parser.add_argument('-i', '--inputdir', default=DEFAULT_INPUT, help='Hyperopt output directory')
    parser.add_argument('-o', '--outputdir', default=None,
        help='Output directory (default: output_<name of the input directory, without "output_"> next to this script)')
    parser.add_argument('-r', '--runs', default=None, nargs='+', help='Runs to plot (e.g. run0; default: all)')
    parser.add_argument('--nbins', default=6, type=int, help='Number of (linear) bins (default: 6)')
    parser.add_argument('-t', '--truth_type', default=DEFAULT_TRUTH_TYPE,
        help=f'Truth object type (default: {DEFAULT_TRUTH_TYPE})')
    args = parser.parse_args()
    outputdir = args.outputdir or get_default_outputdir(args.inputdir)
    figsuffix = '' if args.truth_type == DEFAULT_TRUTH_TYPE else f'_{args.truth_type}'

    rundirs = get_runs(args.inputdir)
    if args.runs is not None: rundirs = [r for r in rundirs if os.path.basename(r) in args.runs]
    for rundir in rundirs:
        run = os.path.basename(os.path.normpath(rundir))
        trials = load_trials(rundir)
        default = get_default_point(rundir, trials)
        if default is None:
            print(f'WARNING: no default point in {rundir}, skipping.')
            continue
        ok = [t for t in trials if t['status'] == 'ok']
        best = max(ok, key=lambda t: t['metric'])
        metric_name = get_metric_name(rundir)
        print(f'{run}: default trial {default["index"]} (metric {default["metric"]:.4f}),'
              f' best trial {best["index"]} (metric {best["metric"]:.4f}) out of {len(ok)} ok trials')
        merged = merge_points([load_trial_truth(default, args.truth_type), load_trial_truth(best, args.truth_type)],
                              ['default', 'best'])
        params = ', '.join(f'{k} {v:.3g}' for k, v in best['params'].items())
        title = (f'{run} ({args.truth_type}): default (metric {default["metric"]:.4f}) vs best trial {best["index"]} '
                 f'(metric "{metric_name}" {best["metric"]:.4f}; {params})')
        runoutputdir = os.path.join(outputdir, run)
        os.makedirs(runoutputdir, exist_ok=True)
        for variable in VARIABLES:
            for suffix in VERSIONS:
                plot_dependence(merged, ['default', 'best'], variable, args.nbins, title, suffix, runoutputdir,
                    figsuffix=figsuffix, names={'default': 'Default parameters', 'best': f'Best trial (trial {best["index"]})'},
                    colors={'default': 'black', 'best': 'tab:red'}, ratio_label='Best / default')
