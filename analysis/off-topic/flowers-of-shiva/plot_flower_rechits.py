# Make "flower" plots of RecHits, in the same style as plot_flower.py (which uses LayerClusters).
# Input: the output file of the HGCalRecHitDumper
# (see cmssw_packages/HGCalCustomization/RecHitDumper/README.md),
# read with uproot, so no CMSSW environment is needed for this script itself.

import os
import random
import argparse
import numpy as np
import uproot
from flowertools import make_flower_plots


if __name__=='__main__':

    # read command line arguments
    parser = argparse.ArgumentParser(description='Make "flower" plots of RecHits (from the HGCalRecHitDumper output)')
    parser.add_argument('-i', '--inputfile', required=True,
        help='Input file (output of the HGCalRecHitDumper)')
    parser.add_argument('-o', '--outputdir', default='output_plots',
        help='Output directory for the plots (default: output_plots)')
    parser.add_argument('-n', '--nevents', default=-1, type=int,
        help='Maximum number of events to process (default: -1 = all)')
    parser.add_argument('-g', '--group', default=1, type=int,
        help='Number of events to combine in one plot (default: 1 = one plot per event;'
             ' 0 = all processed events in one plot)')
    parser.add_argument('-s', '--selection', default='all', choices=['all', 'layerclusters', 'tracksters'],
        help='Which RecHits to plot: all (default), only those in LayerClusters, or only those in Tracksters')
    parser.add_argument('--min-energy', default=0., type=float,
        help='Minimum RecHit energy in GeV (default: 0)')
    parser.add_argument('--markersize', default=1.5, type=float,
        help='Marker size (default: 1.5; smaller than for LayerClusters, as there are many more RecHits)')
    parser.add_argument('--xstretch', default=1.5, type=float,
        help='Stretch factor of the x-axis in the 3D plot, for more depth (default: 1.5)')
    parser.add_argument('--zstretch', default=0.6, type=float,
        help='Stretch factor of the z-axis in the 3D plot, relative to equal scale with y (default: 0.6)')
    parser.add_argument('--cmap', default=None,
        help='Colour map to use for all plots (default: a random one per plot, from all matplotlib colour maps except cyclic, diverging and discrete ones)')
    parser.add_argument('--elev-range', default=[10, 60], type=float, nargs=2,
        help='Range of the (random) elevation angle in degrees of the 3D plot'
             ' (0 = side view with the z-axis pointing upward, 90 = top view; default: 10 60)')
    parser.add_argument('--azim-range', default=[-90, 90], type=float, nargs=2,
        help='Range of the (random) azimuthal angle in degrees of the 3D plot'
             ' (rotation around the z-axis; default: -90 90)')
    parser.add_argument('--background', default='transparent', choices=['transparent', 'white'],
        help='Background of the plots (default: transparent)')
    parser.add_argument('--seed', default=None, type=int,
        help='Random seed for the colour map and viewing angle choice (default: none, i.e. different on every run)')
    parser.add_argument('--treename', default='dumper/rechits',
        help='Name of the TTree in the input file (default: dumper/rechits)')
    args = parser.parse_args()
    if args.seed is not None: random.seed(args.seed)

    # make output dir
    if not os.path.exists(args.outputdir): os.makedirs(args.outputdir)

    # read the input tree
    branches = ['x', 'y', 'z', 'energy', 'layer', 'lc_index', 'trackster_index']
    tree = uproot.open(args.inputfile)[args.treename]
    nevents = tree.num_entries if args.nevents < 0 else min(args.nevents, tree.num_entries)
    events = tree.arrays(branches, entry_stop=nevents, library='np')

    # define groups of events (as lists of event indices)
    group = args.group if args.group > 0 else nevents
    groups = [list(range(start, min(start + group, nevents))) for start in range(0, nevents, group)]

    # loop over groups of events
    for indices in groups:
        first, last = indices[0] + 1, indices[-1] + 1
        tag = f'event{first}' if first == last else f'events{first}to{last}'
        print(f'Now running on {tag}...')

        # concatenate RecHits of the events in this group and apply selection
        data = {b: np.concatenate([events[b][i] for i in indices]) for b in branches}
        mask = (data['energy'] >= args.min_energy)
        if args.selection == 'layerclusters': mask &= (data['lc_index'] >= 0)
        if args.selection == 'tracksters': mask &= (data['trackster_index'] >= 0)
        data = {b: v[mask] for b, v in data.items()}

        # make plots
        make_flower_plots(data['x'], data['y'], data['z'], data['layer'], args.outputdir, 'flower_rechits', tag,
                          markersize=args.markersize, xstretch=args.xstretch, zstretch=args.zstretch, cmap=args.cmap,
                          elev_range=args.elev_range, azim_range=args.azim_range,
                          transparent=(args.background == 'transparent'))
