# HGCal LayerCluster dumper

`HGCalLayerClusterDumper` (EDAnalyzer) writes the HGCAL LayerClusters into a flat TTree,
for easy reading with e.g. `uproot`, without the need for CMSSW or FWLite.
It is the equivalent of the `HGCalRecHitDumper` (see `../RecHitDumper`), but for LayerClusters.

### Usage
```
cmsRun python/dump_layerclusters_cfg.py inputFiles=file:<input.root> outputFile=<output.root> maxEvents=<N> \
    [selection=all|tracksters] [minEnergy=<GeV>] [tracksters=<label>] [geometry=ExtendedRun4D127]
```
- `selection`: keep all LayerClusters (default), or only those in a Trackster.
- `minEnergy`: minimum LayerCluster energy in GeV (default 0).
- The geometry (default D127) and era (Phase2C26I13M9) must match the input file.
- Only the LayerClusters and Tracksters are read from the input file (`inputCommands`):
  reading all products fails in CMSSW_20_1_0_pre5 with a ROOT dictionary error for TrackingParticle refs.

### Output
TTree `dumper/layerclusters`, one entry per event (`run`, `lumi`, `event`), and per LayerCluster (vectors):
- `x`, `y`, `z` (cm, LayerCluster position), `energy` (GeV)
- `layer` (1 to 47, with offset, i.e. CE-H layers continue after CE-E), `zside` (+/-1),
  `detector` (8 = CE-E, 9 = CE-H silicon, 10 = CE-H scintillator), `nhits` (number of RecHits)
- `lc_index`: index of the LayerCluster in the input collection (`hgcalMergeLayerClusters`),
  e.g. to match with the `lc_index` of the RecHit dumper.
- `trackster_index`: index of the Trackster (default `ticlTrackstersCLUE3DHigh`) the LayerCluster belongs to
  (-1 if none; for shared LayerClusters, the first Trackster), and `ntracksters`: the number of Tracksters it belongs to.
