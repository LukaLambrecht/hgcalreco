# Prepare input files for fast grid scans and hyperopt runs of the HSi CLUE parameters
# (see speedup-notes.md), once per input file:
# - <name>_preclue.root: the pre-step, i.e. the parts of the re-reco that do not depend on the HSi CLUE parameters
#   (the EE and HSci LayerClusters, built with the same template and settings as the trials), stored together with a
#   slimmed copy of the input (without digis, CaloParticles/SimClusters/MtdSimTracksters and the RECO HGCAL reco
#   products), with LZ4 compression. The trials then use these files as input (see --prepared in
#   run_hgcalreco_hyperopt_submit.py and run_hgcalreco_grid_submit.py), and only run the HSi LayerClusters and
#   everything that depends on them.
# - <name>_truthcache.parquet: the truth cache of the input file (see analysis/efficiency/make_truth_cache.py),
#   so that the trials do not need to store and read the truth graph.
#   It contains the truth levels of the truth object types given with --gen_level (default: truthbranch-signal);
#   the scans check that the prepared truth cache has the levels they need (see get_performance_context).
#
# Note: the pre-step is only valid for scans of the HSi LayerCluster parameters
# (the EE and HSci LayerClusters are taken from the input in the trials).
#
# Example (one condor job per input file):
#   python3 prepare_inputs.py -i <production dir>/file_0.root -o <production dir>/prepared_hsi --proxy <proxy> --submit


import os
import sys
import json
import shutil
import argparse
import tempfile
import subprocess

topdir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
thisdir = os.path.abspath(os.path.dirname(__file__))
sys.path.append(topdir)

from tools.jobtools import get_cmssw
import tools.condortools as ct
from tools.hgcalrecotools import build_config, get_truth_levels, DEFAULT_GEN_LEVELS


# LayerCluster producers that are precomputed in the pre-step (i.e. that cannot be tuned with the prepared inputs)
PRECLUE_PRODUCERS = ['hgcalLayerClustersEE', 'hgcalLayerClustersHSci']

PRESTEP_PROCESS_NAME = 'PRECLUE'

PRESTEP_APPENDIX = f'''

######################################################################################
# Pre-step (see run-hgcal-reco-scan/prepare_inputs.py): only the LayerClusters that do #
# not depend on the HSi CLUE parameters, stored with a slimmed copy of the input        #
######################################################################################

process.hgcal_step = cms.Path(cms.Task(
    {', '.join(f'process.{p}' for p in PRECLUE_PRODUCERS)},
    process.ticlGeomESProducer, process.ticlGeomLookupESProducer, process.ticlGeomLayersESProducer,
    process.ticlGeomWithBarrelESProducer, process.ticlGeomWithBarrelLookupESProducer))
process.out.outputCommands = cms.untracked.vstring(
    "keep *",
    "drop *_hgcalDigis_*_*",
    "drop *_mix_MergedCaloTruth_*", "drop *_mix_MergedMtdTruthST_*",
    "drop *_ticl*_*_RECO", "drop *_hgcalMergeLayerClusters_*_RECO", "drop *_hgcalLayerClusters*_*_RECO",
    "drop *_pfTICL_*_RECO",
)
process.out.compressionAlgorithm = cms.untracked.string("LZ4")
process.out.compressionLevel = cms.untracked.int32(4)
'''


def get_prepared_files(inputfile, prepared_dir):
    '''The pre-step and truth cache files for an input file in a directory with prepared inputs.'''
    name = os.path.splitext(os.path.basename(inputfile))[0]
    return (os.path.join(prepared_dir, f'{name}_preclue.root'), os.path.join(prepared_dir, f'{name}_truthcache.parquet'))


def check_grid_for_prepared(grid):
    '''Raise an exception if a grid modifies a LayerCluster producer that is precomputed in the pre-step.'''
    for el in grid:
        for producer in PRECLUE_PRODUCERS:
            if f'process.{producer}.' in el['mod'] or f'process.{producer} ' in el['mod']:
                raise Exception(f'Parameter {el["name"]} modifies {producer}, which is taken from the input'
                    + ' with prepared (pre-step) inputs; run without --prepared for this grid.')


def add_performance_args(parser, in_job=False):
    '''
    Command line options for the performance options of the trials (see speedup-notes.md), for the submit scripts
    (in_job: also the option --prepare_in_job, for jobs that run many trials, i.e. hyperopt runs).
    '''
    parser.add_argument('--nthreads', default=4, type=int,
        help='Number of threads of cmsRun per trial (and number of requested CPUs per job; default: 4)')
    parser.add_argument('--prepared', default=None,
        help='Directory with the prepared inputs for the input files (see prepare_inputs.py): use the pre-step files'
             ' as input (the EE and HSci LayerClusters are not recomputed; only for HSi parameters) and the truth caches,'
             ' with a slim re-reco output (see --no_slim_output). Default: use the input files directly.')
    if in_job:
        parser.add_argument('--prepare_in_job', default=False, action='store_true',
            help='Like --prepared, but the inputs are prepared at the start of each job, in its local scratch directory'
                 ' (about 10-15 min per 100-event input file with 4 threads; nothing is stored on EOS)')
    parser.add_argument('--no_slim_output', default=False, action='store_true',
        help='With --prepared or --prepare_in_job: store the full re-reco output instead of only the products'
             ' needed for the metrics')


