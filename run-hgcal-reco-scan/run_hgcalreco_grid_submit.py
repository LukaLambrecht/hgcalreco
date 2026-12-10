import os
import sys
import json
import argparse

topdir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
thisdir = os.path.abspath(os.path.dirname(__file__))
sys.path.append(topdir)

from tools.gridtools import get_grid_points, get_grid_parameters, get_grid_point_names
from tools.jobtools import get_cmssw
import tools.condortools as ct
from tools.hgcalrecotools import TC_METRICS, DEFAULT_TC_METRIC
from prepare_inputs import add_performance_args, get_performance_context


if __name__=='__main__':

    # read command line args
    parser = argparse.ArgumentParser()
    parser.add_argument('-i', '--inputfiles', required=True, nargs='+')
    parser.add_argument('-g', '--grid', required=True, nargs='+')
    parser.add_argument('-n', '--max_events', default=-1, type=int,
        help='Maximum number of events (per input file, unless --no_per_file is given; default: all)')
    parser.add_argument('--no_per_file', default=False, action='store_true',
        help='Run a single re-reco over all input files (and a single efficiency calculation on its output),'
            + ' instead of the default re-reco and efficiency calculation per input file,'
            + ' with the outputs combined at the end')
    parser.add_argument('-w', '--workdir', default='auto')
    parser.add_argument('--tag', default='auto')
    parser.add_argument('--config', default=os.path.join(thisdir, 'configs/hgcalreco_cff_template.py'))
    parser.add_argument('--globaltag', default='auto:phase2_realistic_T35')
    parser.add_argument('--geometry', default='GeometryExtendedRun4D127')
    parser.add_argument('--era', default='Phase2C26I13M9',
        help='CMSSW era name (e.g. "Phase2C26I13M9" for D122/D127, "Phase2C22I13M9" for D121).'
             ' Must match the era used for sample production, similar to --geometry.')
    parser.add_argument('--gen_level', default=['truthbranch-signal'], nargs='+',
        help='Truth object type(s) for the efficiency calculation (see analysis/efficiency/calculate_associations.py),'
             ' default: truthbranch-signal; the main metric is the one for the first type.'
             ' CaloParticles ("cp") and/or SimClusters ("sc") are opt-in: if requested, the corresponding'
             ' (slow) truth associations are also run in the re-reco.')
    parser.add_argument('--do_composition', default=False, action='store_true',
        help='Also store the composition of TICLCandidates and truth objects per HGCAL subdetector'
             ' (see analysis/efficiency/calculate_associations.py).')
    parser.add_argument('--metric', default=DEFAULT_TC_METRIC, choices=list(TC_METRICS.keys()),
        help='Scalar metric to evaluate (and, for hyperopt, to optimize) at TICLCandidate level'
             + ' (see tools/hgcalrecotools.py::extract_tc_metric): '
             + '; '.join(f'{name}: {desc}' for name, desc in TC_METRICS.items())
             + f' (default: {DEFAULT_TC_METRIC})')
    parser.add_argument('--efficiency_level', default='tc',
        choices=['lc', 'tc', 'both'],
        help='Efficiency metrics to calculate after re-reco: TICLCandidate level (tc, default),'
             ' LayerCluster level (lc), or both. Note: the LayerCluster-level metrics need too much memory'
             ' for PU200 samples (dense truth x LayerCluster matrices, about 19 GB per event).')
    parser.add_argument('--cmssw', default=None)
    parser.add_argument('--proxy', default=None)
    parser.add_argument('--overwrite', default=False, action='store_true')
    parser.add_argument('--submit', default=False, action='store_true')
    parser.add_argument('--request-memory', default=8000, type=int,
        help='Requested memory in MB. The re-reco + efficiency calculation pipeline'
             ' can need substantially more than the site default (a few GB even for'
             ' --do_tc_level alone), so this defaults higher than a typical condor job.')
    add_performance_args(parser)
    args = parser.parse_args()

    # parse tag(s)
    # (note: for multiple grids, only "auto" is supported)
    if args.tag == 'auto':
        args.tag = [os.path.basename(grid).replace('.json', '') for grid in args.grid]
    else:
        if len(args.grid) != 1: raise Exception('Only "auto" is supported for --tag if multiple grids are used.')
        args.tag = [args.tag]

    # parse working directory(s)
    args.workdir = os.path.abspath(args.workdir)
    if args.workdir == 'auto': args.workdir = os.path.abspath(f'output_test')
    workdirs = [os.path.join(args.workdir, tag) for tag in args.tag]

    # get CMSSW if provided
    cmssw = get_cmssw(args.cmssw, error_if_none=True)
    print(f'Found following CMSSW: {cmssw}')

    # check input file existence
    for idx, inputfile in enumerate(args.inputfiles):
        if inputfile.startswith('root:'): pass # exception for remote files
        else:
            inputfile = os.path.abspath(inputfile) # important for CMSSW, cannot read relative paths
            if not os.path.exists(inputfile):
                raise Exception(f'Input file {inputfile} does not exist.')
            args.inputfiles[idx] = inputfile
    
    # check config template file existence
    if not os.path.exists(args.config):
        raise Exception(f'Template config {args.config} does not exist.')
    args.config = os.path.abspath(args.config) # important since jobs run from their own workdir

    # read grid(s)
    grids = []
    for gridfile in args.grid:
        with open(gridfile, 'r') as f:
            grid = json.load(f)
        grids.append(grid)

    # make working directory(s)
    for workdir in workdirs:
        if os.path.exists(workdir) and not args.overwrite:
            raise Exception(f'Working directory {workdir} already exists.')
        if not os.path.exists(workdir):
            os.makedirs(workdir)

    # performance options (see speedup-notes.md), and the input files to use
    # (the prepared pre-step files with --prepared)
    performance_context, inputfiles = get_performance_context(args, [el for grid in grids for el in get_grid_parameters(grid)])

    # make full context
    # (shared between all jobs)
    context = {
        "topdir": topdir,
        "template": args.config,
        "inputfiles": inputfiles,
        "max_events": args.max_events,
        "process_per_file": not args.no_per_file,
        "globaltag": args.globaltag,
        "geometry": args.geometry,
        "era": args.era,
        "efficiency_script": os.path.join(topdir, 'analysis/efficiency/calculate_associations.py'),
        "efficiency_config_type": "customreco",
        "efficiency_level": args.efficiency_level,
        "metric": args.metric,
        "efficiency_gen_level": args.gen_level,
        "efficiency_do_composition": args.do_composition,
        "efficiency_recalculate": False,
        **performance_context,
    }

    # loop over grids
    exes = []
    for grididx, grid in enumerate(grids):
        workdir = workdirs[grididx]
        tag = args.tag[grididx]

        # loop over grid points
        gridpoints = get_grid_points(grid)
        # (names of the points, for grids with explicit points; stored in the context of each job and in points.json)
        pointnames = get_grid_point_names(grid)
        if pointnames is not None:
            with open(os.path.join(workdir, 'points.json'), 'w') as f:
                json.dump({f'job{jobidx}': name for jobidx, name in enumerate(pointnames)}, f, indent=2)
        for jobidx, gridpoint in enumerate(gridpoints):
        
            # make job directory
            jobdir = os.path.join(workdir, f'job{jobidx}')
            if not os.path.exists(jobdir): os.makedirs(jobdir)

            # copy script to run to job directory
            cmd = f'cp {os.path.join(thisdir, "templates", "run_hgcalreco.py")} {jobdir}'
            os.system(cmd)

            # write context to job directory
            context["workdir"] = jobdir
            if pointnames is not None: context["point_name"] = pointnames[jobidx]
            else: context.pop("point_name", None)
            context_file = os.path.join(jobdir, "context.json")
            with open(context_file, 'w') as f:
                json.dump(context, f, indent=2)

            # write parameters to job directory
            param_file = os.path.join(jobdir, "params.json")
            with open(param_file, 'w') as f:
                json.dump(gridpoint, f, indent=2)
        
            # make job script
            jobscript = os.path.abspath(f'cjob_run_{tag}_{jobidx}.sh')
            ct.initJobScript(jobscript, cmssw_version=cmssw, proxy=args.proxy)
            with open(jobscript, 'a') as f:
                # go to working directory
                f.write(f'cd {jobdir}\n')
                # write actual commands to run
                f.write('python3 run_hgcalreco.py params.json context.json\n')
            exes.append(jobscript)

    # make job description
    jdtag = '_' + args.tag[0] if len(args.tag)==1 else ''
    name = f'cjob_run{jdtag}'
    jobdescriptor = name + '.txt'
    if os.path.exists(jobdescriptor) and not args.overwrite:
        raise Exception('Not yet implemented: job descriptor already exists.')
    ct.makeJobDescription(jobdescriptor, '$(script)', doqueue=False,
        proxy=args.proxy, jobflavour='workday', mem=args.request_memory,
        cpus=args.nthreads, disk=10000000)
    with open(jobdescriptor, 'a') as f:
        f.write('queue script from(\n')
        for exe in exes: f.write(f'    {exe}\n')
        f.write(')')

    # print output (and submit jobs if requested)
    print(f'Job working directory {args.workdir} has been prepared.')
    if args.submit: os.system(f'condor_submit {jobdescriptor}')
    else: print(f'Check if everything looks fine, then run condor_submit {jobdescriptor} to submit the jobs.')
