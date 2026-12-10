# Plot the LayerClusters in the local neighbourhood of each signal truth particle,
# to visualize the effect of e.g. different CLUE parameters on individual showers.
#
# Input: the output of the HGCAL re-reco (see run-hgcal-reco) on a sample with the MC-truth graph,
# which contains the TICLCandidate to truth Branch associations (see analysis/efficiency/calculate_associations.py).
#
# Association (the same as in calculate_associations.py, for the given truth level, default "signal"):
# each TICLCandidate is matched to the truth particle with which it has the highest purity;
# the LayerClusters of the TICLCandidates matched to a signal truth particle are its "associated" LayerClusters.
#
# Neighbourhood: all LayerClusters are projected along their line from the interaction point onto the HGCAL front face
# (|z| = Z_REF), so that the region does not grow with depth along the shower; the region is the bounding box
# of the associated LayerClusters in these projected coordinates, enlarged by a margin (--margin),
# within the layer range (z range) of the associated LayerClusters, in the same endcap.
#
# Output per signal truth particle (event<i>_truth<id>_<suffix>.png, three panels: x vs z, y vs z, and the projected
# transverse view; marker area proportional to the LayerCluster energy):
# - "associated": only the associated LayerClusters, coloured per matched TICLCandidate
#   (ordered by decreasing efficiency, i.e. the primary TICLCandidate first);
# - "all": all LayerClusters in the neighbourhood, with the not-associated ones coloured by whether they are part
#   of another TICLCandidate or of no TICLCandidate at all.
# The file names only depend on the event index and the truth particle, so that the plots for different
# re-reco settings on the same events can be compared directly.
#
# With --metrics_only, no plots are made; instead the per-particle quantities of the hyperopt metrics
# (see tools/hgcalrecotools.py::extract_tc_metric) are written to <output dir>/metrics.csv and their averages printed,
# including the truth particles without a matched TICLCandidate (efficiency 0, purity not defined),
# to cross-check the values shown on the plots against the hyperopt results (use -n -1 for all events).
#
# Example: python3 plot_truth_neighbourhood.py -i <re-reco output> -o <output dir> -n 3


import os
import sys
import json
import argparse
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from DataFormats.FWLite import Events

thisdir = os.path.dirname(os.path.abspath(__file__))
topdir = os.path.abspath(os.path.join(thisdir, '..'))
sys.path.append(topdir)

from tools.iotools import Reader
from tools.truthbranchtools import get_level_partition, prune_truth, get_ticl_candidate_matrices
from tools.truthbranchtools import get_truth_rechit_energies
from tools.tcassociationtools import get_mapping as get_tc_mapping
from tools.tcassociationtools import get_all_ticl_candidate_trackster_indices


# |z| (cm) of the HGCAL front face (first layer), onto which the LayerClusters are projected
Z_REF = 322.161
# |z| (cm) between the last CE-E layer (361.1) and the first CE-H layer (368.0), shown as a line in the plots
Z_CEE_CEH = 364.5

# categorical colours for the matched TICLCandidates (fixed order, never cycled)
TC_COLORS = ['#2a78d6', '#eb6834', '#1baf7a', '#eda100', '#e87ba4', '#008300', '#6250d6']
TC_OTHER_COLOR = '#17becf'    # matched TICLCandidates beyond the number of colours (distinct from the greys)
OTHER_TC_COLOR = '#8c8c8c'    # LayerClusters in a TICLCandidate not matched to this truth particle
NO_TC_COLOR = '#d0d0d0'       # LayerClusters in no TICLCandidate

PDG_NAMES = {211: 'π+', -211: 'π−', 111: 'π0', 22: 'γ', 11: 'e−', -11: 'e+', 13: 'μ−', -13: 'μ+',
    2112: 'n', 2212: 'p', 321: 'K+', -321: 'K−', 130: 'K0L'}


def get_tc_layerclusters(tc_ts_indices, tracksters):
    '''The LayerCluster indices of each TICLCandidate (via its Tracksters): list of arrays, one per TICLCandidate.'''
    return [np.unique(np.array([int(lc_idx) for ts_idx in ts_indices for lc_idx in tracksters[ts_idx].vertices()],
                               dtype=int)) for ts_indices in tc_ts_indices]


def project(x, y, z):
    '''Project positions along the line from the interaction point onto the plane |z| = Z_REF.'''
    scale = Z_REF / np.abs(z)
    return x * scale, y * scale


