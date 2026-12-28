# Make all flower plots and animations
#
# Usage: python3 run_all.py [--steps lc rechits animations] (with a CMSSW environment set up, i.e. after cmsenv
# in the CMSSW area where the HGCalCustomization packages are compiled; needed for the LayerCluster, RecHit and
# truth hit dumpers, the plotting scripts themselves only read the flat ntuples produced by the dumpers).
# The plots are written to output_plots/pu and output_plots/nopu, the animations to output_plots/animations
# (next to this script).
# The animations are written as animated WebP and as GIF (e.g. for Google Slides, which does not support WebP).
# They are made with the system python3 (/usr/bin/python3), since the Pillow version in CMSSW does not support WebP;
# if the system python3 does not support it either, they are written as animated PNG (and GIF) with the CMSSW
# python3 instead.


import os
import sys
import argparse
import tempfile
import subprocess


def run(cmd, env=None):
    '''
    Run a command (list of arguments), and stop if it fails
    '''
    print('Running: ' + ' '.join(cmd), flush=True)
    subprocess.run(cmd, check=True, env=env)


def get_animation_python():
    '''
    Get the python executable, environment and file extension to use for the animations:
    the system python3 in a clean environment (outside CMSSW) if it supports animated WebP,
    else the current (CMSSW) python3 with animated PNG.
    '''
    env = {'HOME': os.environ.get('HOME', '/tmp'), 'PATH': '/usr/bin:/bin'}
    cmd = ['/usr/bin/python3', '-c', 'from PIL import features; import uproot, matplotlib;'
           ' assert features.check("webp_anim")']
    if os.path.exists(cmd[0]) and subprocess.run(cmd, env=env, capture_output=True).returncode == 0:
        return '/usr/bin/python3', env, '.webp'
    print('WARNING: the system python3 does not support animated WebP; writing animated PNG instead.')
    return sys.executable, None, '.png'


def dump_layerclusters(inputfile, outputfile, nevents):
    '''
    Dump the LayerClusters into a flat ntuple with the HGCalLayerClusterDumper (needed for the LayerCluster plots)
    '''
    cfg = os.path.join(topdir, 'cmssw_packages/HGCalCustomization/LayerClusterDumper/python/dump_layerclusters_cfg.py')
    run(['cmsRun', cfg, f'inputFiles=file:{inputfile}', f'outputFile={outputfile}', f'maxEvents={nevents}'])


def dump_rechits(inputfile, outputfile, nevents):
    '''
    Dump the RecHits with their positions with the HGCalRecHitDumper (needed for the RecHit plots)
    '''
    cfg = os.path.join(topdir, 'cmssw_packages/HGCalCustomization/RecHitDumper/python/dump_rechits_cfg.py')
    run(['cmsRun', cfg, f'inputFiles=file:{inputfile}', f'outputFile={outputfile}', f'maxEvents={nevents}'])


def dump_truthhits(inputfile, outputfile, nevents):
    '''
    Dump the truth Branches and their hits with the HGCalTruthHitDumper (needed for the animations)
    '''
    cfg = os.path.join(topdir, 'cmssw_packages/HGCalCustomization/TruthHitDumper/python/dump_truthhits_cfg.py')
    run(['cmsRun', cfg, f'inputFiles=file:{inputfile}', f'outputFile={outputfile}', f'maxEvents={nevents}'])


