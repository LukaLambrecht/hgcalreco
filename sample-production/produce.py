# Run a sample production chain

import os
import sys
import json
import argparse

topdir = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
sys.path.append(topdir)

import tools.condortools as ct


if __name__=='__main__':

    # read command line arguments
    parser = argparse.ArgumentParser()
    parser.add_argument('-f', '--fragment', required=True)
    parser.add_argument('-c', '--chain', required=True)
    parser.add_argument('-w', '--workdir', required=True)
    parser.add_argument('-n', '--events-per-job', default=10, type=int)
    parser.add_argument('-j', '--number-of-jobs', default=1, type=int)
    parser.add_argument('--tag', default=None)
    parser.add_argument('--cmssw', default=None)
    parser.add_argument('--proxy', default=None)
    parser.add_argument('--overwrite', default=False, action='store_true')
    parser.add_argument('--remove-intermediate-output', default=False, action='store_true')
    parser.add_argument('--output-mode', default='hgcal', choices=['hgcal', 'full', 'truth', 'l1trigger'],
        help='"truth" is the same as "hgcal", but also keeps the MC-truth graph'
             ' (see PhysicsTools/TruthInfo). The graph itself is built at DIGI by'
             ' default for all Run4 eras (via the enableTruth process modifier)'
             ' from CMSSW_20_1_X onwards; older releases are not supported.'
             ' "l1trigger" keeps only the L1 HGCAL trigger cells (after the front-end and after the'
             ' concentrator selection), the pileup info and the generator particles; meant for a chain'
             ' whose last step runs the HGCAL trigger primitive generator, e.g. chain_200X_l1trigger_PU200.json.')
    parser.add_argument('--nthreads', default=4, type=int,
        help='Number of threads of each cmsRun step (cmsDriver --nThreads), and number of requested CPUs per job'
             ' (default 4; GEN-SIM with 4 threads was measured to be 3.3 times faster in wall time than with 1).')
    parser.add_argument('--request-memory', default=None, type=int,
        help='Requested memory in MB (default: 3000 per thread, the memory per core that the CERN condor pool'
             ' grants anyway; higher values make condor increase the number of requested cores).'
             ' Pileup chains need substantially more memory than no-pileup ones.')
    parser.add_argument('--request-disk', default=20000, type=int,
        help='Requested local disk in MB (default 20000; the steps run in the local scratch directory of the job,'
             ' see --run-in-workdir; PU200 needs about 120 MB per event for all intermediate files).')
    parser.add_argument('--run-in-workdir', default=False, action='store_true',
        help='Run the steps directly in the job directory under --workdir (e.g. on EOS), as before December 2026.'
             ' By default, the steps run in the local scratch directory of the job, and only the configs and the'
             ' step outputs that are kept (see --remove-intermediate-output) are copied to the job directory at'
             ' the end, which avoids writing and reading the large intermediate files over the network.')
    parser.add_argument('--submit', default=False, action='store_true',
        help='Submit the jobs (default False, just prepare but do not submit yet).')
    args = parser.parse_args()

    # parse tag
    tagstr = '' if args.tag is None else f'_{args.tag}'

    # default memory: the memory per core that condor grants anyway
    if args.request_memory is None: args.request_memory = max(2000, 3000 * args.nthreads)

    # set CMSSW if provided
    # priority:
    # - command line arg
    # - environment
    cmssw = None
    envcmssw = os.getenv('CMSSW_BASE')
    if args.cmssw is not None:
        cmssw = os.path.abspath(args.cmssw)
        if not os.path.exists(cmssw):
            raise Exception(f'Provided CMSSW {cmssw} does not exist.')
        if envcmssw is not None and envcmssw!=cmssw:
            msg = 'WARNING: provided CMSSW {cmssw} is different from current environment CMSSW {envcmssw}.'
            print(msg)
    elif envcmssw is not None:
        cmssw = envcmssw
    else:
        msg = 'A CMSSW version must be provided either explicitly with --cmssw'
        msg += ' or implicitly in the environment.'
        raise Exception(msg)
    print(f'Found following CMSSW: {cmssw}')

    # check if the fragment exists and move it to Configuration/GenProduction
    if not os.path.exists(args.fragment):
        raise Exception(f'Fragment {fragment} does not exist.')
    # (into the CMSSW found above, which is not necessarily the one of the environment;
    # fail if the copy fails, otherwise the jobs would silently use a stale copy of the fragment)
    cmd = f'cp {args.fragment} {cmssw}/src/Configuration/GenProduction/python/'
    print(f'Copying fragment: {cmd}')
    if os.system(cmd) != 0: raise Exception(f'Copying the fragment failed: {cmd}')

    # read the chain
    cmds = []
    with open(args.chain, 'r') as f:
        chain = json.load(f)
    for step in chain:
        stepfile = os.path.join('cmsdriver/steps', step)
        with open(stepfile) as f:
            lines = f.readlines()
        cmd = ' '.join([line.strip(' \\\n\t') for line in lines])
        cmds.append(cmd)

    # safety check: steps referencing a remote dataset or file (DBS or xrootd)
    # need a valid grid proxy exported in the job's environment to resolve them
    # on the worker node. Without --proxy, X509_USER_PROXY is never set there,
    # and the failure only surfaces much later and non-obviously (e.g.
    # cmsDriver's internal DAS query silently returning zero files, showing up
    # as a "NoSecondaryFiles" exception deep into cmsRun) -- catch it here instead.
    remote_patterns = ['dbs:', 'root://']
    remote_steps = [cmd for cmd in cmds if any(p in cmd for p in remote_patterns)]
    if len(remote_steps) > 0 and args.proxy is None:
        msg = 'One or more steps in this chain reference a remote dataset or file'
        msg += ' (via "dbs:" or "root://"), but no --proxy was provided:\n'
        for cmd in remote_steps: msg += f'  {cmd}\n'
        msg += 'Without a valid grid proxy in the job environment, this reference'
        msg += ' will silently fail to resolve on the worker node.'
        msg += ' Rerun with --proxy /path/to/your/valid/proxy'
        msg += ' (see e.g. `voms-proxy-info -path`).'
        raise Exception(msg)
    if args.proxy is not None and not os.path.exists(args.proxy):
        raise Exception(f'Provided --proxy {args.proxy} does not exist.')

    # replace placeholders
    for stepidx, cmd in enumerate(cmds):
        cmd = cmd.replace('FRAGMENT', os.path.basename(args.fragment))
        cmd = cmd.replace('FILEIN', f'step{stepidx-1}.root')
        cmd = cmd.replace('FILEOUT', f'step{stepidx}.root')
        cmd = cmd.replace('NUM_EVENTS', f'{args.events_per_job}')
        # number of threads (cmsDriver sets numberOfThreads, and numberOfStreams = 0, i.e. one stream per thread)
        if '--nThreads' not in cmd: cmd += f' --nThreads {args.nthreads}'
        cmds[stepidx] = cmd

    # other customizations
    for stepidx, cmd in enumerate(cmds):

        # get customization options that are already in the command (if any)
        customization = []
        tag = 'customise_commands'
        if f'--{tag}' in cmd:
            parts = cmd.split('--')
            idx = [idx for idx, part in enumerate(parts) if part.startswith(tag)][0]
            customization = [parts[idx].replace(tag, '').strip(';" \t\n')]
            parts.pop(idx)
            cmd = '--'.join(parts)

        # set output of the last step
        if stepidx == len(cmds)-1:

            # name of the output module of this step (cmsDriver names it after the event content,
            # e.g. MINIAODSIMoutput for --eventcontent MINIAODSIM)
            eventcontent = cmd.split('--eventcontent')[1].split()[0].split(',')[0]
            output = f'process.{eventcontent}output'
            # whether this step runs the reconstruction
            stepspec = cmd.split('--step')[1].split()[0]
            has_reco = any(s.split(':')[0] == 'RECO' for s in stepspec.split(','))

            # Produce association between TrackingParticles and RecoTracks.
            # These products do not depend on HGCAL CLUE settings,
            # but SimTrackstersProducer needs them later in the re-reco step in
            # order to build SimTracksters(:fromCPs);
            # hence these association maps are implicitly needed
            # for CaloParticle-to-Trackster or CaloParticle-to-TiclCandidate association scores.
            has_tracking_associations = any(
                'trackingParticleRecoTrackAsssociation' in item
                for item in customization
            )
            if has_reco and not has_tracking_associations:
                customization.append("process.load('SimGeneral.TrackingAnalysis.simHitTPAssociation_cfi')")
                customization.append("process.load('SimTracker.TrackerHitAssociation.tpClusterProducer_cfi')")
                customization.append("process.load('SimTracker.TrackAssociatorProducers.quickTrackAssociatorByHits_cfi')")
                customization.append("process.load('SimTracker.TrackAssociation.trackingParticleRecoTrackAsssociation_cfi')")
                customization.append(
                    "process.trackingTruthAssociationTask = cms.Task("
                    "process.simHitTPAssocProducer, "
                    "process.tpClusterProducer, "
                    "process.quickTrackAssociatorByHits, "
                    "process.trackingParticleRecoTrackAsssociation)"
                )
                customization.append("process.reconstruction_step.associate(process.trackingTruthAssociationTask)")

            # output option 1: keep everything
            # note: gives very large files, but contains all info to re-run the reco step.
            # note: copied from examples, see README for more info.
            # note: does not actually seem to keep everything, some RECO products are dropped
            #       (but not sure which ones or why...)
            if args.output_mode == "full":
                customization.append(f'{output}.outputCommands.append(\'keep *_*_*_HLT\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_*_*_SIM\')')
                # custom additions to be able to run the "minimal" (i.e. HGCAL-specific) re-reco on these files
                # note: without this addition, some RECO products (in particular the HGCalRecHits)
                #       seem to be missing from the produced files; not sure why because other RECO
                #       collections are present.
                customization.append(f'{output}.outputCommands.append(\'keep *_HGCalRecHit_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_HGCalUncalibRecHit_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_hgcalDigis_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_hfnoseDigis_*_*\')')
                # tracking and timing inputs needed by TICL merge/PF-TICL
                # and by SimTrackster construction in the downstream re-reco.
                # Keep the explicit CMSSW RECO track products as well as the
                # broad labels: persisted TICL/MTD objects can carry refs back
                # to the original reco::Track collection.
                customization.append(f'{output}.outputCommands.append(\'keep *_generalTracks_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_muons1stStep_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_globalMuons_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_standAloneMuons_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_tevMuons_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_trackExtenderWithMTD_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_tofPID_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_mtdTrackQualityMVA_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_trackingParticleRecoTrackAsssociation_*_*\')')
                customization.append(f'{output}.outputCommands.append(\'keep *_simHitTPAssocProducer_simTrackToTP_*\')')

            # output option 2: hgcal-specific minimal content
            # note: gives lean files, but not sure if they contain enough info to re-run HGCAL reco on top.
            #       update: in fact they do, but only with the minimal/selective setup in run-hgcal-reco,
            #       does not contain all needed info for re-running the full reco!
            elif args.output_mode == "hgcal":

                drop = [
                '*_*_*_*'
                ]
                keep = [
                  # minimal inputs for rerunning HGCAL local reco from digis
                  '*_hgcalDigis_*_*',
                  '*_hfnoseDigis_*_*',
                  # central reco objects, so the production file can still be used
                  # directly by the analysis scripts as a reference reco sample
                  '*_HGCalRecHit_*_*',
                  '*_hgcalMergeLayerClusters_*_*',
                  '*_ticlTracksters*_*_*', # includes Tracksters and ticlCandidates in v4
                  '*_ticlTracksterLinks*_*_*', # linked Tracksters in v5
                  '*_ticlCandidate_*_*', # v5 ticlCandidates
                  '*_pfTICL_*_*',
                  # truth needed for LC and Trackster performance checks
                  '*_mix_MergedCaloTruth_*',
                  '*_mix_MergedTrackTruth_*',
                  '*_mix_MergedMtdTruthST_*',
                  '*_g4SimHits_HGCHitsEE_*',
                  '*_g4SimHits_HGCHitsHEfront_*',
                  '*_g4SimHits_HGCHitsHEback_*',
                  '*GenParticle*_*_*_*',
                  # tracking and timing inputs needed by TICL merge/PF-TICL
                  # and by SimTrackster construction
                  '*_generalTracks_*_*',
                  '*_muons1stStep_*_*',
                  '*_globalMuons_*_*',
                  '*_standAloneMuons_*_*',
                  '*_tevMuons_*_*',
                  '*_trackExtenderWithMTD_*_*',
                  '*_tofPID_*_*',
                  '*_mtdTrackQualityMVA_*_*',
                  '*_trackingParticleRecoTrackAsssociation_*_*',
                  '*_simHitTPAssocProducer_simTrackToTP_*',
                  # muon segments: from CMSSW_20_1_X onwards, the TICLCandidate muon interpretation
                  # follows the references from the muons to their segments
                  '*_dt4DSegments_*_*',
                  '*_cscSegments_*_*',
                  '*_gemSegments_*_*',
                  '*_me0Segments_*_*',
                  # associations, if produced in the reconstruction chain
                  '*_layerClusterCaloParticleAssociation_*_*',
                  '*_layerClusterSimClusterAssociation_*_*',
                  '*_allTrackstersToSimTrackstersAssociations*_*_*',
                  '*_allLayerClusterToTracksterAssociations*_*_*'
                ]
                for collection in drop:
                    customization.append(f'{output}.outputCommands.append(\'drop {collection}\')')
                for collection in keep:
                    customization.append(f'{output}.outputCommands.append(\'keep {collection}\')')

            # output option 3: same lean content as "hgcal", plus the MC-truth graph
            # products (see PhysicsTools/TruthInfo).
            # note: from CMSSW_20_1_X onwards, the graph is built at DIGI for every Run4 era
            #       (enableTruth is part of the era) and kept in the FEVTDEBUGHLT output of that step,
            #       so it only needs to be kept in the output of this (last) step as well.
            #       The truth-to-reco associations are not produced here but in the re-reco step.
            elif args.output_mode == "truth":

                drop = [
                '*_*_*_*'
                ]
                keep = [
                  # minimal inputs for rerunning HGCAL local reco from digis
                  '*_hgcalDigis_*_*',
                  '*_hfnoseDigis_*_*',
                  # central reco objects, so the production file can still be used
                  # directly by the analysis scripts as a reference reco sample
                  '*_HGCalRecHit_*_*',
                  '*_hgcalMergeLayerClusters_*_*',
                  '*_ticlTracksters*_*_*', # includes Tracksters and ticlCandidates in v4
                  '*_ticlTracksterLinks*_*_*', # linked Tracksters in v5
                  '*_ticlCandidate_*_*', # v5 ticlCandidates
                  '*_pfTICL_*_*',
                  # truth needed for LC and Trackster performance checks
                  '*_mix_MergedCaloTruth_*',
                  '*_mix_MergedTrackTruth_*',
                  '*_mix_MergedMtdTruthST_*',
                  '*_g4SimHits_HGCHitsEE_*',
                  '*_g4SimHits_HGCHitsHEfront_*',
                  '*_g4SimHits_HGCHitsHEback_*',
                  '*GenParticle*_*_*_*',
                  # tracking and timing inputs needed by TICL merge/PF-TICL
                  # and by SimTrackster construction
                  '*_generalTracks_*_*',
                  '*_muons1stStep_*_*',
                  '*_globalMuons_*_*',
                  '*_standAloneMuons_*_*',
                  '*_tevMuons_*_*',
                  '*_trackExtenderWithMTD_*_*',
                  '*_tofPID_*_*',
                  '*_mtdTrackQualityMVA_*_*',
                  '*_trackingParticleRecoTrackAsssociation_*_*',
                  '*_simHitTPAssocProducer_simTrackToTP_*',
                  # muon segments: from CMSSW_20_1_X onwards, the TICLCandidate muon interpretation
                  # follows the references from the muons to their segments
                  '*_dt4DSegments_*_*',
                  '*_cscSegments_*_*',
                  '*_gemSegments_*_*',
                  '*_me0Segments_*_*',
                  # associations, if produced in the reconstruction chain
                  '*_layerClusterCaloParticleAssociation_*_*',
                  '*_layerClusterSimClusterAssociation_*_*',
                  '*_allTrackstersToSimTrackstersAssociations*_*_*',
                  '*_allLayerClusterToTracksterAssociations*_*_*',
                  # the MC-truth graph itself (not part of the standard MINIAODSIM
                  # event content, so must be added explicitly);
                  # same as the compact truth content in PhysicsTools/TruthInfo/python/truthEventContent_cff.py
                  '*_truthLogicalGraphProducer_*_*',
                  '*_truthLogicalGraphHitIndexProducer_*_*',
                  'TruthGraph_mix_*_*',
                ]
                for collection in drop:
                    customization.append(f'{output}.outputCommands.append(\'drop {collection}\')')
                for collection in keep:
                    customization.append(f'{output}.outputCommands.append(\'keep {collection}\')')

            # output option 4: L1 HGCAL trigger cells only (e.g. for occupancy studies on neutrino gun + pileup)
            # note: the trigger cells must be produced in this step, see e.g. cmsdriver/steps/step1_200X_PU200_l1trigger.sh
            #       (which runs only the HGCAL front-end and concentrator stages of the trigger primitive generator).
            elif args.output_mode == "l1trigger":

                drop = [
                '*_*_*_*'
                ]
                keep = [
                  # all trigger cells after the front-end (VFE) processing
                  '*_l1tHGCalVFEProducer_*_*',
                  # trigger cells selected by the concentrator (the ones sent to the back-end)
                  '*_l1tHGCalConcentratorProducer_*_*',
                  # number of pileup interactions per event
                  '*_addPileupInfo_*_*',
                  # generator information of the signal
                  '*GenParticle*_*_*_*',
                ]
                for collection in drop:
                    customization.append(f'{output}.outputCommands.append(\'drop {collection}\')')
                for collection in keep:
                    customization.append(f'{output}.outputCommands.append(\'keep {collection}\')')

            else:
                msg = f'Output mode "{args.output_mode}" not recognized.'
                raise Exception(msg)

        # others: to do as the need arises

        # (re-)add customization to command
        if len(customization)==0: continue
        customizationstr = '; '.join(customization)
        cmd += f' --{tag} "{customizationstr}"'

        # replace original command
        cmds[stepidx] = cmd

    # make set of commands for each job
    job_cmds = []
    for jobidx in range(args.number_of_jobs):
        this_job_cmds = []
        # set the random seeds
        # note: ALL random engines (generator, Geant4, pileup mixing, digitization, ...) must get different seeds
        #       per job; setting only the generator seed gives identical pileup and noise in every job
        #       (and fully identical events for a neutrino gun).
        #       Each engine gets a distinct, reproducible seed: (jobidx + 1) * 100000 + stepidx * 10000 + engine index
        #       (seed 0 gives errors, hence jobidx + 1).
        # note: the --customise_commands option seems to silently override any previous option with the same name...
        #       so need to take care in how to add it.
        tag = 'customise_commands'
        for stepidx, cmd in enumerate(cmds):
            seedbase = (jobidx + 1) * 100000 + stepidx * 10000
            opt = ('from IOMC.RandomEngine.RandomServiceHelper import RandomNumberServiceHelper; '
                   '_seedhelper = RandomNumberServiceHelper(process.RandomNumberGeneratorService); '
                   f'_seedhelper.insertSeeds(*[{seedbase} + _i for _i in range(_seedhelper.countSeeds())])')
            if f'--{tag}' not in cmd:
                appendix = f'--{tag} "{opt}"'
                cmd = cmd + ' ' + appendix
            else:
                parts = cmd.split('--')
                idx = [idx for idx, part in enumerate(parts) if part.startswith(tag)][0]
                newpart = parts[idx].rstrip(';" \t\n') + f'; {opt}" '
                parts[idx] = newpart
                cmd = '--'.join(parts)
            this_job_cmds.append(cmd)
        # remove intermediate files if requested
        if args.remove_intermediate_output:
            for stepidx in range(len(cmds)-1):
                rm_cmd = f'rm step{stepidx}.root'
                this_job_cmds.append(rm_cmd)
        job_cmds.append(this_job_cmds)

    # make working directories and executable files
    # note: ideally, would write the executable files in the working directories,
    #       but that does not work with condor if the working directories are on eos...
    #       so instead write them locally (and copy them to the working directory just for reference).
    if os.path.exists(args.workdir) and not args.overwrite:
        raise Exception(f'Working directory {args.workdir} already exists.')
    exes = []
    for jobidx in range(args.number_of_jobs):
        workdir = os.path.abspath(os.path.join(args.workdir, f'job{jobidx}'))
        if not os.path.exists(workdir): os.makedirs(workdir)
        jobscript = os.path.abspath(f'cjob_produce{tagstr}_{jobidx}.sh')
        jobscript_copy = os.path.join(workdir, os.path.basename(jobscript))
        ct.initJobScript(jobscript, cmssw_version=cmssw, proxy=args.proxy)
        with open(jobscript, 'a') as f:
            # go to working directory: by default the local scratch directory of the job
            # (or a temporary directory when running the script outside condor), see --run-in-workdir
            if args.run_in_workdir:
                f.write(f'cd {workdir}\n')
            else:
                f.write('RUNDIR=${_CONDOR_SCRATCH_DIR:-$(mktemp -d)}\n')
                f.write('cd $RUNDIR\n')
            # stop on the first failing command, so a crashed step does not
            # silently fall through to the next one (e.g. a step reading a
            # truncated file left over by a previous, crashed or held attempt)
            # while still letting the job exit 0 in condor.
            f.write('set -e\n')
            # remove any step*.root left over from a previous (e.g. held or
            # crashed) attempt at this same job directory; without this,
            # cmsDriver's output step can fatally fail trying to overwrite
            # a pre-existing file of the same name (observed as a
            # "TStorageFactorySystem::Unlink ... Unsupported" error on EOS).
            f.write('rm -f step*.root\n')
            # write actual commands to run
            for cmd in job_cmds[jobidx]: f.write(cmd+'\n')
            # copy the configs and the remaining step outputs to the job directory
            # (same content as when running there directly, as expected by postprocess.py)
            if not args.run_in_workdir:
                # (including the timing summary resources.json, if any; files that do not exist are skipped)
                # (moved rather than copied: condor transfers any file left in the top level of the
                # scratch directory back to the submit directory, and removes jobs transferring >1 GB)
                f.write(f'for outfile in step*.py *.json step*.root; do if [ -e "$outfile" ]; then mv "$outfile" {workdir}/; fi; done\n')
        exes.append(jobscript)
        # copy to workdir for reference
        cmd = f'cp {jobscript} {jobscript_copy}'
        os.system(cmd)

    # make job description
    name = f'cjob_produce{tagstr}'
    jobdescriptor = name + '.txt'
    if os.path.exists(jobdescriptor) and not args.overwrite:
        raise Exception('Not yet implemented: job descriptor already exists.')
    ct.makeJobDescription(jobdescriptor, '$(script)', doqueue=False,
        proxy=args.proxy, jobflavour='tomorrow', cpus=args.nthreads, mem=args.request_memory, disk=args.request_disk * 1000)  # (condor: KiB)
    with open(jobdescriptor, 'a') as f:
        f.write('queue script from(\n')
        for exe in exes: f.write(f'    {exe}\n')
        f.write(')')

    # submit jobs or print output
    if args.submit:
        cmd = f'condor_submit {jobdescriptor}'
        print('Submitting jobs...')
        os.system(cmd)
    else:
        print(f'Job working directory {args.workdir} has been prepared.')
        print(f'Check if everything looks fine, then run condor_submit {jobdescriptor} to submit the jobs.')