def plot_neighbourhood(lcs, mask, colors, handles, title, outputfile, limits):
    '''
    Three panels (x vs z, y vs z, projected x vs projected y) of the LayerClusters in mask,
    with the given colour per LayerCluster; larger LayerClusters are drawn on top.
    lcs: dict with arrays x, y, z, u, v (projected), e; limits: dict with the axis ranges.
    '''
    ids = np.nonzero(mask)[0]
    ids = ids[np.argsort(lcs['e'][ids])]
    emax = np.amax(lcs['e'][mask]) if np.any(mask) else 1.
    sizes = np.clip(150 * lcs['e'] / emax, 4, None)
    fig, axs = plt.subplots(1, 3, figsize=(17, 5.2), gridspec_kw={'width_ratios': [1.3, 1.3, 1]})
    panels = [('z', 'x', 'z [cm]', 'x [cm]'), ('z', 'y', 'z [cm]', 'y [cm]'),
              ('u', 'v', f'x projected to |z| = {Z_REF:.0f} cm [cm]', f'y projected to |z| = {Z_REF:.0f} cm [cm]')]
    for ax, (cx, cy, lx, ly) in zip(axs, panels):
        ax.scatter(lcs[cx][ids], lcs[cy][ids], s=sizes[ids], c=[colors[i] for i in ids],
            alpha=0.85, linewidths=0.3, edgecolors='white')
        ax.set_xlim(limits[cx]); ax.set_ylim(limits[cy])
        ax.set_xlabel(lx, fontsize=12); ax.set_ylabel(ly, fontsize=12)
        ax.tick_params(labelsize=10)
        ax.grid(color='#e8e8e8', linewidth=0.6); ax.set_axisbelow(True)
        if cx == 'z':
            zline = Z_CEE_CEH * np.sign(np.mean(limits['z']))
            if limits['z'][0] < zline < limits['z'][1]:
                ax.axvline(zline, color='#7f7f7f', linestyle='--', linewidth=0.8)
                # CE-E is always closer to the interaction point, i.e. on the right for negative z
                label = 'CE-E | CE-H' if zline > 0 else 'CE-H | CE-E'
                ax.text(zline, 1.01, label, transform=ax.get_xaxis_transform(), ha='center', va='bottom',
                        fontsize=9, color='#5f5f5f')
    axs[2].set_aspect('equal', adjustable='box')
    axs[2].legend(handles=handles, loc='center left', bbox_to_anchor=(1.03, 0.5), frameon=False, fontsize=10)
    fig.suptitle(title, fontsize=13)
    fig.tight_layout()
    fig.savefig(outputfile, dpi=130, bbox_inches='tight')
    plt.close(fig)


