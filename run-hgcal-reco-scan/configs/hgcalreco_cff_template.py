# CMSSW config file for HGCAL reconstruction

# Note:
# This config file runs a compact HGCAL/TICL re-reconstruction, including
# LayerClusters, Tracksters, TICL candidates, and the association products
# needed by the analysis scripts in this repository.


import FWCore.ParameterSet.Config as cms
TEMPLATE_ERA_IMPORT

# initialize process
# note: make sure the era matches the one used for sample production!
#       otherwise the re-reco might not match the central reco even with the same CLUE parameters.
processName = "HGCALTICL"
process = cms.Process(processName, TEMPLATE_ERA)

# load basic configs
process.load("FWCore.MessageLogger.MessageLogger_cfi")
process.load("Configuration.StandardSequences.Accelerators_cff") # for the @alpaka modules
process.load("Configuration.StandardSequences.MagneticField_cff")
process.load("Configuration.StandardSequences.FrontierConditions_GlobalTag_cff")
process.load("Configuration.Geometry.TEMPLATE_GEOMETRY_cff")
process.load("Configuration.Geometry.TEMPLATE_GEOMETRYReco_cff")
process.load("RecoTracker.Configuration.RecoTracker_cff")
process.load("RecoLocalCalo.Configuration.hgcalLocalReco_cff")
process.load("RecoHGCal.Configuration.recoHGCAL_cff")

# set global tag
from Configuration.AlCa.GlobalTag import GlobalTag
process.GlobalTag = GlobalTag(process.GlobalTag, "TEMPLATE_GLOBAL_TAG", "")

# set input file(s)
# note: duplicate checking is disabled because independently-produced sample-production
# files are not guaranteed to have globally unique (run, lumiblock, event) numbers
# (e.g. several files can all start at run 1, event 1); without this, PoolSource would
# silently drop all "duplicate"-numbered events beyond the first file.
process.source = cms.Source("PoolSource",
    fileNames = cms.untracked.vstring(
        TEMPLATE_INPUT_FILES
    ),
    duplicateCheckMode = cms.untracked.string('noDuplicateCheck')
)
process.maxEvents = cms.untracked.PSet(input = cms.untracked.int32(int('TEMPLATE_MAX_EVENTS')))

# Whether to also run the CaloParticle/SimCluster-based truth associations
# (SimTracksters, LayerCluster <-> CaloParticle/SimCluster and Trackster <-> SimTrackster
# associations) and store CaloParticles/SimClusters in the output.
# Off by default: the default truth reference is the MC-truth graph (see below),
# and the CaloParticle/SimCluster chain takes about 2/3 of the processing time in PU200 samples.
useCaloTruth = TEMPLATE_CALO_TRUTH

# Performance options (see run-hgcal-reco-scan/speedup-notes.md; the defaults in tools/hgcalrecotools.py::build_config
# reproduce the original behaviour):
# - numberOfThreads: number of threads (and streams) of cmsRun
#   (note: with several threads, the events can be written in a different order than in the input).
# - inputIsPreClue: the input files are outputs of run-hgcal-reco-scan/prepare_inputs.py, which contain the EE and HSci
#   LayerClusters (independent of the HSi CLUE parameters), so these are not recomputed here
#   (only valid if no EE or HSci LayerCluster parameters are changed).
# - slimOutput: only store the products read by analysis/efficiency/calculate_associations.py (without the truth graph,
#   which is then read from a truth cache instead, see analysis/efficiency/make_truth_cache.py), and only run the
#   truth graph Trackster associations for the TICLCandidates (the only ones read); modules whose products are neither
#   stored nor used do not run. Not used together with useCaloTruth.
numberOfThreads = int('TEMPLATE_NTHREADS')
inputIsPreClue = TEMPLATE_PRECLUE
slimOutput = TEMPLATE_SLIM_OUTPUT and not useCaloTruth
process.options.numberOfThreads = numberOfThreads
process.options.numberOfStreams = 0

########################
# Run basic HGCAL reco #
########################

