import FWCore.ParameterSet.Config as cms

# Neutrino gun: an "empty" signal event (the neutrino leaves no trace in the detector),
# so that with pileup mixing the event contains only pileup.
# Typically used for occupancy and trigger rate studies.
generator = cms.EDProducer("FlatRandomEGunProducer",
    PGunParameters = cms.PSet(
        PartID = cms.vint32(12),
        MinE = cms.double(9.99),
        MaxE = cms.double(10.01),
        MinEta = cms.double(-4.0),
        MaxEta = cms.double(4.0),
        MinPhi = cms.double(-3.14159265359),
        MaxPhi = cms.double(3.14159265359),
    ),
    Verbosity = cms.untracked.int32(0),
    psethack = cms.string('single neutrino E 10'),
    AddAntiParticle = cms.bool(False),
    firstRun = cms.untracked.uint32(1)
)
