# Run the HGCalRecHitDumper on an EDM file.
# Usage example:
#   cmsRun dump_rechits_cfg.py inputFiles=file:<input.root> outputFile=<output.root> maxEvents=1 \
#       [selection=all|layerclusters|tracksters] [minEnergy=<GeV>]
# Note: the geometry must match the one used for producing the input file (default: D127).

import FWCore.ParameterSet.Config as cms
from FWCore.ParameterSet.VarParsing import VarParsing
from Configuration.Eras.Era_Phase2C26I13M9_cff import Phase2C26I13M9

options = VarParsing('analysis')
options.register('selection', 'all', VarParsing.multiplicity.singleton, VarParsing.varType.string,
    'Which RecHits to keep: all, layerclusters (only those in a LayerCluster) or tracksters (only those in a Trackster)')
options.register('minEnergy', 0., VarParsing.multiplicity.singleton, VarParsing.varType.float,
    'Minimum RecHit energy (in GeV)')
options.register('tracksters', 'ticlTrackstersCLUE3DHigh', VarParsing.multiplicity.singleton, VarParsing.varType.string,
    'Input tag of the Tracksters')
options.register('geometry', 'ExtendedRun4D127', VarParsing.multiplicity.singleton, VarParsing.varType.string,
    'Geometry (as in the cmsDriver --geometry argument)')
options.setDefault('outputFile', 'rechits.root')
options.parseArguments()

process = cms.Process('DUMP', Phase2C26I13M9)
process.load('FWCore.MessageService.MessageLogger_cfi')
process.MessageLogger.cerr.FwkReport.reportEvery = 1
process.load(f'Configuration.Geometry.Geometry{options.geometry}Reco_cff')

# note: only the products needed by the dumper are read; reading all products fails in this release
#       with a ROOT dictionary parsing error for edm::Ref<vector<io_v1::TrackingParticle>>
#       (same issue as in run-hgcal-reco/README.md).
process.source = cms.Source('PoolSource',
    fileNames = cms.untracked.vstring(options.inputFiles),
    inputCommands = cms.untracked.vstring(
        'drop *',
        'keep *_HGCalRecHit_*_*',
        'keep *_hgcalMergeLayerClusters_*_*',
        f'keep *_{options.tracksters}_*_*',
    ),
    # (otherwise the kept products are dropped as well, since they are derived from dropped ones, e.g. the digis)
    dropDescendantsOfDroppedBranches = cms.untracked.bool(False),
)
process.maxEvents = cms.untracked.PSet(input=cms.untracked.int32(options.maxEvents))
process.TFileService = cms.Service('TFileService', fileName=cms.string(options.__getattr__('outputFile', noTags=True)))

from HGCalCustomization.RecHitDumper.hgcalRecHitDumper_cfi import hgcalRecHitDumper
process.dumper = hgcalRecHitDumper.clone(
    selection = options.selection,
    minEnergy = options.minEnergy,
    tracksters = options.tracksters,
)
process.p = cms.Path(process.dumper)