# load modules for HGCAL reconstruction
# local reco (RecHits + LayerClusters)
process.load("RecoLocalCalo.Configuration.hgcalLocalReco_cff")
# TICL (Tracksters)
process.load("RecoHGCal.Configuration.recoHGCAL_cff")
# SimTracksters, used as truth targets for Trackster-level associations
# (only scheduled if useCaloTruth is set, see below)
process.load("SimCalorimetry.TICLSimProducers.SimTracksters_cff")

# Reuse the HGCAL RecHits stored in the sample-production output. This keeps
# the configurable part of this re-reco step at the LayerCluster/TICL level,
# avoiding the expensive and fixed digi -> uncalibrated rechit -> rechit part.
inputRecHitProcess = "RECO"
process.hgcalLayerClustersEE.recHits = cms.InputTag("HGCalRecHit", "HGCEERecHits", inputRecHitProcess)
process.hgcalLayerClustersHSi.recHits = cms.InputTag("HGCalRecHit", "HGCHEFRecHits", inputRecHitProcess)
process.hgcalLayerClustersHSci.recHits = cms.InputTag("HGCalRecHit", "HGCHEBRecHits", inputRecHitProcess)
if hasattr(process, "hgcalLayerClustersHFNose"):
    process.hgcalLayerClustersHFNose.recHits = cms.InputTag("HGCalRecHit", "HGCHFNoseRecHits", inputRecHitProcess)

# add HGCAL reconstruction to the path to execute
process.hgcalLayerClusterTask = cms.Task(
    process.hgcalLayerClustersEE,
    process.hgcalLayerClustersHSi,
    process.hgcalLayerClustersHSci,
    process.hgcalMergeLayerClusters,
    # TICL geometry EventSetup producers (needed from CMSSW_20_1_X onwards);
    # in the central reco they are part of the HGCAL local reco task.
    process.ticlGeomESProducer,
    process.ticlGeomLookupESProducer,
    process.ticlGeomLayersESProducer,
    process.ticlGeomWithBarrelESProducer,
    process.ticlGeomWithBarrelLookupESProducer
)
if hasattr(process, "hgcalLayerClustersHFNose"):
    process.hgcalLayerClusterTask.add(process.hgcalLayerClustersHFNose)
if inputIsPreClue:
    # EE and HSci LayerClusters from the input (see above)
    process.hgcalLayerClusterTask.remove(process.hgcalLayerClustersEE)
    process.hgcalLayerClusterTask.remove(process.hgcalLayerClustersHSci)
    del process.hgcalLayerClustersEE, process.hgcalLayerClustersHSci
process.hgcalLayerClusterSequence = cms.Sequence(process.hgcalLayerClusterTask)
process.iterTICLSequence = cms.Sequence(process.iterTICLTask)
process.hgcal_step = cms.Path(
    process.hgcalLayerClusterSequence
    * process.iterTICLSequence)

################################################
# Calculate and parse sim to reco associatiors #
################################################

# note: the modules below are always defined, but the CaloParticle/SimCluster-based ones
#       are only added to the path (and hence only run) if useCaloTruth is set.

# load modules for calculating association scores between objects
process.load('SimCalorimetry.HGCalAssociatorProducers.LCToCPAssociation_cfi');
process.load('SimCalorimetry.HGCalAssociatorProducers.LCToSCAssociation_cfi');
process.load('SimCalorimetry.HGCalSimProducers.hgcHitAssociation_cfi');
process.load('SimCalorimetry.HGCalAssociatorProducers.LCToTSAssociator_cfi');
process.load('SimCalorimetry.HGCalAssociatorProducers.TSToSimTSAssociation_cfi');

# The HGCal LC association score producers default to hardScatterOnly=True.
# That is fine for no-PU validation, but in PU samples it intentionally drops
# all CaloParticles/SimClusters with eventId != 0. Downstream TC association then
# sees many pileup-created TICLCandidates as having zero overlap with any
# CaloParticle. Keep PU truth in the association products; the analysis can
# still select primary-interaction CaloParticles after the full mapping is made.
process.lcAssocByEnergyScoreProducer.hardScatterOnly = cms.bool(False)
process.scAssocByEnergyScoreProducer.hardScatterOnly = cms.bool(False)

