# HGCal RecHit dumper

`HGCalRecHitDumper` (EDAnalyzer) writes the HGCAL RecHits with their positions into a flat TTree,
for easy reading with e.g. `uproot` (positions are not stored in the RecHits themselves;
they are computed from the geometry with `hgcal::RecHitTools::getPosition`).

### Usage
```
cmsRun python/dump_rechits_cfg.py inputFiles=file:<input.root> outputFile=<output.root> maxEvents=<N> \
    [selection=all|layerclusters|tracksters] [minEnergy=<GeV>] [tracksters=<label>] [geometry=ExtendedRun4D127]
```
- `selection`: keep all RecHits (default), or only those in a LayerCluster, or only those in a Trackster.
- `minEnergy`: minimum RecHit energy in GeV (default 0).
- The geometry (default D127) and era (Phase2C26I13M9) must match the input file.
- Only the RecHits, LayerClusters and Tracksters are read from the input file (`inputCommands`):
  reading all products fails in CMSSW_20_1_0_pre5 with a ROOT dictionary error for TrackingParticle refs.

Size: a PU200 event has about 465k RecHits; with `selection=all` the output is about 4.4 MB per event.

### Output
TTree `dumper/rechits`, one entry per event (`run`, `lumi`, `event`), and per RecHit (vectors):
- `detid`, `x`, `y`, `z` (cm), `energy` (GeV), `time`
- `layer` (1 to 47, with offset, i.e. CE-H layers continue after CE-E), `zside` (+/-1),
  `detector` (8 = CE-E, 9 = CE-H silicon, 10 = CE-H scintillator), `thickness` (silicon thickness in um, 0 for scintillator)
- `lc_index`, `lc_fraction`: index of the LayerCluster (in `hgcalMergeLayerClusters`) the RecHit belongs to,
  and its fraction in that LayerCluster (-1 and 0 if none; for shared RecHits, the LayerCluster with the largest fraction).
- `trackster_index`: index of the Trackster (default `ticlTrackstersCLUE3DHigh`) the LayerCluster belongs to
  (-1 if none; for shared LayerClusters, the first Trackster).
