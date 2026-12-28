# HGCal truth hit dumper

`HGCalTruthHitDumper` (EDAnalyzer) writes the HGCAL simulated hits of the truth Branches into flat TTrees,
for easy reading with e.g. `uproot`, without the need for CMSSW or FWLite.
The Branches are the truth-graph particles (`truthLogicalGraphProducer`) with a given level flag
(default the signal level); the hits are taken from the hit index (`truthLogicalGraphHitIndexProducer`).

### Usage
```
cmsRun python/dump_truthhits_cfg.py inputFiles=file:<input.root> outputFile=<output.root> maxEvents=<N> \
    [level=signal] [includeCompletion=True|False] [signalOnly=True|False] [minEnergy=<GeV>] \
    [checkSubgraph=True|False] [geometry=ExtendedRun4D127]
```
- `level`: truth level name defining the Branches (see `PhysicsTools/TruthInfo/TruthLevels.h`; default `signal`).
- `includeCompletion`: add the caloBoundary particles not covered by the descendants of the Branches (default False).
- `signalOnly`: only keep Branches from the signal interaction (default False).
- `minEnergy`: minimum summed simulated hit energy of a Branch in GeV (default 0).
- `checkSubgraph`: cross-check the hits per Branch against `truth::SubgraphHitView` (printed with the MessageLogger).
- The geometry (default D127) and era (Phase2C26I13M9) must match the input file.

The hits of a Branch are the direct Calo hits of the Branch particle and all its descendants, restricted to HGCAL,
and summed per detid (with the earliest time).
The hit index has no times for the Calo channel in the current samples, so the hit time is taken as the
earliest `PCaloHit` time per detid of `g4SimHits:HGCHits{EE,HEfront,HEback}`.

### Output
Two TTrees, both with one entry per event (`run`, `lumi`, `event`).

TTree `dumper/branches`, per Branch (vectors):
- `index`, `particle_id` (id in the truth graph), `pdgid`, `energy` (GeV), `pt`, `eta`, `phi`
- `vx`, `vy`, `vz` (cm), `vt`: production vertex
- `is_signal`, `is_completion` (added by `includeCompletion`), `nhits`, `hit_energy` (GeV, sum of the simulated hit energies)

TTree `dumper/hits`, per hit (vectors):
- `branch_index` (index in the `branches` tree), `detid`, `x`, `y`, `z` (cm), `energy` (GeV, simulated deposit), `time` (ns)
- `layer` (1 to 47, with offset), `zside`, `detector`
- `rechit_energy`: energy of the RecHit with the same detid (GeV, -1 if none).
