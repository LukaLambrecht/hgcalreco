# Make the flower event files.
#
# This script reads regular EDM/CMSSW-format files with the relevant HGCAL collections,
# and produces the input file for all flower plots and animations as flat ntuples
# that are much easier to read (e.g. using uproot).
#
# Usage: python3 run_dump.py [--outputdir <dir>]
# Environment: requires a CMSSW environment, with custom HGCalCustomization packages
#              (see elsewhere in this repository).
#
# This script runs the CMSSW job cmssw_packages/HGCalCustomization/EventDumper/python/dump_events_cfg.py,
# and writes one flat "flower event file" per sample to the output_events folder.
# In particular, the following files are written:
# - events_pu.root: sample with pileup (PU200),
# - events_nopu.root: sample without pileup.
# Each file contains all collections needed for the plots (RecHits, LayerClusters, Tracksters, TICLCandidates,
# truth particles and their hits); the format is described in DATAFORMAT.md, and the files can be read
# without CMSSW or ROOT with flowerdata.py. The plots are made from these files with run_plots.py.


import os
import argparse
import subprocess


# input samples
SAMPLEDIR = '/eos/user/l/llambrec/hgcalreco-data/production'
SAMPLES = {
    'pu': os.path.join(SAMPLEDIR, 'MultiPion10_Pt1to50_201X_D127_PU200/file_0.root'),
    'nopu': os.path.join(SAMPLEDIR, 'MultiPion10_Pt1to50_201X_D127/file_0.root'),
}

# number of events per sample
# (with pileup: about 7 MB per event; without pileup: about 0.4 MB per event)
NEVENTS = {
    'pu': 5,
    'nopu': 100,
}


def run(cmd):
    '''
    Run a command (list of arguments), and stop if it fails
    '''
    print('Running: ' + ' '.join(cmd), flush=True)
    subprocess.run(cmd, check=True)


if __name__=='__main__':

    # read command line arguments
    thisdir = os.path.dirname(os.path.abspath(__file__))
    parser = argparse.ArgumentParser(description='Make the flower event files (input for run_plots.py)')
    parser.add_argument('--outputdir', default=os.path.join(thisdir, 'output_events'),
        help='Output directory for the event files (default: output_events next to this script)')
    parser.add_argument('--samples', default=list(SAMPLES), choices=list(SAMPLES), nargs='+',
        help='Which samples to dump (default: all)')
    args = parser.parse_args()

    # check environment
    if 'CMSSW_BASE' not in os.environ:
        raise Exception('ERROR: no CMSSW environment found; please run cmsenv first.')

    # run the dumper per sample
    topdir = os.path.abspath(os.path.join(thisdir, '../../..'))
    cfg = os.path.join(topdir, 'cmssw_packages/HGCalCustomization/EventDumper/python/dump_events_cfg.py')
    os.makedirs(args.outputdir, exist_ok=True)
    for sample in args.samples:
        outputfile = os.path.join(args.outputdir, f'events_{sample}.root')
        run(['cmsRun', cfg, f'inputFiles=file:{SAMPLES[sample]}', f'outputFile={outputfile}',
             f'maxEvents={NEVENTS[sample]}'])
