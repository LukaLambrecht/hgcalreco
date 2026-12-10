# Compare the metrics of a few parameter points (e.g. the default point and the best points of hyperopt runs)
# as a function of the truth particle kinematics: per point, the mean efficiency and the mean (weighted average) purity
# per truth particle, in linear bins of a truth particle variable (pT, energy, |eta|).
#
# Input: either
# - a grid scan output directory of a grid with explicit points (see tools/gridtools.py::get_grid_points, e.g.
#   run-hgcal-reco-scan/grids/clue2d/splitparams/compare_hyperopt_best.json): all its points, named as in points.json;
# - or a list of efficiency output directories (-e, of grid points or hyperopt trials), with their labels (-l).
# All points must be evaluated on the same events; only the truth particles present in all points are used
# (matched by event and truth index, independent of the event order, see compositiontools.py::read_metrics_parquet).
# Outputs with and without stored event numbers (older outputs, e.g. the hyperopt trials before December 2026)
# cannot be mixed, since their events are identified differently (this is checked).
#
# Plots (in <output dir>/):
# - dependence_<variable>.png: all matched TICLCandidates (efficiency = sum over the matched TICLCandidates,
#   normalized to the truth particle's energy in RecHits; purity = raw-energy-weighted average purity of the matched
#   TICLCandidates), i.e. the ingredients of the "average" metric;
# - dependence_<variable>_primary.png: the same for the primary TICLCandidate (ingredients of the "primary" metric).
# Top row: the mean per bin for each point; bottom row: the ratio of each point to the reference point (the first one,
# or --reference) per bin (the same truth particles for all points). Error bars: std / sqrt(N) per bin; for the ratio,
# std / sqrt(N) of the per-particle differences point - reference (paired), divided by the reference mean.
# Truth particles without a matched TICLCandidate count as efficiency 0 and are not included in the purity
# (as in the metrics).
# Binning: linear, between the minimum and maximum of the variable for the truth particles in the data.
# Also a table with the overall means per point (summary_<truth type>.csv) and the per-particle table of all points
# (truth_<truth type>.parquet, one column per quantity and point) for further comparisons.
#
# Examples:
#   python3 compare_points.py -i <grid scan output dir>/compare_hyperopt_best -o output_compare_hyperopt_best
#   python3 compare_points.py -e <trial0>/efficiency <trial72>/efficiency -l default best -o <output dir>


import os
import sys
import json
import argparse
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

thisdir = os.path.dirname(os.path.abspath(__file__))
sys.path.append(os.path.join(thisdir, '../clue-parameter-sensitivity'))
sys.path.append(os.path.join(thisdir, '../../'))

from scan_sensitivity import load_job
from scanutils import savefig, job_is_ok
from tools.compositiontools import read_metrics_parquet

DEFAULT_TRUTH_TYPE = 'truthbranch-signal'
# metric versions: plot name suffix -> (description, efficiency column, purity column)
VERSIONS = {
    '': ('all matched TICLCandidates', 'eff_all_rechits', 'pur_all'),
    '_primary': ('primary TICLCandidate', 'eff_primary_rechits', 'pur_primary'),
}
# truth particle variables: name -> (column, axis label, function applied to the column)
VARIABLES = {
    'pt': ('pt', 'Truth particle $p_T$ (GeV)', None),
    'energy': ('energy', 'Truth particle energy (GeV)', None),
    'abseta': ('eta', r'Truth particle $|\eta|$', np.abs),
}
COLORS = ['black', 'tab:red', 'tab:blue', 'tab:green', 'tab:orange', 'tab:purple']


def load_point_truth(effdir, truth_type=DEFAULT_TRUTH_TYPE):
    '''Per-truth-particle metrics of a point (as in the scan plots, see load_job), with the truth particle kinematics.'''
    _, truth, _ = load_job(effdir, truth_type)
    # (with the same event identifier as load_job, which does not depend on the event order, see read_metrics_parquet)
    kin = read_metrics_parquet(os.path.join(effdir, f'metrics_{truth_type}_tc.parquet'),
                               columns=['event', 'truth_index'] + sorted(set(v[0] for v in VARIABLES.values())))
    kin = kin.drop(columns=[c for c in ['event_number'] if c in kin.columns])
    return truth.merge(kin, on=['event', 'truth_index'], how='left')


def has_event_numbers(effdir, truth_type=DEFAULT_TRUTH_TYPE):
    '''Whether an efficiency output stores the event numbers (newer outputs; see read_metrics_parquet).'''
    import pyarrow.parquet as pq
    return 'event_number' in pq.read_schema(os.path.join(effdir, f'metrics_{truth_type}_tc.parquet')).names


