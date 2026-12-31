# Make all flower plots and animations from the flower event files.
#
# Usage: python3 run_plots.py [--inputdir <dir>] [--steps lc rechits animations]
# Environment: only needs python3 with numpy, uproot, matplotlib and Pillow.
#              (all ROOT/CMSSW dependencies are absorbed into the previous step run_dump.py).
# Input: the flower event files made by run_dump.py (events_pu.root and events_nopu.root).
#        The expected file format is described in DATAFORMAT.md.
#
# The plots are written to output_plots/pu and output_plots/nopu, the animations to output_plots/animations.
# The animations are written as animated WebP and as GIF.


import os
import sys
import argparse
import subprocess
import flowerdata


# number of events per plot (per sample) and per animation
GROUP = {'pu': 1, 'nopu': 20}
GROUP_ANIMATION = 10

# random seed
# note: the LayerCluster and RecHit plots of the same sample use the same seed,
#       so that the plots of the same (group of) event(s) get the same colour map and viewing angles;
#       the samples with and without pileup use a different seed (seed and seed+1),
#       so that they get different colour maps and viewing angles.
#       the animations (without pileup) use seed+2+i for the i-th group of events
#       (one process per animation, so each needs its own seed to get different colour maps and viewing angles).
SEED = 42


def run(cmd, env=None):
    '''
    Run a command (list of arguments), and stop if it fails
    '''
    print('Running: ' + ' '.join(cmd), flush=True)
    subprocess.run(cmd, check=True, env=env)


def get_animation_python():
    '''
    Get the python executable, environment and file extension to use for the animations:
    the current python3 if it supports animated WebP, else the system python3 in a clean environment
    (outside CMSSW) if that does, else the current python3 with animated PNG.
    '''
    check = 'from PIL import features; import uproot, matplotlib; assert features.check("webp_anim")'
    if subprocess.run([sys.executable, '-c', check], capture_output=True).returncode == 0:
        return sys.executable, None, '.webp'
    env = {'HOME': os.environ.get('HOME', '/tmp'), 'PATH': '/usr/bin:/bin'}
    if os.path.exists('/usr/bin/python3') and \
       subprocess.run(['/usr/bin/python3', '-c', check], env=env, capture_output=True).returncode == 0:
        return '/usr/bin/python3', env, '.webp'
    print('WARNING: no python3 with animated WebP support found; writing animated PNG instead.')
    return sys.executable, None, '.png'


if __name__=='__main__':

    # read command line arguments
    thisdir = os.path.dirname(os.path.abspath(__file__))
    steps = ['lc', 'rechits', 'animations']
    parser = argparse.ArgumentParser(description='Make all flower plots and animations from the flower event files')
    parser.add_argument('--inputdir', default=os.path.join(thisdir, 'output_events'),
        help='Directory with the flower event files events_pu.root and events_nopu.root'
             ' (default: output_events next to this script, as written by run_dump.py)')
    parser.add_argument('--outputdir', default=os.path.join(thisdir, 'output_plots'),
        help='Output directory (default: output_plots next to this script)')
    parser.add_argument('--steps', default=steps, choices=steps, nargs='+',
        help='Which steps to run: LayerCluster plots, RecHit plots and/or animations (default: all)')
    args = parser.parse_args()

    # input files and seeds per sample
    inputfiles = {sample: os.path.join(args.inputdir, f'events_{sample}.root') for sample in ['pu', 'nopu']}
    seeds = {'pu': SEED, 'nopu': SEED + 1}
    for sample, inputfile in inputfiles.items():
        if not os.path.exists(inputfile):
            raise Exception(f'ERROR: input file {inputfile} not found; please run run_dump.py first.')

    # LayerCluster and RecHit plots with and without pileup
    for step, script in [('lc', 'plot_flower_lc.py'), ('rechits', 'plot_flower_rechits.py')]:
        if step not in args.steps: continue
        for sample in ['pu', 'nopu']:
            run([sys.executable, os.path.join(thisdir, script), '-i', inputfiles[sample],
                 '-o', os.path.join(args.outputdir, sample), '-g', str(GROUP[sample]), '--seed', str(seeds[sample])])

    # animations without pileup (truth -> RecHits -> reconstructed particles), one per group of events
    if 'animations' in args.steps:
        script = os.path.join(thisdir, 'plot_flower_animation.py')
        python, env, ext = get_animation_python()
        nevents = flowerdata.num_events(inputfiles['nopu'])
        for i, first in enumerate(range(1, nevents + 1, GROUP_ANIMATION)):
            last = min(first + GROUP_ANIMATION - 1, nevents)
            outputbase = os.path.join(args.outputdir, 'animations', f'flower_full_nopu_events{first}-{last}')
            run([python, script, '-m', 'full', '-i', inputfiles['nopu'],
                 '-e', str(first), '-n', str(last - first + 1), '-o', outputbase + ext, outputbase + '.gif',
                 '--seed', str(SEED + 2 + i)], env=env)