# set layer clusters, rechits, and calo particles to use as input for association scores
process.recHitMapProducer.hits = cms.VInputTag(
        cms.InputTag("HGCalRecHit", "HGCEERecHits", inputRecHitProcess),
        cms.InputTag("HGCalRecHit", "HGCHEFRecHits", inputRecHitProcess),
        cms.InputTag("HGCalRecHit", "HGCHEBRecHits", inputRecHitProcess),
)
process.layerClusterCaloParticleAssociation.label_lc = cms.InputTag("hgcalMergeLayerClusters", "", processName)
process.layerClusterCaloParticleAssociation.label_cp = cms.InputTag("mix", "MergedCaloTruth", "HLT")
process.layerClusterSimClusterAssociation.label_lcl = cms.InputTag("hgcalMergeLayerClusters", "", processName)
process.layerClusterSimClusterAssociation.label_scl = cms.InputTag("mix", "MergedCaloTruth", "HLT")
process.ticlSimTracksters.simclusters = cms.InputTag("mix", "MergedCaloTruth", "HLT")
process.ticlSimTracksters.caloparticles = cms.InputTag("mix", "MergedCaloTruth", "HLT")
process.ticlSimTracksters.MtdSimTracksters = cms.InputTag("mix", "MergedMtdTruthST", "HLT")
process.ticlSimTracksters.trackingParticles = cms.InputTag("mix", "MergedTrackTruth", "HLT")
process.ticlSimTracksters.layerClusterSimClusterAssociator = cms.InputTag("layerClusterSimClusterAssociation")
process.ticlSimTracksters.layerClusterCaloParticleAssociator = cms.InputTag("layerClusterCaloParticleAssociation")
process.ticlSimTracksters.recoTracks = cms.InputTag("generalTracks", "", "RECO")
process.ticlSimTracksters.tpToTrack = cms.InputTag("trackingParticleRecoTrackAsssociation", "", "RECO")
process.ticlSimTracksters.simTrackToTPMap = cms.InputTag("simHitTPAssocProducer", "simTrackToTP", "RECO")
# From CMSSW_20_1_X onwards, ticlSimTracksters also optionally uses GSF tracks and their
# TrackingParticle association. Neither is in the input (and the association cannot be
# recomputed from it), so drop the association module; ticlSimTracksters handles their absence.
process.ticlSimTrackstersTask.remove(process.trackingParticleGsfTrackAssociation)
del process.trackingParticleGsfTrackAssociation

# Build Trackster-to-SimTrackster association maps for both the CP-derived
# ("fromCPs") and the SimCluster-derived (inclusive, unlabeled instance)
# SimTrackster collections, so TICLCandidate-level metrics can be computed
# against either truth object (see calculate_associations.py --gen_level).
# Caution: in CMSSW_17_0_0_pre2 the inclusive collection could contain
# zero-denominator SimTracksters for PU samples with very large EE CLUE2D
# delta_c values, which tripped an assertion in the central associator; this
# has not reappeared in CMSSW_20_0_0_pre1 testing so far, but has not been
# stress-tested against PU200 samples either - watch for this if it recurs.
process.allTrackstersToSimTrackstersAssociationsByLCs.simTracksterCollections = cms.VInputTag(
    cms.InputTag("ticlSimTracksters", "fromCPs"),
    cms.InputTag("ticlSimTracksters"),
)