if __name__=='__main__':

    # read command line arguments
    steps = ['lc', 'rechits', 'animations']
    parser = argparse.ArgumentParser(description='Make all flower plots and animations')
    parser.add_argument('--steps', default=steps, choices=steps, nargs='+',
        help='Which steps to run: LayerCluster plots, RecHit plots and/or animations (default: all)')
    args = parser.parse_args()

    # set paths
    thisdir = os.path.dirname(os.path.abspath(__file__))
    topdir = os.path.abspath(os.path.join(thisdir, '../../..'))
    outputdir = os.path.join(thisdir, 'output_plots')

    # check environment
    if 'CMSSW_BASE' not in os.environ:
        raise Exception('ERROR: no CMSSW environment found; please run cmsenv first.')

    # set input files
    sampledir = '/eos/user/l/llambrec/hgcalreco-data/production'
    inputfile_pu = os.path.join(sampledir, 'MultiPion10_Pt1to50_201X_D127_PU200/file_0.root')
    inputfile_nopu = os.path.join(sampledir, 'MultiPion10_Pt1to50_201X_D127/file_0.root')

    # set number of events
    nevents_pu = 5
    group_pu = 1
    nevents_nopu = 100
    group_nopu = 20
    nevents_anim = 100
    group_anim = 10

    # set random seed
    # note: the LayerCluster and RecHit plots of the same sample use the same seed,
    #       so that the plots of the same (group of) event(s) get the same colour map and viewing angles;
    #       the samples with and without pileup use a different seed (seed and seed+1),
    #       so that they get different colour maps and viewing angles.
    #       the animations (without pileup) use seed+2+i for the i-th group of events
    #       (one process per animation, so each needs its own seed to get different colour maps and viewing angles).
    seed = 42

    # define settings per pileup scenario
    scenarios = {
        'pu': {'inputfile': inputfile_pu, 'nevents': nevents_pu, 'group': group_pu, 'seed': seed},
        'nopu': {'inputfile': inputfile_nopu, 'nevents': nevents_nopu, 'group': group_nopu, 'seed': seed + 1},
    }
    plot_lc = os.path.join(thisdir, 'plot_flower_lc.py')
    plot_rechits = os.path.join(thisdir, 'plot_flower_rechits.py')
    def common_args(scenario):
        settings = scenarios[scenario]
        return ['-o', os.path.join(outputdir, scenario),
                '-n', str(settings['nevents']), '-g', str(settings['group']),
                '--seed', str(settings['seed'])]

    # LayerCluster, RecHit and truth hit dumps (intermediate files, in a temporary directory that is removed at the end)
    with tempfile.TemporaryDirectory() as dumpdir:

        # make each dump only once (the dumps without pileup are used for both the plots and the animations)
        # note: the LayerCluster dumps keep all LayerClusters (the plotting script selects those in Tracksters),
        #       as needed for the animations.
        dumpers = {'layerclusters': dump_layerclusters, 'rechits': dump_rechits, 'truthhits': dump_truthhits}
        def get_dump(kind, scenario, nevents):
            dumpfile = os.path.join(dumpdir, f'{kind}_{scenario}_{nevents}.root')
            if not os.path.exists(dumpfile):
                dumpers[kind](scenarios[scenario]['inputfile'], dumpfile, nevents)
            return dumpfile

        # LayerCluster plots with and without pileup
        if 'lc' in args.steps:
            for scenario in ['pu', 'nopu']:
                dumpfile = get_dump('layerclusters', scenario, scenarios[scenario]['nevents'])
                run([sys.executable, plot_lc, '-i', dumpfile] + common_args(scenario))

        # RecHit plots with and without pileup
        if 'rechits' in args.steps:
            for scenario in ['pu', 'nopu']:
                dumpfile = get_dump('rechits', scenario, scenarios[scenario]['nevents'])
                run([sys.executable, plot_rechits, '-i', dumpfile] + common_args(scenario))

        # animations without pileup (truth -> RecHits -> reconstructed particles), one per group of events
        if 'animations' in args.steps:
            animate = os.path.join(thisdir, 'animate_flower.py')
            python, env, ext = get_animation_python()
            dumps = {kind: get_dump(kind, 'nopu', nevents_anim) for kind in ['rechits', 'layerclusters', 'truthhits']}
            for i, first in enumerate(range(1, nevents_anim + 1, group_anim)):
                last = min(first + group_anim - 1, nevents_anim)
                outputbase = os.path.join(outputdir, 'animations', f'flower_full_nopu_events{first}-{last}')
                run([python, animate, '-m', 'full', '--rechits', dumps['rechits'],
                     '--layerclusters', dumps['layerclusters'], '--truth', dumps['truthhits'],
                     '-e', str(first), '-n', str(last - first + 1), '-o', outputbase + ext, outputbase + '.gif',
                     '--seed', str(seed + 2 + i)], env=env)
