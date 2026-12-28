# Run the HGCalTruthHitDumper on an EDM file (with the MC-truth graph, e.g. sample-production --output-mode truth).
# Usage example:
#   cmsRun dump_truthhits_cfg.py inputFiles=file:<input.root> outputFile=<output.root> maxEvents=1 \
#       [level=signal|caloBoundary|...] [includeCompletion=True] [signalOnly=True] [minEnergy=<GeV>]
# Note: the geometry must match the one used for producing the input file (default: D127).

import FWCore.ParameterSet.Config as cms
from FWCore.ParameterSet.VarParsing import VarParsing
from Configuration.Eras.Era_Phase2C26I13M9_cff import Phase2C26I13M9

options = VarParsing('analysis')
options.register('level', 'signal', VarParsing.multiplicity.singleton, VarParsing.varType.string,
    'Truth level of the Branches (signal, caloBoundary, or another level name of PhysicsTools/TruthInfo)')
options.register('includeCompletion', False, VarParsing.multiplicity.singleton, VarParsing.varType.bool,
    'Complete the level with the caloBoundary particles not covered by (descendants of) a level member')
options.register('signalOnly', False, VarParsing.multiplicity.singleton, VarParsing.varType.bool,
    'Keep only Branches from the signal interaction')
options.register('minEnergy', 0., VarParsing.multiplicity.singleton, VarParsing.varType.float,
    'Minimum total HGCAL hit energy of a Branch (in GeV)')
options.register('checkSubgraph', False, VarParsing.multiplicity.singleton, VarParsing.varType.bool,
    'Cross-check the Branch hit energies with the SubgraphHitView of the hit index (prints a summary per event)')
options.register('geometry', 'ExtendedRun4D127', VarParsing.multiplicity.singleton, VarParsing.varType.string,
    'Geometry (as in the cmsDriver --geometry argument)')
options.setDefault('outputFile', 'truthhits.root')
options.parseArguments()

process = cms.Process('DUMP', Phase2C26I13M9)
process.load('FWCore.MessageService.MessageLogger_cfi')
process.MessageLogger.cerr.FwkReport.reportEvery = 1
process.load(f'Configuration.Geometry.Geometry{options.geometry}Reco_cff')

# note: only the products needed by the dumper are read (truth graph, hit index, RecHits and simulated hits);
#       reading all products fails in this release with a ROOT dictionary parsing error
#       for edm::Ref<vector<io_v1::TrackingParticle>> (same issue as in run-hgcal-reco/README.md).
process.source = cms.Source('PoolSource',
    fileNames = cms.untracked.vstring(options.inputFiles),
    inputCommands = cms.untracked.vstring(
        'drop *',
        'keep *_truthLogicalGraphProducer_*_*',
        'keep *_truthLogicalGraphHitIndexProducer_*_*',
        'keep *_HGCalRecHit_*_*',
        'keep *_g4SimHits_HGCHits*_*',
    ),
    # (otherwise the kept products are dropped as well, since they are derived from dropped ones)
    dropDescendantsOfDroppedBranches = cms.untracked.bool(False),
)
process.maxEvents = cms.untracked.PSet(input=cms.untracked.int32(options.maxEvents))
process.TFileService = cms.Service('TFileService', fileName=cms.string(options.__getattr__('outputFile', noTags=True)))

from HGCalCustomization.TruthHitDumper.hgcalTruthHitDumper_cfi import hgcalTruthHitDumper
process.dumper = hgcalTruthHitDumper.clone(
    level = options.level,
    includeCompletion = options.includeCompletion,
    signalOnly = options.signalOnly,
    minEnergy = options.minEnergy,
    checkSubgraph = options.checkSubgraph,
)
process.p = cms.Path(process.dumper)
