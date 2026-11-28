# Plot the surface density (trigger cells per cm^2 per event) of the L1 HGCAL trigger cells at each layer,
# from the trigger cells stored by extract_trigger_cells.py (runs in seconds).
#
# Two stages of the trigger primitive generator: after the front-end processing (all trigger cells)
# and after the concentrator selection (the trigger cells sent to the back-end).
# Optionally with a minimum transverse energy in MIPs (--min_mipt, applied to both stages).
# Only the trigger layers have trigger cells (the odd CE-E layers and all CE-H layers).
# Density = count in a ring / (2 * active area of the ring) (both endcaps averaged, phi symmetry), averaged over events;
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

thisdir = os.path.dirname(os.path.abspath(__file__))
sys.path.append(thisdir)

from surfacedensitytools import LAYERS, LAYER_Z
from plot_surface_density import get_density, plot_layer, plot_all_layers, plot_map

DEFAULT_INPUT = '/eos/home-l/llambrec/hgcalreco-data/surface-density/trigger_cells_NuGun_201X_D127_PU200.npz'

STAGES = ['vfe', 'concentrator']
STAGE_LABELS = {'vfe': 'After front-end', 'concentrator': 'After concentrator selection'}
STAGE_COLORS = {'vfe': 'black', 'concentrator': '#1f77b4'}
QUANTITY = 'Trigger cells'


def get_counts(data, stage, r_edges, min_mipt=0.):
    '''
    Number of trigger cells per event, layer (all LAYERS) and radial bin, summed over both endcaps,
    as an array of shape (events, layers, radial bins).
    '''
    offsets = data[f'event_offsets_{stage}']
    nevents = len(offsets) - 1
    event = np.repeat(np.arange(nevents), np.diff(offsets))
    layer = data[f'layer_{stage}'].astype(int)
    r = data[f'r_{stage}'].astype(float)
    mipt = data[f'mipPt_{stage}'].astype(float)
    nbins, nlayers = len(r_edges) - 1, len(LAYERS)
    lidx = np.searchsorted(LAYERS, layer)
    rbin = np.searchsorted(r_edges, r, side='right') - 1
    mask = (layer > 0) & (rbin >= 0) & (rbin < nbins) & (mipt >= min_mipt)
    flat = (event[mask] * nlayers + lidx[mask]) * nbins + rbin[mask]
    return np.bincount(flat, minlength=nevents * nlayers * nbins).reshape(nevents, nlayers, nbins)


if __name__=='__main__':

    parser = argparse.ArgumentParser(description='Plot the surface density of the L1 HGCAL trigger cells at each layer')
    parser.add_argument('-i', '--inputfile', default=DEFAULT_INPUT, help='Output of extract_trigger_cells.py')
    parser.add_argument('-o', '--outputdir', default=os.path.join(thisdir, 'output_trigger_cells'))
    parser.add_argument('--rmax', default=270., type=float, help='Maximum radius in cm (default: 270)')
    parser.add_argument('--rbin', default=5., type=float,
        help='Width of the radial bins in cm (default: 5, i.e. larger than the trigger cells)')
    parser.add_argument('--min_mipt', default=0., type=float,
        help='Minimum transverse energy of the trigger cells in MIPs (default: 0)')
    parser.add_argument('--per_layer', default=False, action='store_true', help='Also make the plots per layer (slower)')
    args = parser.parse_args()
    outputdir = args.outputdir
    rmax = args.rmax

    data = np.load(args.inputfile)
    nevents = len(data['event_offsets_vfe']) - 1
    r_edges = np.arange(0., args.rmax + args.rbin / 2, args.rbin)
    r_centers = (r_edges[1:] + r_edges[:-1]) / 2
    counts = {stage: get_counts(data, stage, r_edges, min_mipt=args.min_mipt) for stage in STAGES}
    densities = {stage: get_density(counts[stage], r_edges) for stage in STAGES}
    trigger_layers = [layer for lidx, layer in enumerate(LAYERS) if counts['vfe'][:, lidx].sum() > 0]
    print(f'{nevents} events, trigger cells per event (both endcaps): '
          + ', '.join(f'{stage} {counts[stage].sum() / nevents:.0f}' for stage in STAGES)
          + f'; {len(trigger_layers)} trigger layers.')

    # common x-axis range (positive densities only)
    positive = np.concatenate([d[0][d[0] > 0] for d in densities.values()])
    xlim = (positive.min() / 2, positive.max() * 2)

    os.makedirs(outputdir, exist_ok=True)
    if args.per_layer:
        os.makedirs(os.path.join(outputdir, 'layers'), exist_ok=True)
        for lidx, layer in enumerate(LAYERS):
            if layer not in trigger_layers: continue
            plot_layer(r_centers, densities, lidx, layer, os.path.join(outputdir, 'layers', f'density_layer{layer}.png'),
                xlim, rmax, nevents, categories=STAGES, labels=STAGE_LABELS, colors=STAGE_COLORS, quantity=QUANTITY)
        print(f'Created {len(trigger_layers)} figures in {os.path.join(outputdir, "layers")}')
    for stage in STAGES:
        # (layers without trigger cells have no curve and an empty column in the map)
        plot_all_layers(r_centers, densities[stage][0], LAYERS,
            os.path.join(outputdir, f'density_all_layers_{stage}.png'), xlim, rmax, nevents, quantity=QUANTITY)
        plot_map(r_edges, densities[stage][0], LAYERS,
            os.path.join(outputdir, f'density_map_{stage}.png'), rmax, nevents, quantity=QUANTITY)

    # table (trigger layers only)
    rows = ['layer,z,r_low,r_high,' + ','.join(f'density_{stage},density_{stage}_err' for stage in STAGES)]
    for lidx, layer in enumerate(LAYERS):
        if layer not in trigger_layers: continue
        for ridx in range(len(r_centers)):
            values = ','.join(f'{densities[stage][0][lidx, ridx]:.6g},{densities[stage][1][lidx, ridx]:.3g}' for stage in STAGES)
            rows.append(f'{layer},{LAYER_Z[layer]:.3f},{r_edges[ridx]:g},{r_edges[ridx + 1]:g},{values}')
    with open(os.path.join(outputdir, 'density.csv'), 'w') as f: f.write('\n'.join(rows) + '\n')
    print(f'Created density_all_layers_<stage>.png, density_map_<stage>.png and density.csv in {outputdir}')
