# HGCal event dumper (flower event files)

`python/dump_events_cfg.py` writes everything needed for the flower plots and animations
(`analysis/off-topic/flowers-of-shiva`) into one flat ROOT file:
RecHits, LayerClusters, Tracksters, TICLCandidates, and the truth particles (Branches) with their simulated hits.
The file can be read without CMSSW or ROOT with `analysis/off-topic/flowers-of-shiva/flowerdata.py` (needs only uproot);
the format is described in `analysis/off-topic/flowers-of-shiva/DATAFORMAT.md`.

This package has no plugins of its own: the job runs the dumpers of `../RecHitDumper`, `../LayerClusterDumper` and
`../TruthHitDumper` (all with `selection=all` and no energy thresholds) in one process,
so all trees are filled for the same events, in the same order (entry i is the same event in every tree).
The module labels are the directories in the output file:
`rechits/rechits`, `ticl/{layerclusters,clue3d_tracksters,recovery_tracksters,linked_tracksters,candidates}`, `truth/{branches,hits}`.
See the READMEs of the three dumpers for the details of each tree.

### Usage
```
cmsRun python/dump_events_cfg.py inputFiles=file:<input.root> outputFile=<output.root> maxEvents=<N> \
    [level=signal] [includeCompletion=True|False] [tracksters=ticlTrackstersCLUE3DHigh] [geometry=ExtendedRun4D127]
```
- `level`, `includeCompletion`: truth level of the truth particles, as in `../TruthHitDumper`.
- The geometry (default D127) and era (Phase2C26I13M9) must match the input file.
- The input file must contain the truth graph (`truthLogicalGraphProducer`, `truthLogicalGraphHitIndexProducer`)
  and the HGCAL simulated hits (`g4SimHits:HGCHits*`), as the MultiPion10 samples do.
- Only the needed products are read from the input file (`inputCommands`):
  reading all products fails in CMSSW_20_1_0_pre5 with a ROOT dictionary error for TrackingParticle refs.