# initialize association map flatteners
process.flattenLCToCP = cms.EDProducer(
    "FlattenLCToCPAssociator",
    src = cms.InputTag("layerClusterCaloParticleAssociation"),
    dest = cms.string("layerClusterCaloParticleAssociationFlat")
)
process.flattenLCToSC = cms.EDProducer(
    "FlattenLCToSCAssociator",
    src = cms.InputTag("layerClusterSimClusterAssociation"),
    dest = cms.string("layerClusterSimClusterAssociationFlat")
)
process.flattenCPToLC = cms.EDProducer(
    "FlattenCPToLCAssociator",
    src = cms.InputTag("layerClusterCaloParticleAssociation"),
    dest = cms.string("caloParticleLayerClusterAssociationFlat")
)
process.flattenSCToLC = cms.EDProducer(
    "FlattenSCToLCAssociator",
    src = cms.InputTag("layerClusterSimClusterAssociation"),
    dest = cms.string("simClusterLayerClusterAssociationFlat")
)
process.flattenLCToCLUE3DTrackster = cms.EDProducer(
    "FlattenLCToTSAssociator",
    src = cms.InputTag("allLayerClusterToTracksterAssociations", "ticlTrackstersCLUE3DHigh"),
    dest = cms.string("layerClusterCLUE3DTracksterAssociationFlat"),
    second = cms.string("TS")
)
process.flattenLCToMergeTrackster = cms.EDProducer(
    "FlattenLCToTSAssociator",
    src = cms.InputTag("allLayerClusterToTracksterAssociations", "ticlCandidate"),
    dest = cms.string("layerClusterMergeTracksterAssociationFlat"),
    second = cms.string("TS")
)
process.flattenCLUE3DTracksterToCPSimTrackster = cms.EDProducer(
    "FlattenTSToTSAssociator",
    src = cms.InputTag("allTrackstersToSimTrackstersAssociationsByLCs", "ticlTrackstersCLUE3DHighToticlSimTrackstersfromCPs"),
    dest = cms.string("clue3DTracksterCPSimTracksterAssociationFlat"),
    first = cms.string("TS"),
    second = cms.string("SimTS")
)
process.flattenMergeTracksterToCPSimTrackster = cms.EDProducer(
    "FlattenTSToTSAssociator",
    src = cms.InputTag("allTrackstersToSimTrackstersAssociationsByLCs", "ticlCandidateToticlSimTrackstersfromCPs"),
    dest = cms.string("mergeTracksterCPSimTracksterAssociationFlat"),
    first = cms.string("TS"),
    second = cms.string("SimTS")
)
# SimCluster-derived (inclusive ticlSimTracksters instance) equivalents of the two
# associations above. The instance name has no "fromCPs" suffix since the
# InputTag instance is empty for the inclusive SimTrackster collection.
process.flattenCLUE3DTracksterToSCSimTrackster = cms.EDProducer(
    "FlattenTSToTSAssociator",
    src = cms.InputTag("allTrackstersToSimTrackstersAssociationsByLCs", "ticlTrackstersCLUE3DHighToticlSimTracksters"),
    dest = cms.string("clue3DTracksterSCSimTracksterAssociationFlat"),
    first = cms.string("TS"),
    second = cms.string("SimTS")
)
process.flattenMergeTracksterToSCSimTrackster = cms.EDProducer(
    "FlattenTSToTSAssociator",
    src = cms.InputTag("allTrackstersToSimTrackstersAssociationsByLCs", "ticlCandidateToticlSimTracksters"),
    dest = cms.string("mergeTracksterSCSimTracksterAssociationFlat"),
    first = cms.string("TS"),
    second = cms.string("SimTS")
)

# add association scores to the path to execute
# (reco-only associations always, CaloParticle/SimCluster-based ones only if useCaloTruth is set)
process.hgcalAssociatorTask = cms.Task(
    process.recHitMapProducer,
    process.allLayerClusterToTracksterAssociations,
    process.flattenLCToCLUE3DTrackster,
    process.flattenLCToMergeTrackster,
)
if useCaloTruth:
    for module in [
        process.ticlSimTrackstersTask,
        process.lcAssocByEnergyScoreProducer,
        process.scAssocByEnergyScoreProducer,
        process.layerClusterCaloParticleAssociation,
        process.layerClusterSimClusterAssociation,
        process.allTrackstersToSimTrackstersAssociationsByLCs,
        process.flattenLCToCP,
        process.flattenLCToSC,
        process.flattenCPToLC,
        process.flattenSCToLC,
        process.flattenCLUE3DTracksterToCPSimTrackster,
        process.flattenMergeTracksterToCPSimTrackster,
        process.flattenCLUE3DTracksterToSCSimTrackster,
        process.flattenMergeTracksterToSCSimTrackster,
    ]: process.hgcalAssociatorTask.add(module)
else:
    # the LayerCluster-to-Trackster associations include the SimTracksters by default;
    # restrict them to the reco Trackster collections (the SimTracksters are not produced).
    process.allLayerClusterToTracksterAssociations.tracksterCollections = cms.VInputTag(
        *[t for t in process.allLayerClusterToTracksterAssociations.tracksterCollections
          if t.getModuleLabel() != "ticlSimTracksters"])
