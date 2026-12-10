# Custom sample production

### Basic instructions to use this code

First, if you run for the first time in a new CMSSW environment, run `./prepare_cmssw.sh`.
This just creates a directory in CMSSW to hold the generator fragments and recompiles.
This only needs to be done once, until you switch to a not-yet-prepared CMSSW release.
Note: this step is now done automatically by `cmssw_setup.sh` in the top directory when setting up a new CMSSW version,
so normally you do not need to run `./prepare_cmssw.sh` yourself.

Then, prepare a fragment (see [fragments](fragments) for examples),
a chain of cmsDriver commands (see [cmsdriver](cmsdriver) for examples),
and run `python3 produce.py` with the appropriate options
(use `python3 produce.py -h` to see all available options).

Which collections to keep in the output files? See the output modes below.
It seems that the option with "reduced" (`hgcal`) output is good enough for all practical purposes so far
(and probably can be trimmed even further).
This includes:
- Re-running the HGCAL-specific reconstruction on the produced samples.
- Potentially after changing some of the TICL parameters.
- Calculating purities, efficiencies and correlations.
- Calculating LayerCluster-to-CaloParticle association scores (both offline in FWLite and during the re-reco).

The only exception so far is if you want to run the full re-reco (rather than the HGCAL-specific one),
for this you need to produce the samples with the "full" output option.
But then at the time of writing there is no good reason to want to the full re-reco as opposed to the HGCAL-specific one.

### Random seeds
`produce.py` gives every random engine (generator, Geant4, pileup mixing, digitization, ...) its own seed,
different per job and per step and reproducible: (job index + 1) * 100000 + step index * 10000 + engine index.
Note: before 28 November 2026 only the generator seed was varied, so all jobs of a production had the same pileup
and noise (and a neutrino gun production consisted of identical copies of the same events).

### Threads, local scratch, resources (December 2026)
- `--nthreads` (default 4): number of threads of every cmsRun step (cmsDriver `--nThreads`) and number of requested
  CPUs per job. GEN-SIM with 4 threads was measured to be 3.3 times faster in wall time than with 1.
- By default, the steps run in the local scratch directory of the condor job, and only the cmsRun configs and the
  step outputs that are kept (all of them, or only the last one with `--remove-intermediate-output`) are copied to
  the job directory (`<workdir>/job<i>`) at the end, so `postprocess.py` works as before.
  This avoids writing and reading the large intermediate files over the network (at PU200, the DIGI-RAW output is about
  56 MB per event). `--run-in-workdir` runs the steps directly in the job directory instead, as before.
- `--request-memory` (default: 3000 MB per thread, the memory per core that the CERN condor pool grants anyway;
  more makes condor request more cores) and `--request-disk` (default 20000 MB; PU200 needs about 120 MB per event
  for all intermediate files in the scratch directory).

### Several signal particles per event with pileup
At PU200, nearly all of the cost per event comes from the pileup: DIGI with mixing and HLT take about 135 s per event
(single-threaded) whatever the signal, and about 50 of the 50.5 MB per event of the `truth` output are pileup content
(truth graph, tracks, CaloParticles/SimClusters, HGCAL digis and RecHits). Only the simulation of the signal grows with
the number of signal particles (about 12-15 s CPU per pion in GEN-SIM).
The same holds downstream (re-reco and metric calculation per event, e.g. in the hyperopt trials).
With more signal pions per event, a sample therefore gives many more truth particles per CPU hour and per GB:
`fragments/pion_gun_n10_cfi.py` has 10 pions per event (5 pi- in one endcap, each with its pi+ antiparticle in the
other one, the same convention as `pion_gun_cfi.py` with 2 per event).
The price is some overlap between signal showers: with 5 pions per endcap, about 5% of the pions have another signal
pion within dR < 0.2 (about 10% within dR < 0.3).
Measured (10 events per job, full chain GEN-SIM + DIGI/HLT with PU200 + RECO, December 2026):

| pions/event | CPU per event | CPU per pion | output per event | output per pion |
|---|---|---|---|---|
| 2  | 288 s | 144 s | 51.9 MB | 26 MB  |
| 10 | 398 s | 40 s  | 50.6 MB | 5.1 MB |
| 20 | 530 s | 27 s  | 49.4 MB | 2.5 MB |

With 4 threads (20 pions per event) the wall time per event is 3.1 times shorter than single-threaded,
but DIGI with mixing peaks at about 17 GB memory (about 8 GB single-threaded).
Nothing in the analysis code assumes a fixed number of signal particles per event (truth particles are selected per
particle with the signal flag of the truth graph, and the metrics are averaged over truth particles);
only per-event quantities (e.g. numbers of LayerClusters per event) are not comparable between samples with a different
number of signal particles.
(Not to be confused with `fragments/pion_gun_multi100_cfi.py`: 200 pions per event without pileup,
as a substitute for pileup.)
Example (PU200, 10 pions per event, 100 events per job, 4 threads):
```
python3 produce.py -f fragments/pion_gun_n10_cfi.py -c cmsdriver/chain_200X_full_PU200.json -w <output directory> \
    -n 100 -j <number of jobs> --tag pion_n10_pu200 --output-mode truth --remove-intermediate-output \
    --request-memory 18000 --proxy <proxy> --submit
```

