# Kinematic dependence of the metrics of the hyperopt runs: per run, the mean efficiency and the mean
# weighted average purity per truth particle in linear bins of a truth particle variable (pT, energy), for the default point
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
from scan_sensitivity import load_job
from scanutils import savefig
from tools.compositiontools import read_metrics_parquet

DEFAULT_TRUTH_TYPE = 'truthbranch-signal'
VERSIONS = {
    '': ('all matched TICLCandidates', 'eff_all_rechits', 'pur_all'),
    '_primary': ('primary TICLCandidate', 'eff_primary_rechits', 'pur_primary'),
}
# truth particle variables: column, axis label, and range (None: from the data)
VARIABLES = {
    'pt': ('pt', 'Truth particle $p_T$ (GeV)', None),
    'energy': ('energy', 'Truth particle energy (GeV)', None),
}


def load_trial_truth(trial, truth_type=DEFAULT_TRUTH_TYPE):
    '''Per-truth-particle metrics of a trial (as in the hyperopt plots, see load_job), with the truth particle kinematics.'''
    effdir = os.path.join(trial['trial_dir'], 'efficiency')
    _, truth, _ = load_job(effdir, truth_type)
    # (with the same event identifier as load_job, which does not depend on the event order, see read_metrics_parquet)
    pt = read_metrics_parquet(os.path.join(effdir, f'metrics_{truth_type}_tc.parquet'),
                              columns=['event', 'truth_index'] + [v[0] for v in VARIABLES.values()])
    pt = pt.drop(columns=[c for c in ['event_number'] if c in pt.columns])
    return truth.merge(pt, on=['event', 'truth_index'], how='left')


def binned_mean(x, values, edges):
    '''Mean and std / sqrt(N) of the (non-NaN) values per bin of x.'''
    means, errors = np.full(len(edges) - 1, np.nan), np.full(len(edges) - 1, np.nan)
    for i in range(len(edges) - 1):
        v = values[(x >= edges[i]) & (x < edges[i + 1]) & np.isfinite(values)]
        if len(v) == 0: continue
        means[i] = np.mean(v)
        if len(v) > 1: errors[i] = np.std(v, ddof=1) / np.sqrt(len(v))
    return means, errors


def plot_dependence(merged, variable, nbins, best, title, suffix, outputdir, figsuffix=''):
    kind, eff, pur = VERSIONS[suffix]
    column, xlabel, xrange = VARIABLES[variable]
    x = merged[f'{column}_default'].values
    if xrange is None: xrange = (np.min(x), np.max(x) * (1 + 1e-9)) # (so that the maximum is in the last bin)
    edges = np.linspace(*xrange, nbins + 1)
    centers = (edges[:-1] + edges[1:]) / 2
    # (small horizontal offsets to separate the error bars)
    shift = 0.03 * (edges[1:] - edges[:-1])

    fig, axs = plt.subplots(2, 2, figsize=(12, 7), sharex=True, gridspec_kw={'height_ratios': [2, 1]})
    for icol, (col, label) in enumerate([(eff, 'Efficiency (w.r.t. energy in RecHits)'),
                                           (pur, 'Weighted average purity' if suffix == '' else 'Purity')]):
        ax, axd = axs[0, icol], axs[1, icol]
        for version, color, offset, name in [('default', 'black', -shift, 'Default parameters'),
                                             ('best', 'tab:red', shift, f'Best trial (trial {best["index"]})')]:
            means, errors = binned_mean(x, merged[f'{col}_{version}'].values, edges)
            ax.errorbar(centers + offset, means, yerr=errors, xerr=None, marker='o', linestyle='-', color=color, label=name)
        means_default, _ = binned_mean(x, merged[f'{col}_default'].values, edges)
        means_best, _ = binned_mean(x, merged[f'{col}_best'].values, edges)
        diff = merged[f'{col}_best'].values - merged[f'{col}_default'].values
        _, diff_errors = binned_mean(x, diff, edges)
        axd.errorbar(centers, means_best / means_default, yerr=diff_errors / means_default,
                     marker='o', linestyle='-', color='tab:red')
        axd.axhline(1, color='grey', linestyle=':')
        ax.set_ylabel(f'{label}\n({kind})')
        axd.set_ylabel('Best / default')
        axd.set_xlabel(xlabel)
        axd.set_xlim(edges[0], edges[-1])
        for a in [ax, axd]:
            for e in edges[1:-1]: a.axvline(e, color='lightgrey', linewidth=0.5, zorder=0)
        ax.grid(axis='y', alpha=0.3)
        axd.grid(axis='y', alpha=0.3)
    axs[0, 0].legend(loc='lower right')
    fig.suptitle(title, fontsize=10)
    savefig(fig, outputdir, f'dependence_{variable}{suffix}{figsuffix}')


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
        merged = load_trial_truth(default, args.truth_type).merge(load_trial_truth(best, args.truth_type), on=['event', 'truth_index'], suffixes=('_default', '_best'))
        params = ', '.join(f'{k} {v:.3g}' for k, v in best['params'].items())
        title = (f'{run} ({args.truth_type}): default (metric {default["metric"]:.4f}) vs best trial {best["index"]} '
                 f'(metric "{metric_name}" {best["metric"]:.4f}; {params})')
        runoutputdir = os.path.join(outputdir, run)
        os.makedirs(runoutputdir, exist_ok=True)
        for variable in VARIABLES:
            for suffix in VERSIONS:
                plot_dependence(merged, variable, args.nbins, best, title, suffix, runoutputdir, figsuffix=figsuffix)
