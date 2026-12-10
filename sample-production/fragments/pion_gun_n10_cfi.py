import FWCore.ParameterSet.Config as cms

# Multi-pion gun with 10 signal pions per event (December 2026), meant for production with pileup:
# the cost per event of the pileup (DIGI with mixing, HLT, RECO, and of the re-reco and metric calculation
# downstream) and most of the output size do not depend on the number of signal particles, so more signal
# pions per event give many more truth particles per CPU hour and per GB than pion_gun_cfi.py (2 per event);
# see sample-production/README.md.
# Same convention as pion_gun_cfi.py, so that samples are comparable: 5 pi- with independent random
# pt/eta/phi in the +z endcap, each with its pi+ antiparticle at the mirrored direction (-px, -py, -pz)
# in the -z endcap (AddAntiParticle).
# Note: with 5 pions per endcap, about 5% of the pions have another signal pion within dR < 0.2
# (about 10% within dR < 0.3), i.e. some showers overlap.
generator = cms.EDProducer("FlatRandomPtGunProducer",
    PGunParameters = cms.PSet(
        PartID = cms.vint32(*([-211] * 5)),
        MinPt = cms.double(1.0),
        MaxPt = cms.double(50.0),
        MinEta = cms.double(1.5),
        MaxEta = cms.double(3.0),
        MinPhi = cms.double(-3.1416),
        MaxPhi = cms.double(3.1416),
    ),
    Verbosity = cms.untracked.int32(0),
    psethack = cms.string('multi pion Pt1to50, 5x pi- + 5x pi+ (antiparticles)'),
    AddAntiParticle = cms.bool(True),
    firstRun = cms.untracked.uint32(1)
)