def check_event_identifiers(effdirs, truth_type=DEFAULT_TRUTH_TYPE):
    '''
    Raise an exception if some outputs store the event numbers and others do not: their events are then identified
    differently (event number vs. position in the file, see read_metrics_parquet) and cannot be matched reliably.
    '''
    flags = {effdir: has_event_numbers(effdir, truth_type) for effdir in effdirs}
    if len(set(flags.values())) > 1:
        raise Exception('Cannot match the events of outputs with and without event numbers'
            + f' (with: {[d for d, f in flags.items() if f]}; without: {[d for d, f in flags.items() if not f]});'
            + ' rerun the older points (e.g. with a grid of explicit points).')


def merge_points(truths, labels):
    '''Merge the per-truth-particle tables of several points (columns <quantity>_<label>; kinematics from the first).'''
    kincols = sorted(set(v[0] for v in VARIABLES.values()))
    merged = None
    for idx, (truth, label) in enumerate(zip(truths, labels)):
        df = truth.drop(columns=kincols) if idx > 0 else truth
        df = df.rename(columns={c: f'{c}_{label}' for c in df.columns if c not in ['event', 'truth_index'] + kincols})
        merged = df if merged is None else merged.merge(df, on=['event', 'truth_index'], how='inner')
    nmin = min(len(t) for t in truths)
    if len(merged) < nmin: print(f'WARNING: only {len(merged)} truth particles in all points (min. {nmin} per point).')
    return merged


def binned_mean(x, values, edges):
    '''Mean and std / sqrt(N) of the (non-NaN) values per bin of x.'''
    means, errors = np.full(len(edges) - 1, np.nan), np.full(len(edges) - 1, np.nan)
    for i in range(len(edges) - 1):
        v = values[(x >= edges[i]) & (x < edges[i + 1]) & np.isfinite(values)]
        if len(v) == 0: continue
        means[i] = np.mean(v)
        if len(v) > 1: errors[i] = np.std(v, ddof=1) / np.sqrt(len(v))
    return means, errors


def plot_dependence(merged, labels, variable, nbins, title, suffix, outputdir, figsuffix='', reference=None,
                    names=None, colors=None, ratio_label=None):
    '''
    Plot the efficiency and purity in bins of a truth particle variable for several points (columns <quantity>_<label>
    in merged), with the ratio to the reference point (default: the first one) below.
    names: legend entries per label (default: the labels); colors: per label (default: COLORS in order);
    ratio_label: y-axis label of the ratio panels (default: "Ratio to <reference>").
    '''
    reference = reference or labels[0]
    names = names or {label: label for label in labels}
    colors = colors or {label: COLORS[idx % len(COLORS)] for idx, label in enumerate(labels)}
    kind, eff, pur = VERSIONS[suffix]
    column, xlabel, func = VARIABLES[variable]
    x = merged[column].values
    if func is not None: x = func(x)
    edges = np.linspace(np.min(x), np.max(x) * (1 + 1e-9), nbins + 1) # (so that the maximum is in the last bin)
    centers = (edges[:-1] + edges[1:]) / 2
    # (small horizontal offsets to separate the error bars)
    width = edges[1:] - edges[:-1]
    offsets = {label: (idx - (len(labels) - 1) / 2) * 0.06 * width for idx, label in enumerate(labels)}

    fig, axs = plt.subplots(2, 2, figsize=(12, 7), sharex=True, gridspec_kw={'height_ratios': [2, 1]})
    for icol, (col, label) in enumerate([(eff, 'Efficiency (w.r.t. energy in RecHits)'),
                                           (pur, 'Weighted average purity' if suffix == '' else 'Purity')]):
        ax, axd = axs[0, icol], axs[1, icol]
        means_ref, _ = binned_mean(x, merged[f'{col}_{reference}'].values, edges)
        for point in labels:
            means, errors = binned_mean(x, merged[f'{col}_{point}'].values, edges)
            ax.errorbar(centers + offsets[point], means, yerr=errors, marker='o', linestyle='-',
                        color=colors[point], label=names[point])
            if point == reference: continue
            diff = merged[f'{col}_{point}'].values - merged[f'{col}_{reference}'].values
            _, diff_errors = binned_mean(x, diff, edges)
            axd.errorbar(centers + offsets[point], means / means_ref, yerr=diff_errors / means_ref,
                         marker='o', linestyle='-', color=colors[point])
        axd.axhline(1, color='grey', linestyle=':')
        ax.set_ylabel(f'{label}\n({kind})')
        axd.set_ylabel(ratio_label or f'Ratio to {names[reference]}')
        axd.set_xlabel(xlabel)
        axd.set_xlim(edges[0], edges[-1])
        for a in [ax, axd]:
            for e in edges[1:-1]: a.axvline(e, color='lightgrey', linewidth=0.5, zorder=0)
        ax.grid(axis='y', alpha=0.3)
        axd.grid(axis='y', alpha=0.3)
    axs[0, 0].legend(loc='lower right')
    fig.suptitle(title, fontsize=10)
    savefig(fig, outputdir, f'dependence_{variable}{suffix}{figsuffix}')


