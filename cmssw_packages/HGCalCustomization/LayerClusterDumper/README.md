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
- Only the LayerClusters, Tracksters (CLUE3D, recovery, linked) and TICLCandidates are read from the input file (`inputCommands`):
  reading all products fails in CMSSW_20_1_0_pre5 with a ROOT dictionary error for TrackingParticle refs.

### Output
Five TTrees, all with one entry per event (`run`, `lumi`, `event`). All indices are indices in the corresponding
input collection, i.e. row numbers in the corresponding TTree.

TTree `dumper/layerclusters`, one entry per event (`run`, `lumi`, `event`), and per LayerCluster (vectors):
- `x`, `y`, `z` (cm, LayerCluster position), `energy` (GeV)
- `layer` (1 to 47, with offset, i.e. CE-H layers continue after CE-E), `zside` (+/-1),
  `detector` (8 = CE-E, 9 = CE-H silicon, 10 = CE-H scintillator), `nhits` (number of RecHits)
- `lc_index`: index of the LayerCluster in the input collection (`hgcalMergeLayerClusters`),
  e.g. to match with the `lc_index` of the RecHit dumper.
- `trackster_index`: index of the Trackster (default `ticlTrackstersCLUE3DHigh`) the LayerCluster belongs to
  (-1 if none; for shared LayerClusters, the first Trackster), and `ntracksters`: the number of Tracksters it belongs to.
- `recovery_index`: index of the recovery Trackster (`ticlTrackstersRecovery`) the LayerCluster belongs to (-1 if none).
- `linked_index`: index of the linked Trackster (`ticlTracksterLinks`) the LayerCluster ends up in (-1 if none),
  via the CLUE3D/recovery Trackster(s) it belongs to, and `nlinked`: the number of linked Tracksters it ends up in.
- `candidate_index`: index of the TICLCandidate (`ticlCandidate`) the LayerCluster ends up in (-1 if none).

Three TTrees `dumper/clue3d_tracksters` (`ticlTrackstersCLUE3DHigh`, or the `tracksters` input tag),
`dumper/recovery_tracksters` (`ticlTrackstersRecovery`) and `dumper/linked_tracksters` (`ticlTracksterLinks`),
per Trackster (vectors), all with the same columns (except `linked_index`, not in `linked_tracksters`):
- `index`: index in its collection (i.e. the row number).
- `raw_energy` (GeV), `x`, `y`, `z` (cm, barycenter), `nlcs` (number of LayerClusters)
- `axis_x`, `axis_y`, `axis_z`: principal axis (PCA eigenvector, unit vector, arbitrary sign; zero if not computed,
  e.g. for the single-LayerCluster recovery Tracksters), `sigma_pca`: spread along it (cm)
- `linked_index`: index of the linked Trackster a CLUE3D/recovery Trackster ends up in (-1 if none; not in `linked_tracksters`),
  `candidate_index`: index of the TICLCandidate it ends up in (-1 if none).

TTree `dumper/candidates`, per TICLCandidate (vectors):
- `index`, `energy`, `raw_energy` (GeV), `eta`, `phi`, `pdgid`, `charge`, `has_track`, `nlinked` (number of linked Tracksters)
- `x`, `y`, `z` (cm): energy-weighted barycenter of its linked Tracksters (NaN if none, e.g. track-only candidates).

The flower plots and animations (`analysis/off-topic/flowers-of-shiva`) use this dumper through `../EventDumper`, with `selection=all`.