process.hgcal_step.associate(process.hgcalAssociatorTask)

##########################################
# Calculate and parse truth graph        #
# to reco associations (if available)   #
##########################################

# The MC-truth graph (see PhysicsTools/TruthInfo) is only present in the input
# if it was produced with sample-production's --output-mode truth,
# so check the first input file and only schedule the associations if it is there.
def input_has_truth_graph(filename):
    import ROOT
    if filename.startswith('file:'): filename = filename[len('file:'):]
    f = ROOT.TFile.Open(filename)
    if not f or f.IsZombie(): return False
    events = f.Get("Events")
    found = bool(events) and any(b.GetName().startswith("truthGraph_truthLogicalGraphProducer_")
                                 for b in events.GetListOfBranches())
    f.Close()
    return found
useTruthGraph = input_has_truth_graph(str(process.source.fileNames[0]))
print(f'Truth graph found in input: {useTruthGraph}')

# Trackster collections (from this re-reco process) to associate to truth Branches
truthGraphTracksterCollections = ["ticlTrackstersCLUE3DHigh", "ticlCandidate"] if not slimOutput else ["ticlCandidate"]
# Whether to also associate the LayerClusters to truth Branches
# (with a custom producer, see cmssw_packages/HGCalCustomization/HGCalAssociations)
truthGraphLayerClusters = True

if useTruthGraph:
    from SimGeneral.TruthGraphAssociatorProducers.truthGraphAssociators_cff import (
        truthBranchTargets, truthBranchTracksterAssociators)
    from SimGeneral.TruthGraphAssociatorProducers.truthGraphAssociationLabels_cff import (
        truthBranchWorkingPointsPSet)

    # truth targets: candidate truth Branches and efficiency denominators per truth level
    process.truthBranchTargets = truthBranchTargets.clone()

    # Trackster to truth Branch associations
    # note: the reco collections and layer clusters are taken from this re-reco process,
    #       the rechits from the input; the barrel PF rechits (not in the input) are not needed.
    process.truthBranchTracksterAssociators = truthBranchTracksterAssociators.clone(
        recoCollections = cms.VInputTag(*[cms.InputTag(c, "", processName) for c in truthGraphTracksterCollections]),
        layerClusters = cms.InputTag("hgcalMergeLayerClusters", "", processName),
        hgcalRecHits = cms.VInputTag(
            cms.InputTag("HGCalRecHit", "HGCEERecHits", inputRecHitProcess),
            cms.InputTag("HGCalRecHit", "HGCHEFRecHits", inputRecHitProcess),
            cms.InputTag("HGCalRecHit", "HGCHEBRecHits", inputRecHitProcess),
        ),
        pfRecHits = cms.VInputTag(),
    )
    process.truthGraphAssociatorTask = cms.Task(
        process.truthBranchTargets,
        process.truthBranchTracksterAssociators
    )
    # (associator label, collection key, short name of reco object) for the flatteners below
    truthGraphMaps = [("truthBranchTracksterAssociators", c, "TS") for c in truthGraphTracksterCollections]

    # LayerCluster to truth Branch associations
    # note: same inputs and working points as for the Tracksters above.
    if truthGraphLayerClusters:
        process.layerClusterToTruthBranchAssociator = cms.EDProducer(
            "LayerClusterToTruthBranchAssociatorProducer",
            src = process.truthBranchTracksterAssociators.src,
            hitIndex = process.truthBranchTracksterAssociators.hitIndex,
            layerClusters = process.truthBranchTracksterAssociators.layerClusters,
            hgcalRecHits = process.truthBranchTracksterAssociators.hgcalRecHits,
            targetsSrc = process.truthBranchTracksterAssociators.targetsSrc,
            assignableTargetsSrc = process.truthBranchTracksterAssociators.assignableTargetsSrc,
            denominatorDetectors = process.truthBranchTracksterAssociators.denominatorDetectors,
            key = cms.string("hgcalMergeLayerClusters"),
            workingPointNames = cms.vstring(*truthBranchWorkingPointsPSet.names),
            adaptiveReverseWeight = cms.vdouble(*truthBranchWorkingPointsPSet.adaptiveReverseWeight),
            adaptiveMaxReverseScore = cms.vdouble(*truthBranchWorkingPointsPSet.adaptiveMaxReverseScore),
        )
        process.truthGraphAssociatorTask.add(process.layerClusterToTruthBranchAssociator)
        truthGraphMaps.append(("layerClusterToTruthBranchAssociator", "hgcalMergeLayerClusters", "LC"))

    # initialize association map flatteners
    # (one reco-to-truth map per working point, and one truth-to-reco map, per collection)
    for associator, collection, reconame in truthGraphMaps:
        maps = [("RecoToTruth" + wp, reconame, "Branch") for wp in truthBranchWorkingPointsPSet.names]
        maps.append(("TruthToReco", "Branch", reconame))
        for mapname, first, second in maps:
            label = f"flatten{collection[0].upper()}{collection[1:]}{mapname}"
            setattr(process, label, cms.EDProducer(
                "FlattenTruthBranchAssociator",
                src = cms.InputTag(associator, collection + mapname),
                dest = cms.string(f"{collection}{mapname}Flat"),
                first = cms.string(first),
                second = cms.string(second)
            ))
            process.truthGraphAssociatorTask.add(getattr(process, label))
    process.hgcal_step.associate(process.truthGraphAssociatorTask)