def get_performance_context(args, grid):
    '''
    The context entries for the performance options (see add_performance_args) and the input files to use
    (the pre-step files with --prepared, else the input files themselves).
    grid: list of all parameters (to check that none of them is precomputed in the pre-step).
    '''
    context = {'nthreads': args.nthreads}
    if getattr(args, 'prepare_in_job', False):
        if args.prepared is not None: raise Exception('Use either --prepared or --prepare_in_job, not both.')
        check_grid_for_prepared(grid)
        # (the input files are replaced by the prepared ones at the start of each job, see prepare_context_in_job)
        context.update({'prepare_in_job': True, 'slim_output': not args.no_slim_output})
        return context, args.inputfiles
    if args.prepared is None: return context, args.inputfiles
    check_grid_for_prepared(grid)
    needed_levels = get_truth_levels(getattr(args, 'gen_level', DEFAULT_GEN_LEVELS))
    preclue_files, truth_cache = [], {}
    for inputfile in args.inputfiles:
        preclue_file, cache_file = get_prepared_files(inputfile, os.path.abspath(args.prepared))
        for f in [preclue_file, cache_file]:
            if not os.path.exists(f): raise Exception(f'Prepared input {f} for {inputfile} does not exist (see prepare_inputs.py).')
        # (the truth cache must contain all needed truth levels; older prepared inputs only have the signal level)
        cache_levels = get_prepared_truth_levels(preclue_file)
        missing = [level for level in needed_levels if level not in cache_levels]
        if len(missing) > 0:
            raise Exception(f'The truth cache {cache_file} does not contain the truth level(s) {missing}'
                + f' (only {cache_levels}); prepare the inputs again with the corresponding --gen_level.')
        preclue_files.append(preclue_file)
        truth_cache[preclue_file] = cache_file
    context.update({'preclue': True, 'truth_cache': truth_cache, 'slim_output': not args.no_slim_output,
                    'original_inputfiles': args.inputfiles})
    return context, preclue_files


def get_prepared_truth_levels(preclue_file):
    '''The truth levels in the truth cache of a prepared input (from its metadata; older ones: only signal).'''
    with open(preclue_file.replace('.root', '_metadata.json'), 'r') as f: metadata = json.load(f)
    return metadata.get('truth_levels', ['signal'])


def prepare(inputfile, outputdir, template, globaltag, geometry, era, nthreads, max_events=-1, logfile=None,
            truth_levels=('signal',)):
    '''
    Run the pre-step and make the truth cache for one input file (locally).
    truth_levels: truth-graph levels to store in the truth cache (see get_truth_levels).
    logfile: optional file to write the output of cmsRun and make_truth_cache.py to (default: stdout).
    Returns the pre-step and truth cache files.
    '''
    # (at least one level, also when only CaloParticle/SimCluster truth is used)
    truth_levels = list(truth_levels) if len(truth_levels) > 0 else ['signal']
    log = open(logfile, 'a') if logfile is not None else None
    preclue_file, cache_file = get_prepared_files(inputfile, outputdir)
    os.makedirs(outputdir, exist_ok=True)
    rundir = tempfile.mkdtemp(dir=os.environ.get('_CONDOR_SCRATCH_DIR', '/tmp'))
    with open(template) as f: config = f.read()
    context = {'inputfiles': [inputfile], 'max_events': max_events, 'globaltag': globaltag, 'geometry': geometry,
               'era': era, 'nthreads': nthreads}
    config = build_config(config, {}, context)
    if config.count('processName = "HGCALTICL"') != 1:
        raise Exception('Could not find the process name definition in the template.')
    config = config.replace('processName = "HGCALTICL"', f'processName = "{PRESTEP_PROCESS_NAME}"') + PRESTEP_APPENDIX
    with open(os.path.join(rundir, 'config.py'), 'w') as f: f.write(config)
    shutil.copy(os.path.join(rundir, 'config.py'), preclue_file.replace('.root', '_config.py'))
    print(f'Running the pre-step for {inputfile}...', flush=True)
    subprocess.run(['cmsRun', 'config.py'], cwd=rundir, check=True, stdout=log, stderr=subprocess.STDOUT if log else None)
    print(f'Copying the output to {preclue_file}...', flush=True)
    shutil.copy(os.path.join(rundir, 'hgcalreco_out.root'), preclue_file)
    shutil.rmtree(rundir, ignore_errors=True)
    print(f'Making the truth cache {cache_file}...', flush=True)
    cmd = ['python3', os.path.join(topdir, 'analysis/efficiency/make_truth_cache.py'), '-i', inputfile, '-o', cache_file,
           '--levels'] + list(truth_levels)
    if max_events > 0: cmd += ['-n', str(max_events)]
    subprocess.run(cmd, check=True, stdout=log, stderr=subprocess.STDOUT if log else None)
    if log is not None: log.close()
    with open(preclue_file.replace('.root', '_metadata.json'), 'w') as f:
        json.dump({'inputfile': inputfile, 'template': template, 'precomputed_producers': PRECLUE_PRODUCERS,
                   'process_name': PRESTEP_PROCESS_NAME, 'truth_cache': cache_file, 'truth_levels': list(truth_levels),
                   'max_events': max_events}, f, indent=2)
    print('Done.')
    return preclue_file, cache_file


