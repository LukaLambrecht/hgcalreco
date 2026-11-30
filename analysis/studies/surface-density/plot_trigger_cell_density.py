# Plot the surface density (activated trigger cells per cm^2 per event) of the L1 HGCAL trigger cells at each layer,
# from the trigger cells stored by extract_trigger_cells.py (runs in seconds).
#
# Two stages of the trigger primitive generator: after the front-end processing (all trigger cells)
# and after the concentrator selection (the trigger cells sent to the back-end).
# Optionally with a minimum transverse energy in MIPs (--min_mipt, applied to both stages).
# Only the trigger layers have trigger cells (the odd CE-E layers and all CE-H layers).
# Radial bins, different per layer:
# - silicon: equal bins of about --rbin, exactly covering the active silicon range;
# - scintillator: one bin per ring of trigger cells (the rings are 4 to 11 cm apart, so that fixed bins give
#   empty bins and biased densities), with edges halfway between the (median) radii of neighbouring rings.
# Density = count in a bin / (2 * area of the bin) (both endcaps averaged, phi symmetry), averaged over events;
# the uncertainty is std / sqrt(number of events). The plots reuse the functions of plot_surface_density.py.
#
# Output (in the output directory):
# - layers/density_layer<i>.png (only with --per_layer): per trigger layer, the density (x-axis)
#   vs the distance from the beam line (y-axis), for both stages;
# - density_all_layers_<stage>.png: the density for all trigger layers overlaid
#   (rainbow colours from layer 1 in blue to the last layer in red);
# - density_map_<stage>.png: the density vs layer and distance from the beam line;
# - density.csv: the density per layer and radial bin (both stages, with uncertainties).
#
# Example: python3 plot_trigger_cell_density.py -i <output of extract_trigger_cells.py> -o <output dir>


import os
import sys
import argparse
import numpy as np
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.colors import LogNorm

thisdir = os.path.dirname(os.path.abspath(__file__))
sys.path.append(thisdir)

from surfacedensitytools import LAYERS, LAYER_Z, LAYER_RMIN, LAYER_RMAX, LAYER_SI_RMAX, LAYER_SC_RMIN
from surfacedensitytools import N_EE_LAYERS, ring_areas
from plot_surface_density import plot_layer, plot_all_layers

DEFAULT_INPUT = '/eos/home-l/llambrec/hgcalreco-data/surface-density/trigger_cells_NuGun_201X_D127_PU200.npz'

STAGES = ['vfe', 'concentrator']
STAGE_LABELS = {'vfe': 'After front-end', 'concentrator': 'After concentrator selection'}
STAGE_COLORS = {'vfe': 'black', 'concentrator': '#1f77b4'}
QUANTITY = 'Activated trigger cells'


def get_segments(data, rbin):
    '''
    Radial bins per layer: dict layer -> list of segments (region, bin edges, ring numbers),
    one segment for silicon (ring numbers None) and one for scintillator (if any).
    '''
    layer, r, ring = data['layer_vfe'], data['r_vfe'].astype(float), data['ring_vfe']
    segments = {}
    for l in LAYERS:
        mask = (layer == l)
        if not mask.any(): continue
        nbins = max(int(round((LAYER_SI_RMAX[l] - LAYER_RMIN[l]) / rbin)), 1)
        segments[l] = [('silicon', np.linspace(LAYER_RMIN[l], LAYER_SI_RMAX[l], nbins + 1), None)]
        if l not in LAYER_SC_RMIN: continue
        scmask = mask & (ring > 0)
        rings = np.unique(ring[scmask])
        centers = np.array([np.median(r[scmask & (ring == k)]) for k in rings])
        edges = np.concatenate([[LAYER_SC_RMIN[l]], (centers[1:] + centers[:-1]) / 2, [LAYER_RMAX[l]]])
        segments[l].append(('scintillator', edges, rings))
    return segments