### Output modes
The content of the output files (of the last step of the chain) is set with `--output-mode`:
- `hgcal` (default): lean content for the HGCAL-specific re-reco and the analysis scripts.
- `truth`: same as `hgcal`, plus the MC-truth graph.
- `full`: (almost) everything, needed only for the full re-reco.
- `l1trigger`: only the L1 HGCAL trigger cells, after the front-end (`l1tHGCalVFEProducer`, all trigger cells)
  and after the concentrator selection (`l1tHGCalConcentratorProducer`, the trigger cells sent to the back-end),
  plus the pileup info and the generator particles.
  To be used with a chain whose last step runs the HGCAL trigger primitive generator, see below.

### L1 HGCAL trigger cells with pileup
For trigger cell occupancy studies, use the neutrino gun fragment (an empty signal event, so that the event
contains only pileup) with the dedicated chain `chain_200X_l1trigger_PU200.json`:
GEN-SIM, then DIGI with PU200 (same pileup input as `chain_200X_full_PU200.json`) followed by only the
front-end and concentrator stages of the HGCAL trigger primitive generator (no L1 track trigger, HLT or RECO,
so much cheaper than the full chain), e.g.
```
python3 produce.py -f fragments/nu_gun_cfi.py -c cmsdriver/chain_200X_l1trigger_PU200.json \
    -w <output directory> -n <events per job> -j <number of jobs> --tag nugun_l1trigger \
    --output-mode l1trigger --request-memory 8000 --proxy <proxy> --submit
```
`postprocess.py` takes the output of the last step of the chain, whatever its number.

### Baseline reference sample
Start from this example:
```
/SinglePion_PT2to200/
Phase2Spring24DIGIRECOMiniAOD-noPU_Trk1GeV_140X_mcRun4_realistic_v4-v1/
GEN-SIM-DIGI-RAW-MINIAOD
```

Check DAS/McM for exact cmsDriver commands:
- [chain](https://cms-pdmv-prod.web.cern.ch/mcm/chained_requests?contains=TSG-Phase2Spring24DIGIRECOMiniAOD-00124&page=0&shown=15)
- [gen-sim](https://cms-pdmv-prod.web.cern.ch/mcm/requests?prepid=TSG-Phase2Spring24GS-00168&page=0&shown=549756078207)
- [digi-reco-miniaod](https://cms-pdmv-prod.web.cern.ch/mcm/requests?prepid=TSG-Phase2Spring24DIGIRECOMiniAOD-00124&page=0&shown=549756078207)

### Adding pileup
Use this as an example:
```
/SinglePion_PT2to200/
Phase2Spring24DIGIRECOMiniAOD-PU200_Trk1GeV_pilot_140X_mcRun4_realistic_v4-v1/
GEN-SIM-DIGI-RAW-MINIAOD
```

Check DAS/McM for exact cmsDriver commands:
- [chain](https://cms-pdmv-prod.web.cern.ch/mcm/chained_requests?contains=TSG-Phase2Spring24DIGIRECOMiniAOD-00123&page=0&shown=15)
- gen-sim: same as without pileup.
- [digi-reco-miniaod](https://cms-pdmv-prod.web.cern.ch/mcm/requests?prepid=TSG-Phase2Spring24DIGIRECOMiniAOD-00123&page=0&shown=549756078207). Seems very similar to the case without pileup except for the addition of `--pileup_input "dbs:/MinBias_TuneCP5_14TeV-pythia8/Phase2Spring24GS-140X_mcRun4_realistic_v4-v1/GEN-SIM" --pileup 'AVE_200_BX_25ns'` to the `step1` command.

### Switching to a different CMSSW version
Not yet clear how to do this very systematically, but here are a few pointers.

Latest available releases: see e.g. [here](https://github.com/cms-sw/cmssw/releases)

Combinations of global tags, geometries, and eras:
one can check e.g. [Configuration/PyReleaseValidation/python/upgradeWorkflowComponents.py](https://github.com/cms-sw/cmssw/blob/master/Configuration/PyReleaseValidation/python/upgradeWorkflowComponents.py).
Switch to the branch for the targeted CMSSW version, and scroll (almost) all the way down until you see something like [this](https://github.com/cms-sw/cmssw/blob/3c20d4cff8115035a716ef635a1def5cf6e66249/Configuration/PyReleaseValidation/python/upgradeWorkflowComponents.py#L3741):
```
    'Run4D123' : {
        'Geom' : 'ExtendedRun4D123',
        'HLTmenu': '@relvalRun4',
        'GT' : 'auto:phase2_realistic_T33',
        'Era' : 'Phase2C26I13M9',
        'ScenToRun' : ['GenSimHLBeamSpot','DigiTrigger','RecoGlobal', 'HARVESTGlobal', 'ALCAPhase2'],
    },
```
Unfortunately, this might still crash because it doesn't give you a full valid cmsDriver command.
For now this has been trial-and-error, and help from CG (the second best thing after actual experts).

Other than that, just check with experts.
For example, the recommended geometry at the time of writing appears to be 121, which does not seem to be the latest one.

Finding a good pileup dataset:
also a bit of trial and error.
Try to find samples on DAS with the same CMSSW verion and geometry (typically at least some RelVal samples exist),
and check which pileup dataset they are using.

### Todo
Try out other particles instead of pions by modifying the PDG ID in the generator fragment, etc.