##########################
# Parameter modification #
##########################
TEMPLATE_MOD

#########################
# Define output content #
#########################

# set output
# note: only store output products that might be of any use for calculating efficiency,
#       for maximal file size efficiency and faster downstream steps.
#       to be finetuned later.
# note: also only store the version resulting from this reconstruction,
#       and not the "HLT" or "RECO" versions resulting from the default reconstruction chain.
process.out = cms.OutputModule("PoolOutputModule",
    fileName = cms.untracked.string("hgcalreco_out.root"),
    outputCommands = cms.untracked.vstring(
        "drop *",
        # reco-level output
        f"keep *_hgcalMergeLayerClusters_*_{processName}",
        f"keep *_ticlTracksters*_*_{processName}", # includes Tracksters and ticlCandidates in v4.
        f"keep *_ticlTracksterLinks*_*_{processName}", # linked Tracksters in TICLv5.
        f"keep *_ticlCandidate_*_{processName}", # in v5, ticlCandidates have been moved to a separate module.
        f"keep *_pfTICL_*_{processName}", # full PF candidate collection from TICL.
        # MC-truth graph (see PhysicsTools/TruthInfo), only
        # present if the input was produced with sample-production's
        # --output-mode truth; harmless no-op "keep" otherwise. Not produced
        # by this re-reco process, so the process is wildcarded.
        # note: the truth graph hit index (truthLogicalGraphHitIndexProducer) and the
        #       TruthGraph_mix product are only needed for the associations in this process
        #       and are not stored (they are large, and still available in the input files).
        "keep *_truthLogicalGraphProducer_*_*",
        # truth Branch targets and denominators (only if truth graph is present, see above)
        f"keep *_truthBranchTargets_*_{processName}",
        # links and associations
        f"keep *_flatten*_*_{processName}",
    )
)
if useCaloTruth:
    # CaloParticle/SimCluster-based truth (see useCaloTruth above)
    process.out.outputCommands.extend([
        f"keep *_ticlSimTracksters*_*_{processName}",
        "keep *_mix_MergedCaloTruth_*",
    ])

if slimOutput:
    # only the products read by calculate_associations.py (see analysis/configs/input_config_customreco_*.json),
    # without the truth graph (see above)
    process.out.outputCommands = cms.untracked.vstring(
        "drop *",
        f"keep *_hgcalMergeLayerClusters_*_{processName}",
        f"keep *_ticlCandidate_*_{processName}",
        f"keep *_pfTICL_*_{processName}",
        f"keep *_flattenHgcalMergeLayerClustersRecoToTruthFixed_*_{processName}",
        f"keep *_flattenHgcalMergeLayerClustersTruthToReco_*_{processName}",
        f"keep *_flattenTiclCandidateRecoToTruthFixed_*_{processName}",
    )
# faster (de)compression than the default (larger files, but these are temporary)
process.out.compressionAlgorithm = cms.untracked.string("LZ4")
process.out.compressionLevel = cms.untracked.int32(4)
process.outpath = cms.EndPath(process.out)
