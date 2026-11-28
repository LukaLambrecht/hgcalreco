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