if __name__=='__main__':

    parser = argparse.ArgumentParser(description='Plot the LayerClusters in the neighbourhood of each signal truth particle')
    parser.add_argument('-i', '--inputfile', required=True, help='Re-reco output file (with the truth graph associations)')
    parser.add_argument('-o', '--outputdir', default=os.path.join(thisdir, 'output'))
    parser.add_argument('-n', '--nevents', default=3, type=int, help='Number of events (from the start of the file; default: 3; -1 for all)')
    parser.add_argument('--events', default=None, type=int, nargs='+', help='Event indices to plot (instead of -n)')
    parser.add_argument('--level', default='signal', help='Truth level of the truth particles (default: signal)')
    parser.add_argument('--margin', default=5., type=float,
        help='Margin (cm, in the projected transverse coordinates) around the associated LayerClusters (default: 5)')
    parser.add_argument('--metrics_only', default=False, action='store_true',
        help='No plots; write the per-particle metric quantities to <outputdir>/metrics.csv and print their averages')
    args = parser.parse_args()
    os.makedirs(args.outputdir, exist_ok=True)
    metric_rows = []

    input_configs = [os.path.join(topdir, f'configs/input_config_customreco_{name}.json')
                     for name in ['baseline', 'ticl', 'truth_associations']]
    reader = Reader(input_configs, exclude=['caloparticles', 'simclusters', 'tracksters'])
    events_to_plot = set(args.events) if args.events is not None else (None if args.nevents < 0 else set(range(args.nevents)))

    for event_idx, event in enumerate(Events(args.inputfile)):
        if events_to_plot is not None:
            if event_idx > max(events_to_plot): break
            if event_idx not in events_to_plot: continue
        collections = reader.read_event(event)
        # event number (from the event itself), to match events between outputs in which the event order differs
        # (e.g. multi-threaded re-recos, see analysis/tools/compositiontools.py::read_metrics_parquet)
        event_number = int(event.eventAuxiliary().event())

        # LayerClusters (positions, energies) and their TICLCandidate membership
        layerclusters = collections['layerclusters']
        nlc = len(layerclusters)
        lcs = {
            'x': np.array([lc.position().x() for lc in layerclusters]),
            'y': np.array([lc.position().y() for lc in layerclusters]),
            'z': np.array([lc.position().z() for lc in layerclusters]),
            'e': np.array([lc.energy() for lc in layerclusters]),
        }
        lcs['u'], lcs['v'] = project(lcs['x'], lcs['y'], lcs['z'])
        ticlcandidates = collections['ticlcandidates_merge']
        tc_ts_indices = get_all_ticl_candidate_trackster_indices(ticlcandidates)
        tc_lcs = get_tc_layerclusters(tc_ts_indices, collections['tracksters_merge'])
        in_any_tc = np.zeros(nlc, dtype=bool)
        for lc_ids in tc_lcs: in_any_tc[lc_ids] = True

        # truth particles and TICLCandidate matching (as in calculate_associations.py)
        truth, selected = get_level_partition(collections['truthgraph'], args.level)
        truth, selected = prune_truth(truth, selected, collections['tctobranch_branchids'])
        # efficiency normalized to the truth particle's energy in all RecHits (as used in the hyperopt metric)
        truth_energies = get_truth_rechit_energies(truth,
            collections['lctobranch_lcids'], collections['lctobranch_branchids'], collections['lctobranch_sharedenergy'],
            collections['branchtolc_branchids'], collections['branchtolc_lcids'], collections['branchtolc_sharedenergyfraction'])
        pur_matrix, eff_matrices = get_ticl_candidate_matrices(ticlcandidates, tc_ts_indices,
            collections['tctobranch_tsids'], collections['tctobranch_branchids'],
            collections['tctobranch_sharedenergy'], truth, truth_energies)
        eff_tc_matrix, rechits_factor = eff_matrices['rechits']
        eff_matrix = eff_tc_matrix * rechits_factor[:, np.newaxis]
        truth_to_tc, _ = get_tc_mapping(pur_matrix, threshold=1e-12, exclude_empty=True,
                                        candidate_constituents=tc_ts_indices)
        print(f'Event {event_idx}: {nlc} LayerClusters, {len(ticlcandidates)} TICLCandidates,'
              f' {len(selected)} {args.level} truth particles')

        for truth_idx in selected:
            t = truth[int(truth_idx)]
            name = PDG_NAMES.get(t.pdgId(), str(t.pdgId()))
            # matched TICLCandidates, ordered by decreasing efficiency (primary first)
            tc_ids = sorted((int(tc) for tc in truth_to_tc[int(truth_idx)]), key=lambda tc: -eff_matrix[truth_idx, tc])
            if len(tc_ids) == 0:
                metric_rows.append({'event': event_idx, 'event_number': event_number, 'truth_index': int(truth_idx), 'particle_id': t.id, 'ntc': 0,
                    'pur_all': np.nan, 'eff_sum_rechits': 0., 'pur_primary': np.nan, 'eff_primary_rechits': 0.})
                print(f'  truth particle {t.id} ({name}, {t.energy():.1f} GeV): no matched TICLCandidate, skipping.')
                continue
            # summary for this truth particle, as in the hyperopt metric (see tools/hgcalrecotools.py::extract_tc_metric):
            # combined purity = raw-energy-weighted average purity of the matched TICLCandidates,
            # efficiency = sum over the matched TICLCandidates (normalized to the truth particle's RecHit energy)
            weights = np.array([max(ticlcandidates[tc].rawEnergy(), 0.) for tc in tc_ids])
            purities = np.array([pur_matrix[truth_idx, tc] for tc in tc_ids])
            pur_all = np.sum(purities * weights) / np.sum(weights) if np.sum(weights) > 0 else np.nan
            eff_sum = np.sum([eff_matrix[truth_idx, tc] for tc in tc_ids])
            summary = f'Weighted average purity {pur_all:.3f}, efficiency (w.r.t. energy in RecHits) {eff_sum:.3f}'
            metric_rows.append({'event': event_idx, 'event_number': event_number, 'truth_index': int(truth_idx), 'particle_id': t.id, 'ntc': len(tc_ids),
                'pur_all': pur_all, 'eff_sum_rechits': eff_sum,
                'pur_primary': pur_matrix[truth_idx, tc_ids[0]], 'eff_primary_rechits': eff_matrix[truth_idx, tc_ids[0]]})
            if args.metrics_only: continue

            # associated LayerClusters, each assigned to the first (highest efficiency) matched TICLCandidate
            assigned_tc = np.full(nlc, -1)
            for tc in reversed(tc_ids): assigned_tc[tc_lcs[tc]] = tc
            associated = (assigned_tc >= 0)

            # neighbourhood
            side = np.sign(np.median(lcs['z'][associated]))
            margin = args.margin
            umin, umax = lcs['u'][associated].min() - margin, lcs['u'][associated].max() + margin
            vmin, vmax = lcs['v'][associated].min() - margin, lcs['v'][associated].max() + margin
            zmin, zmax = lcs['z'][associated].min(), lcs['z'][associated].max()
            region = ((lcs['z'] * side > 0) & (lcs['z'] >= zmin - 0.5) & (lcs['z'] <= zmax + 0.5)
                      & (lcs['u'] >= umin) & (lcs['u'] <= umax) & (lcs['v'] >= vmin) & (lcs['v'] <= vmax))
            limits = {'z': (zmin - 3, zmax + 3), 'u': (umin, umax), 'v': (vmin, vmax),
                      'x': (min(lcs['x'][region].min(), umin) - 2, max(lcs['x'][region].max(), umax) + 2),
                      'y': (min(lcs['y'][region].min(), vmin) - 2, max(lcs['y'][region].max(), vmax) + 2)}

            # colours and legend entries
            tc_color = {tc: (TC_COLORS[i] if i < len(TC_COLORS) else TC_OTHER_COLOR) for i, tc in enumerate(tc_ids)}
            colors = np.array([tc_color[assigned_tc[i]] if associated[i]
                               else (OTHER_TC_COLOR if in_any_tc[i] else NO_TC_COLOR) for i in range(nlc)])
            handles = []
            for i, tc in enumerate(tc_ids):
                if i == len(TC_COLORS):
                    nmore = np.sum(np.isin(assigned_tc, tc_ids[i:]))
                    handles.append(Line2D([], [], marker='o', linestyle='', color=TC_OTHER_COLOR, markersize=8,
                        label=f'{len(tc_ids) - i} more matched TICLCandidates ({nmore} LCs)'))
                    break
                sel = (assigned_tc == tc)
                handles.append(Line2D([], [], marker='o', linestyle='', color=tc_color[tc], markersize=8,
                    label=(f'{"Primary TICLCandidate" if i == 0 else "TICLCandidate"} ({np.sum(sel)} LC{"s" if np.sum(sel) != 1 else ""})\n'
                           f'   purity {pur_matrix[truth_idx, tc]:.2f}, efficiency {eff_matrix[truth_idx, tc]:.2f}')))
            others = [(OTHER_TC_COLOR, 'in other TICLCandidates', region & ~associated & in_any_tc),
                      (NO_TC_COLOR, 'in no TICLCandidate', region & ~associated & ~in_any_tc)]
            handles_all = handles + [Line2D([], [], marker='o', linestyle='', color=c, markersize=8, label=label)
                                     for c, label, _ in others]

            title = (f'{name} (pT = {t.pt():.1f} GeV, η = {t.eta():.2f}, E = {t.energy():.1f} GeV),'
                     f' {len(tc_ids)} matched TICLCandidate{"s" if len(tc_ids) > 1 else ""}\n{summary}')
            base = os.path.join(args.outputdir, f'event{event_idx}_truth{t.id}')
            plot_neighbourhood(lcs, associated, colors, handles,
                title + f'\nAssociated LayerClusters ({np.sum(associated)}, {np.sum(lcs["e"][associated]):.1f} GeV)',
                base + '_associated.png', limits)
            plot_neighbourhood(lcs, region, colors, handles_all,
                title + '\nAll LayerClusters in the neighbourhood', base + '_all.png', limits)
            print(f'  truth particle {t.id} ({name}, pT {t.pt():.1f} GeV, E {t.energy():.1f} GeV, eta {t.eta():.2f}): {summary};'
                  f' {len(tc_ids)} matched TICLCandidates, {np.sum(associated)} associated LayerClusters,'
                  f' {np.sum(region)} in the neighbourhood -> {base}_*.png')

    # summary of the per-particle metric quantities
    df = pd.DataFrame(metric_rows)
    if args.metrics_only:
        df.to_csv(os.path.join(args.outputdir, 'metrics.csv'), index=False)
    if len(df) > 0:
        print(f'{len(df)} truth particles in {df["event"].nunique()} events ({np.sum(df["ntc"] == 0)} without matched TICLCandidate):')
        for kind, pur, eff in [('all TICLCandidates', 'pur_all', 'eff_sum_rechits'),
                               ('primary TICLCandidate', 'pur_primary', 'eff_primary_rechits')]:
            mpur, meff = np.nanmean(df[pur]), np.mean(df[eff])
            print(f'  {kind}: mean purity {mpur:.6f}, mean efficiency {meff:.6f}, metric {(mpur + meff) / 2:.6f}')
