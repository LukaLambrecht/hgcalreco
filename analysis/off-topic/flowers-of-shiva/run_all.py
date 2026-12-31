# Make all flower plots and animations, from the CMSSW samples to the final pictures.
#
# Usage: python3 run_all.py [--steps lc rechits animations]
# Environment: requires a CMSSW environment (for the first step), with custom HGCalCustomization packages
#              (see elsewhere in this repository).
#
# Runs the two steps in sequence (they can also be run separately):
# 1. run_dump.py: CMSSW job that writes one flat "flower event file" per sample to output_events
#    (all collections needed for the plots; the format is described in DATAFORMAT.md);
# 2. run_plots.py: makes the plots and animations from these files (no CMSSW or ROOT needed),
#    in output_plots. The --steps argument is passed to run_plots.py.


import os
import sys
import argparse
import subprocess


if __name__=='__main__':

    # read command line arguments
    steps = ['lc', 'rechits', 'animations']
    parser = argparse.ArgumentParser(description='Make all flower plots and animations (run_dump.py + run_plots.py)')
    parser.add_argument('--steps', default=steps, choices=steps, nargs='+',
        help='Which plotting steps to run: LayerCluster plots, RecHit plots and/or animations (default: all)')
    args = parser.parse_args()

    # run the dump and the plotting step
    thisdir = os.path.dirname(os.path.abspath(__file__))
    for cmd in [[sys.executable, os.path.join(thisdir, 'run_dump.py')],
                [sys.executable, os.path.join(thisdir, 'run_plots.py'), '--steps'] + args.steps]:
        print('Running: ' + ' '.join(cmd), flush=True)
        subprocess.run(cmd, check=True)