def get_summary(merged, labels):
    '''Overall means per point (as in the metrics: unmatched truth particles have efficiency 0 and no purity).'''
    rows = []
    for label in labels:
        row = {'point': label, 'ntruth': len(merged)}
        for suffix, (_, eff, pur) in VERSIONS.items():
            row[eff] = np.nanmean(merged[f'{eff}_{label}'].values)
            row[pur] = np.nanmean(merged[f'{pur}_{label}'].values)
            row[f'metric{suffix or "_average"}'] = (row[eff] + row[pur]) / 2
        rows.append(row)
    return pd.DataFrame(rows)


def get_grid_points(griddir):
    '''(labels, efficiency directories) of the successful points of a grid scan output directory (named if possible).'''
    pointsfile = os.path.join(griddir, 'points.json')
    names = json.load(open(pointsfile)) if os.path.exists(pointsfile) else {}
    jobdirs = sorted([d for d in os.listdir(griddir) if d.startswith('job')],
                     key=lambda d: int(d[3:]) if d[3:].isdigit() else d)
    labels, effdirs = [], []
    for jobdir in jobdirs:
        if not job_is_ok(os.path.join(griddir, jobdir)):
            print(f'WARNING: {jobdir} did not finish successfully, skipping.')
            continue
        labels.append(names.get(jobdir, jobdir))
        effdirs.append(os.path.join(griddir, jobdir, 'efficiency'))
    return labels, effdirs


if __name__=='__main__':

    parser = argparse.ArgumentParser(description='Compare the metrics of a few parameter points vs. the truth kinematics')
    parser.add_argument('-i', '--inputdir', default=None,
        help='Grid scan output directory of a grid with explicit points (all successful points are compared)')
    parser.add_argument('-e', '--effdirs', default=None, nargs='+', help='Efficiency output directories (instead of -i)')
    parser.add_argument('-l', '--labels', default=None, nargs='+', help='Labels of the points (with -e)')
    parser.add_argument('-o', '--outputdir', required=True)
    parser.add_argument('-r', '--reference', default=None, help='Label of the reference point (default: the first one)')
    parser.add_argument('-t', '--truth_type', default=DEFAULT_TRUTH_TYPE,
        help=f'Truth object type (default: {DEFAULT_TRUTH_TYPE}; other types: plot names get the suffix _<truth type>)')
    parser.add_argument('--nbins', default=6, type=int, help='Number of (linear) bins (default: 6)')
    parser.add_argument('--title', default=None, help='Plot title (default: the input)')
    args = parser.parse_args()

    if (args.inputdir is None) == (args.effdirs is None): raise Exception('Provide either -i or -e.')
    if args.inputdir is not None:
        labels, effdirs = get_grid_points(args.inputdir)
    else:
        effdirs = args.effdirs
        labels = args.labels or [f'point{idx}' for idx in range(len(effdirs))]
        if len(labels) != len(effdirs): raise Exception('Provide one label per efficiency directory.')
    if args.reference is not None and args.reference not in labels:
        raise Exception(f'Reference {args.reference} not in the points {labels}.')
    print(f'Points: {dict(zip(labels, effdirs))}')

    check_event_identifiers(effdirs, args.truth_type)
    merged = merge_points([load_point_truth(effdir, args.truth_type) for effdir in effdirs], labels)
    os.makedirs(args.outputdir, exist_ok=True)
    summary = get_summary(merged, labels)
    print(summary.to_string(index=False))
    summary.to_csv(os.path.join(args.outputdir, f'summary_{args.truth_type}.csv'), index=False)
    merged.to_parquet(os.path.join(args.outputdir, f'truth_{args.truth_type}.parquet'), index=False)
    figsuffix = '' if args.truth_type == DEFAULT_TRUTH_TYPE else f'_{args.truth_type}'
    # (default title: the grid scan output directory name and the grid name, which identify the sample and the points)
    name = ('/'.join(os.path.normpath(args.inputdir).split(os.sep)[-2:]) if args.inputdir is not None else 'comparison')
    title = args.title or f'{name} ({args.truth_type}, {len(merged)} truth particles)'
    for variable in VARIABLES:
        for suffix in VERSIONS:
            plot_dependence(merged, labels, variable, args.nbins, title, suffix, args.outputdir,
                            figsuffix=figsuffix, reference=args.reference)
