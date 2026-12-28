# Make all flower plots
#
# Usage: python3 run_all.py (with a CMSSW environment set up, i.e. after cmsenv in the CMSSW area
# where the HGCalCustomization packages are compiled; needed for the LayerCluster and RecHit dumpers,
# the plotting scripts themselves only read the flat ntuples produced by the dumpers).
# The plots are written to output_plots/pu and output_plots/nopu (next to this script).


import os
import sys
import tempfile
import subprocess


def run(cmd):
    '''
    Run a command (list of arguments), and stop if it fails
    '''
    print('Running: ' + ' '.join(cmd), flush=True)
    subprocess.run(cmd, check=True)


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


if __name__=='__main__':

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

    # set random seed
    # note: the LayerCluster and RecHit plots of the same sample use the same seed,
    #       so that the plots of the same (group of) event(s) get the same colour map and viewing angles;
    #       the samples with and without pileup use a different seed (seed and seed+1),
    #       so that they get different colour maps and viewing angles.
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

    # LayerCluster and RecHit dumps (intermediate files, in a temporary directory that is removed at the end)
    with tempfile.TemporaryDirectory() as dumpdir:

        # LayerCluster plots with pileup
        dumpfile_pu = os.path.join(dumpdir, 'layerclusters_pu.root')
        dump_layerclusters(inputfile_pu, dumpfile_pu, nevents_pu)
        run([sys.executable, plot_lc, '-i', dumpfile_pu] + common_args('pu'))

        # LayerCluster plots without pileup
        dumpfile_nopu = os.path.join(dumpdir, 'layerclusters_nopu.root')
        dump_layerclusters(inputfile_nopu, dumpfile_nopu, nevents_nopu)
        run([sys.executable, plot_lc, '-i', dumpfile_nopu] + common_args('nopu'))

        # RecHit plots with pileup
        dumpfile_pu = os.path.join(dumpdir, 'rechits_pu.root')
        dump_rechits(inputfile_pu, dumpfile_pu, nevents_pu)
        run([sys.executable, plot_rechits, '-i', dumpfile_pu] + common_args('pu'))

        # RecHit plots without pileup
        dumpfile_nopu = os.path.join(dumpdir, 'rechits_nopu.root')
        dump_rechits(inputfile_nopu, dumpfile_nopu, nevents_nopu)
        run([sys.executable, plot_rechits, '-i', dumpfile_nopu] + common_args('nopu'))