def prepare_context_in_job(context, logfile=None):
    '''
    For --prepare_in_job (see add_performance_args): prepare the input files of a context at the start of a job,
    in the job's local scratch directory, and return the context to use for the trials
    (with the pre-step files as input files and their truth caches).
    '''
    outputdir = tempfile.mkdtemp(prefix='prepared_', dir=os.environ.get('_CONDOR_SCRATCH_DIR', '/tmp'))
    preclue_files, truth_cache = [], {}
    for inputfile in context['inputfiles']:
        preclue_file, cache_file = prepare(inputfile, outputdir, context['template'], context['globaltag'],
            context['geometry'], context.get('era', 'Phase2C26I13M9'), context.get('nthreads', 1),
            max_events=context.get('max_events', -1), logfile=logfile,
            truth_levels=get_truth_levels(context.get('efficiency_gen_level', DEFAULT_GEN_LEVELS)))
        preclue_files.append(preclue_file)
        truth_cache[preclue_file] = cache_file
    return {**context, 'inputfiles': preclue_files, 'preclue': True, 'truth_cache': truth_cache,
            'original_inputfiles': context['inputfiles']}


if __name__=='__main__':

    parser = argparse.ArgumentParser(description='Prepare input files (pre-step and truth cache) for fast HSi CLUE scans')
    parser.add_argument('-i', '--inputfiles', required=True, nargs='+')
    parser.add_argument('-o', '--outputdir', required=True)
    parser.add_argument('-n', '--max_events', default=-1, type=int)
    parser.add_argument('--config', default=os.path.join(thisdir, 'configs/hgcalreco_cff_template.py'))
    parser.add_argument('--globaltag', default='auto:phase2_realistic_T35')
    parser.add_argument('--geometry', default='GeometryExtendedRun4D127')
    parser.add_argument('--era', default='Phase2C26I13M9')
    parser.add_argument('--nthreads', default=4, type=int)
    parser.add_argument('--gen_level', default=DEFAULT_GEN_LEVELS, nargs='+',
        help='Truth object types the prepared inputs will be used with (as in the submit scripts; sets the truth levels'
             ' in the truth cache; default: truthbranch-signal)')
    parser.add_argument('--submit', default=False, action='store_true', help='Submit one condor job per input file')
    parser.add_argument('--job_flavour', default='longlunch')
    parser.add_argument('--request-memory', default=12000, type=int)
    parser.add_argument('--cmssw', default=None)
    parser.add_argument('--proxy', default=None)
    args = parser.parse_args()
    truth_levels = get_truth_levels(args.gen_level)
    args.outputdir = os.path.abspath(args.outputdir)
    args.config = os.path.abspath(args.config)
    inputfiles = [f if f.startswith('root:') else os.path.abspath(f) for f in args.inputfiles]

    if not args.submit:
        for inputfile in inputfiles:
            prepare(inputfile, args.outputdir, args.config, args.globaltag, args.geometry, args.era,
                    args.nthreads, max_events=args.max_events, truth_levels=truth_levels)
        sys.exit()

    cmssw = get_cmssw(args.cmssw, error_if_none=True)
    exes = []
    for idx, inputfile in enumerate(inputfiles):
        jobscript = os.path.abspath(f'cjob_prepare_inputs_{idx}.sh')
        ct.initJobScript(jobscript, cmssw_version=cmssw, proxy=args.proxy)
        with open(jobscript, 'a') as f:
            f.write(f'python3 {os.path.abspath(__file__)} -i {inputfile} -o {args.outputdir} -n {args.max_events}'
                    f' --config {args.config} --globaltag {args.globaltag} --geometry {args.geometry} --era {args.era}'
                    f' --nthreads {args.nthreads} --gen_level {" ".join(args.gen_level)}\n')
        exes.append(jobscript)
    jobdescriptor = 'cjob_prepare_inputs.txt'
    ct.makeJobDescription(jobdescriptor, '$(script)', doqueue=False, proxy=args.proxy, jobflavour=args.job_flavour,
                          cpus=args.nthreads, mem=args.request_memory, disk=30000000)
    with open(jobdescriptor, 'a') as f:
        f.write('queue script from(\n')
        for exe in exes: f.write(f'    {exe}\n')
        f.write(')')
    os.system(f'condor_submit {jobdescriptor}')
