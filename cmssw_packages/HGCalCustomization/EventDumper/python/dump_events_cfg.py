# Dump everything needed for the flower plots and animations into a single flat ROOT file:
# RecHits, LayerClusters, Tracksters, TICLCandidates, and the truth particles (Branches) with their simulated hits.
# It runs the RecHit, LayerCluster and truth hit dumpers of HGCalCustomization in one job,
# so all trees are filled for the same events, in the same order (entry i is the same event in every tree).
#
# Usage example:
#   cmsRun dump_events_cfg.py inputFiles=file:<input.root> outputFile=<output.root> maxEvents=10 \
#       [level=signal] [includeCompletion=True] [geometry=ExtendedRun4D127]
# Note: the geometry must match the one used for producing the input file (default: D127).
# The output format is described in analysis/off-topic/flowers-of-shiva/DATAFORMAT.md,
# and can be read without CMSSW or ROOT with analysis/off-topic/flowers-of-shiva/flowerdata.py (needs only uproot).

import FWCore.ParameterSet.Config as cms
from FWCore.ParameterSet.VarParsing import VarParsing
from Configuration.Eras.Era_Phase2C26I13M9_cff import Phase2C26I13M9

options = VarParsing('analysis')
options.register('level', 'signal', VarParsing.multiplicity.singleton, VarParsing.varType.string,
    'Truth level of the truth particles (Branches): signal, caloBoundary, or another level name of PhysicsTools/TruthInfo')
options.register('includeCompletion', False, VarParsing.multiplicity.singleton, VarParsing.varType.bool,
    'Complete the truth level with the caloBoundary particles not covered by (descendants of) a level member')
options.register('tracksters', 'ticlTrackstersCLUE3DHigh', VarParsing.multiplicity.singleton, VarParsing.varType.string,
    'Input tag of the (CLUE3D) Tracksters')
options.register('geometry', 'ExtendedRun4D127', VarParsing.multiplicity.singleton, VarParsing.varType.string,
    'Geometry (as in the cmsDriver --geometry argument)')
options.setDefault('outputFile', 'events.root')
options.parseArguments()

process = cms.Process('DUMP', Phase2C26I13M9)
process.load('FWCore.MessageService.MessageLogger_cfi')
process.MessageLogger.cerr.FwkReport.reportEvery = 1
process.load(f'Configuration.Geometry.Geometry{options.geometry}Reco_cff')

# note: only the products needed by the dumpers are read; reading all products fails in this release
#       with a ROOT dictionary parsing error for edm::Ref<vector<io_v1::TrackingParticle>>
#       (same issue as in run-hgcal-reco/README.md).
process.source = cms.Source('PoolSource',
    fileNames = cms.untracked.vstring(options.inputFiles),
    inputCommands = cms.untracked.vstring(
        'drop *',
        # reco
        'keep *_HGCalRecHit_*_*',
        'keep *_hgcalMergeLayerClusters_*_*',
        f'keep *_{options.tracksters}_*_*',
        'keep *_ticlTrackstersRecovery_*_*',
        'keep *_ticlTracksterLinks_*_*',
        'keep *_ticlCandidate_*_*',
        # truth
        'keep *_truthLogicalGraphProducer_*_*',
        'keep *_truthLogicalGraphHitIndexProducer_*_*',
        'keep *_g4SimHits_HGCHits*_*',
    ),
    # (otherwise the kept products are dropped as well, since they are derived from dropped ones, e.g. the digis)
    dropDescendantsOfDroppedBranches = cms.untracked.bool(False),
)
process.maxEvents = cms.untracked.PSet(input=cms.untracked.int32(options.maxEvents))
process.TFileService = cms.Service('TFileService', fileName=cms.string(options.__getattr__('outputFile', noTags=True)))

# the module labels are the directories in the output file: rechits/, ticl/ (LayerClusters, Tracksters, TICLCandidates) and truth/
from HGCalCustomization.RecHitDumper.hgcalRecHitDumper_cfi import hgcalRecHitDumper
from HGCalCustomization.LayerClusterDumper.hgcalLayerClusterDumper_cfi import hgcalLayerClusterDumper
from HGCalCustomization.TruthHitDumper.hgcalTruthHitDumper_cfi import hgcalTruthHitDumper
process.rechits = hgcalRecHitDumper.clone(
    selection = 'all',
    minEnergy = 0.,
    tracksters = options.tracksters,
)
process.ticl = hgcalLayerClusterDumper.clone(
    selection = 'all',
    minEnergy = 0.,
    tracksters = options.tracksters,
)
process.truth = hgcalTruthHitDumper.clone(
    level = options.level,
    includeCompletion = options.includeCompletion,
    signalOnly = False,
    minEnergy = 0.,
)
process.p = cms.Path(process.rechits + process.ticl + process.truth)