def get_densities(data, stage, segments, min_mipt=0.):
    '''
    Mean density per event (per endcap) and its uncertainty for each segment:
    dict layer -> list of (mean, uncertainty), in the same order as the segments;
    and the mean number of trigger cells per event (both endcaps).
    '''
    offsets = data[f'event_offsets_{stage}']
    nevents = len(offsets) - 1
    event = np.repeat(np.arange(nevents), np.diff(offsets))
    layer, ring = data[f'layer_{stage}'], data[f'ring_{stage}']
    r, mipt = data[f'r_{stage}'].astype(float), data[f'mipPt_{stage}']
    densities, total = {}, 0
    for l in segments:
        densities[l] = []
        for region, edges, rings in segments[l]:
            mask = (layer == l) & (mipt >= min_mipt) & ((ring > 0) == (region == 'scintillator'))
            nbins = len(edges) - 1
            if region == 'scintillator': idx = np.searchsorted(rings, ring[mask])
            # (cells slightly outside the nominal silicon range are put in the first or last bin)
            else: idx = np.clip(np.searchsorted(edges, r[mask], side='right') - 1, 0, nbins - 1)
            counts = np.bincount(event[mask] * nbins + idx, minlength=nevents * nbins).reshape(nevents, nbins)
            total += counts.sum()
            per_event = counts / (2 * ring_areas(edges))[None, :]
            densities[l].append((per_event.mean(axis=0), per_event.std(axis=0) / np.sqrt(nevents)))
    return densities, total / nevents


def to_arrays(segments, values):
    '''
    Pack per-segment arrays into one array of shape (all LAYERS, radial bins), padded with nan
    and with a nan between the silicon and scintillator segments (to break the lines in the plots).
    values: dict layer -> list of arrays (one per segment).
    '''
    rows = []
    for l in LAYERS:
        row = []
        for value in values.get(l, []): row += list(value) + [np.nan]
        rows.append(row)
    out = np.full((len(LAYERS), max(len(row) for row in rows)), np.nan)
    for lidx, row in enumerate(rows): out[lidx, :len(row)] = row
    return out


def plot_map(segments, densities, outputfile, rmax):
    '''Density vs layer and radius, with different radial bins per layer (empty for layers without trigger cells).'''
    fig, ax = plt.subplots(figsize=(9, 6))
    values = np.concatenate([mean for l in densities for mean, _ in densities[l]])
    norm = LogNorm(vmin=values[values > 0].min(), vmax=values.max())
    for l in segments:
        for (_, edges, _), (mean, _) in zip(segments[l], densities[l]):
            mesh = ax.pcolormesh([l - 0.5, l + 0.5], edges, np.where(mean > 0, mean, np.nan)[:, None], norm=norm, cmap='viridis')
    cbar = fig.colorbar(mesh, ax=ax)
    cbar.set_label(f'{QUANTITY} per cm$^2$ per event', fontsize=14)
    cbar.ax.tick_params(labelsize=12)
    ax.axvline(N_EE_LAYERS + 0.5, color='#404040', linestyle='--', linewidth=1)
    ax.text(N_EE_LAYERS / 2 + 0.5, rmax * 0.97, 'CE-E', color='#404040', ha='center', va='top', fontsize=13)
    ax.text(N_EE_LAYERS + 2, rmax * 0.97, 'CE-H', color='#404040', ha='left', va='top', fontsize=13)
    ax.set_xlim(LAYERS[0] - 0.5, LAYERS[-1] + 0.5)
    ax.set_ylim(0, rmax)
    ax.set_xlabel('Layer', fontsize=14)
    ax.set_ylabel('Distance from the beam line (cm)', fontsize=14)
    ax.tick_params(axis='both', labelsize=12)
    fig.tight_layout()
    fig.savefig(outputfile)
    plt.close(fig)


