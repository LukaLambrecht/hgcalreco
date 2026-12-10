import os
import sys
import random
import argparse
import numpy as np
from DataFormats.FWLite import Events

topdir = os.path.abspath(os.path.join(os.path.dirname(__file__), '../..'))
sys.path.append(topdir)

from tools.iotools import Reader
from tools.geometrytools import get_layercluster_layer
from tools.geometrytools import get_layercluster_zside
from tools.geometrytools import get_layercluster_subdetid
from flowertools import make_flower_plots


def read_event_data(collections):
    '''
    Collect position, energy and layer info of all layer clusters in tracksters of one event
    '''
    tracksters = collections['tracksters']
    layerclusters = collections['layerclusters']
    data = {key: [] for key in ['x', 'y', 'z', 'e', 'lc', 'tr', 'layer', 'zside', 'subdet']}
    for tr_idx, tr in enumerate(tracksters):
        for lc_idx in tr.vertices():
            lc = layerclusters[lc_idx]
            pos = lc.position()
            data['x'].append(pos.x())
            data['y'].append(pos.y())
            data['z'].append(pos.z())
            data['e'].append(lc.energy())
            data['lc'].append(lc_idx)
            data['tr'].append(tr_idx)
            data['layer'].append(get_layercluster_layer(lc, absolute_value=True))
            data['zside'].append(get_layercluster_zside(lc))
            data['subdet'].append(get_layercluster_subdetid(lc))
    return data


if __name__=='__main__':

    # read command line arguments
    parser = argparse.ArgumentParser(description='Make "flower" plots of trackster layer clusters')
    parser.add_argument('-i', '--inputfile', required=True,
        help='Input file (EDM format, with tracksters and layer clusters)')
    parser.add_argument('-o', '--outputdir', default='output_plots',
        help='Output directory for the plots (default: output_plots)')
    parser.add_argument('-n', '--nevents', default=-1, type=int,
        help='Maximum number of events to process (default: -1 = all)')
    parser.add_argument('-g', '--group', default=1, type=int,
        help='Number of events to combine in one plot (default: 1 = one plot per event;'
             ' 0 = all processed events in one plot)')
    parser.add_argument('--markersize', default=5, type=float,
        help='Marker size (default: 5)')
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
    args = parser.parse_args()
    if args.seed is not None: random.seed(args.seed)

    # other settings (hard-coded for now)
    # note: only tracksters and layer clusters are needed (no truth),
    #       so the truth collections in the baseline config are excluded.
    #       (if truth is ever needed, use the truth-graph particles, not caloparticles)
    input_config = os.path.join(topdir, 'configs/input_config_centralreco_baseline.json')
    exclude = ['caloparticles', 'simclusters']

    # make output dir
    if not os.path.exists(args.outputdir): os.makedirs(args.outputdir)

    # read events
    events = Events(args.inputfile)
    reader = Reader(input_config, exclude=exclude)

    # loop over events, collecting data per group of events
    event_counter = 0
    group_data = None
    group_start = 1
    def flush(group_data, first, last):
        tag = f'event{first}' if first == last else f'events{first}to{last}'
        make_flower_plots(np.array(group_data['x']), np.array(group_data['y']), np.array(group_data['z']),
                          np.array(group_data['layer']), args.outputdir, 'flower', tag,
                          markersize=args.markersize, xstretch=args.xstretch, zstretch=args.zstretch, cmap=args.cmap,
                          elev_range=args.elev_range, azim_range=args.azim_range,
                          transparent=(args.background == 'transparent'))
    for event in events:
        if args.nevents > 0 and event_counter >= args.nevents: break
        event_counter += 1
        print(f'Now running on event {event_counter}...')

        # read data for this event and add it to the current group
        event_data = read_event_data(reader.read_event(event))
        if group_data is None:
            group_data = event_data
            group_start = event_counter
        else:
            for key in group_data: group_data[key] += event_data[key]

        # make plots if the group is complete
        if args.group > 0 and event_counter - group_start + 1 >= args.group:
            flush(group_data, group_start, event_counter)
            group_data = None

    # make plots for the last (possibly incomplete) group
    if group_data is not None: flush(group_data, group_start, event_counter)