if __name__=='__main__':

    parser = argparse.ArgumentParser(description='Plot the surface density of the L1 HGCAL trigger cells at each layer')
    parser.add_argument('-i', '--inputfile', default=DEFAULT_INPUT, help='Output of extract_trigger_cells.py')
    parser.add_argument('-o', '--outputdir', default=os.path.join(thisdir, 'output_trigger_cells'))
    parser.add_argument('--rmax', default=270., type=float, help='Maximum radius in cm (default: 270)')
    parser.add_argument('--rbin', default=5., type=float,
        help='Approximate width of the radial bins in silicon in cm (default: 5, i.e. larger than the trigger cells)')
    parser.add_argument('--min_mipt', default=0., type=float,
        help='Minimum transverse energy of the trigger cells in MIPs (default: 0)')
    parser.add_argument('--per_layer', default=False, action='store_true', help='Also make the plots per layer (slower)')
    args = parser.parse_args()
    outputdir = args.outputdir
    rmax = args.rmax

    data = np.load(args.inputfile)
    nevents = len(data['event_offsets_vfe']) - 1
    segments = get_segments(data, args.rbin)
    trigger_layers = list(segments.keys())
    densities, totals = {}, {}
    for stage in STAGES: densities[stage], totals[stage] = get_densities(data, stage, segments, min_mipt=args.min_mipt)
    print(f'{nevents} events, trigger cells per event (both endcaps): '
          + ', '.join(f'{stage} {totals[stage]:.0f}' for stage in STAGES) + f'; {len(trigger_layers)} trigger layers.')

    # arrays for plotting (bin centers; for the scintillator: the centers of the ring bins)
    r_centers = to_arrays(segments, {l: [(e[1:] + e[:-1]) / 2 for _, e, _ in segments[l]] for l in segments})
    arrays = {stage: tuple(to_arrays(segments, {l: [seg[i] for seg in densities[stage][l]] for l in segments})
                           for i in range(2)) for stage in STAGES}

    # common x-axis range (positive densities only)
    positive = np.concatenate([a[0][a[0] > 0] for a in arrays.values()])
    xlim = (positive.min() / 2, positive.max() * 2)

    os.makedirs(outputdir, exist_ok=True)
    if args.per_layer:
        os.makedirs(os.path.join(outputdir, 'layers'), exist_ok=True)
        for layer in trigger_layers:
            plot_layer(r_centers, arrays, LAYERS.index(layer), layer, os.path.join(outputdir, 'layers', f'density_layer{layer}.png'),
                xlim, rmax, nevents, categories=STAGES, labels=STAGE_LABELS, colors=STAGE_COLORS, quantity=QUANTITY)
        print(f'Created {len(trigger_layers)} figures in {os.path.join(outputdir, "layers")}')
    for stage in STAGES:
        plot_all_layers(r_centers, arrays[stage][0], LAYERS,
            os.path.join(outputdir, f'density_all_layers_{stage}.png'), xlim, rmax, nevents, quantity=QUANTITY)
        plot_map(segments, densities[stage], os.path.join(outputdir, f'density_map_{stage}.png'), rmax)

    # table
    rows = ['layer,z,region,r_low,r_high,' + ','.join(f'density_{stage},density_{stage}_err' for stage in STAGES)]
    for l in trigger_layers:
        for sidx, (region, edges, _) in enumerate(segments[l]):
            for ridx in range(len(edges) - 1):
                values = ','.join(f'{densities[stage][l][sidx][0][ridx]:.6g},{densities[stage][l][sidx][1][ridx]:.3g}' for stage in STAGES)
                rows.append(f'{l},{LAYER_Z[l]:.3f},{region},{edges[ridx]:.2f},{edges[ridx + 1]:.2f},{values}')
    with open(os.path.join(outputdir, 'density.csv'), 'w') as f: f.write('\n'.join(rows) + '\n')
    print(f'Created density_all_layers_<stage>.png, density_map_<stage>.png and density.csv in {outputdir}')
