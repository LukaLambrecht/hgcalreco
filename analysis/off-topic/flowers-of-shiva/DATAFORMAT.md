# Flower event files: data format

The flower plots and animations are made from "flower event files": one ROOT file per sample, with everything
needed for the plots, for a number of simulated collision events in the CMS endcap calorimeter (HGCAL).
No ROOT or CMS software are needed to read them: the reader `flowerdata.py` needs only `numpy` and `uproot`
(`pip install uproot`).


## Reading the file

```python
import flowerdata

events = flowerdata.read_events('events.root', nevents=10)   # list of events
ev = events[0]                    # event at index 0 (i.e. the first event in the file)
x = ev['rechits']['x']            # numpy array of RecHit x-coordinates, one entry per RecHit of this event
e = ev['rechits']['energy']       # same, but RecHit energy instead of x-coordinate
eta = ev['candidates']['eta']     # numpy array of reconstructed particle eta-coordinates, one entry per reco particle
print(ev['run'], ev['lumi'], ev['event'])   # event identifiers
```

- Read only what you need, which is much faster for the large collections:
  `flowerdata.read_events(f, collections=['rechits'], fields={'rechits': ['x', 'y', 'z', 'layer']})`.
- `first=` and `nevents=` select a range of events (0-based).
- `flowerdata.concatenate(events, 'rechits')` merges a collection over several events, for example to draw them
  in one picture. It adds a field `event_number`.
- `python3 flowerdata.py events.root` prints the number of events and the fields of every collection.

Each collection is a dict of numpy arrays of equal length: one entry per object, the same row in every field.


## Physics picture

A collision produces particles that fly out from the centre of the detector (the origin) and shower in the
calorimeter. The calorimeter has two endcaps, at positive and negative `z`, each with 47 layers of small cells.
The objects below go from small to large, and each stage is built out of the previous one:

1. **RecHits**: energy measured in a single cell.
2. **LayerClusters**: RecHits of one layer grouped into a 2D cluster.
3. **Tracksters**: LayerClusters of several layers grouped into a 3D shower, with a direction (axis).
   There are three kinds: CLUE3D Tracksters, recovery Tracksters (single LayerClusters left over by CLUE3D),
   and linked Tracksters (CLUE3D and recovery Tracksters merged into a full particle shower).
4. **Candidates**: the reconstructed particles (TICLCandidates), made of linked Tracksters, possibly with a
   track from the inner tracker.

The **truth** collections are the simulated ("true") particles (`truthparticles`) and the energy they deposited
in each cell (`truthhits`). Comparing truth with reconstruction shows how well the reconstruction works.


## Units and conventions

- Positions `x`, `y`, `z` in cm. The origin is the collision point, `z` is along the beam, and the two endcaps
  are at `z` > 0 and `z` < 0 (`|z|` from about 322 to 513 cm). The field `zside` is +1 or -1.
- Energies in GeV, times in ns.
- `layer`: 1 to 47, counted from the front of the endcap. Layers 1 to 26 are the electromagnetic section,
  27 to 47 the hadronic section.
- `detector`: 8 = electromagnetic section (silicon), 9 = hadronic section (silicon), 10 = hadronic section
  (scintillator).
- `detid`: unique cell identifier. It links truth hits to RecHits.
- Index fields (`..._index`) are row numbers in another collection **of the same event**: e.g. `candidate_index`
  is a row in `candidates`. -1 means "none".


## Collections

### `rechits`
About 25k per event without pileup, about 465k per event with pileup (PU200).

| field | meaning |
|---|---|
| `detid` | cell identifier |
| `x`, `y`, `z` | cell position (cm) |
| `energy` | measured energy (GeV) |
| `time` | measured time (ns) |
| `layer`, `zside`, `detector` | see conventions |
| `thickness` | silicon thickness (µm), 0 for scintillator |
| `lc_index` | row in `layerclusters` of the LayerCluster it belongs to (-1 if none; if shared, the one with the largest fraction) |
| `lc_fraction` | fraction of the RecHit energy given to that LayerCluster |
| `trackster_index` | row in `clue3d_tracksters` of the Trackster its LayerCluster belongs to (-1 if none) |

### `layerclusters`

| field | meaning |
|---|---|
| `x`, `y`, `z` | position (cm) |
| `energy` | energy (GeV) |
| `layer`, `zside`, `detector` | see conventions |
| `nhits` | number of RecHits |
| `lc_index` | its own row (equal to the row number) |
| `trackster_index` | row in `clue3d_tracksters` of the Trackster it belongs to (-1 if none; if in several, the first) |
| `ntracksters` | number of CLUE3D Tracksters it belongs to |
| `recovery_index` | row in `recovery_tracksters` of the Trackster it belongs to (-1 if none) |
| `linked_index` | row in `linked_tracksters` of the Trackster it ends up in (-1 if none) |
| `nlinked` | number of linked Tracksters it ends up in |
| `candidate_index` | row in `candidates` of the reconstructed particle it ends up in (-1 if none) |

### `clue3d_tracksters`, `recovery_tracksters`, `linked_tracksters`
The three kinds of Tracksters, one collection each, all with the same fields (except `linked_index`, which only the CLUE3D and recovery Tracksters have).

| field | meaning |
|---|---|
| `index` | its own row |
| `raw_energy` | energy (GeV) |
| `x`, `y`, `z` | barycentre (cm) |
| `axis_x`, `axis_y`, `axis_z` | direction of the shower (unit vector, arbitrary sign; all zero if not computed, e.g. for single-LayerCluster recovery Tracksters) |
| `sigma_pca` | spread of the shower along its axis (cm) |
| `nlcs` | number of LayerClusters |
| `linked_index` | row in `linked_tracksters` of the linked Trackster it ends up in (-1 if none; not in `linked_tracksters` itself) |
| `candidate_index` | row in `candidates` of the reconstructed particle it ends up in (-1 if none) |

### `candidates`
Reconstructed particles.

| field | meaning |
|---|---|
| `index` | its own row |
| `energy`, `raw_energy` | calibrated and uncalibrated energy (GeV) |
| `eta`, `phi` | direction (pseudorapidity, azimuthal angle) |
| `pdgid`, `charge` | particle type (PDG code, e.g. ±211 = charged pion, 22 = photon, 130 = neutral hadron) and charge |
| `has_track` | 1 if it has a track from the inner tracker |
| `nlinked` | number of linked Tracksters |
| `x`, `y`, `z` | energy-weighted barycentre of its showers (cm; NaN if it has none) |

### `truthparticles`
Simulated particles (by default the primary particles produced in the collision;
their decay and shower products are included in their hits).

| field | meaning |
|---|---|
| `index` | its own row |
| `particle_id` | identifier in the simulation |
| `pdgid` | particle type (PDG code) |
| `energy`, `pt`, `eta`, `phi` | energy (GeV), transverse momentum (GeV) and direction |
| `vx`, `vy`, `vz`, `vt` | production point (cm) and time (ns) |
| `is_signal` | 1 if from the main collision (always 1 without pileup) |
| `is_completion` | 1 if added as an extra particle (only with the dump option `includeCompletion`) |
| `nhits` | number of truth hits |
| `hit_energy` | sum of its simulated hit energies (GeV) |

### `truthhits`
Simulated energy deposits, summed per particle and cell.

| field | meaning |
|---|---|
| `branch_index` | row in `truthparticles` of the particle that made it |
| `detid` | cell identifier (same cell as the RecHit with the same `detid`) |
| `x`, `y`, `z` | cell position (cm) |
| `energy` | simulated deposited energy (GeV). This is much smaller than the RecHit energy, which is calibrated to the full shower energy. |
| `time` | time of the first deposit (ns) |
| `layer`, `zside`, `detector` | see conventions |
| `rechit_energy` | energy of the RecHit in the same cell (GeV; -1 if no RecHit, e.g. below threshold) |


## Linking the collections

Every object knows which larger object it belongs to, through an index field.
The value of that field is the row of the larger object in another collection (-1 means none).

| object | field | row in |
|---|---|---|
| RecHit | `lc_index` | `layerclusters` |
| LayerCluster | `trackster_index` | `clue3d_tracksters` |
| LayerCluster | `recovery_index` | `recovery_tracksters` |
| CLUE3D or recovery Trackster | `linked_index` | `linked_tracksters` |
| LayerCluster or Trackster | `candidate_index` | `candidates` |
| truth hit | `branch_index` | `truthparticles` |

Some objects also carry the index of an object further up, so you can skip steps.
For example, a LayerCluster has `linked_index` and `candidate_index` directly.

Truth and reconstruction are not linked by an index but by the cell: a truth hit and a RecHit with the same
`detid` are in the same cell.


## Example usage

Examples, for one event `ev`.

```python
import numpy as np
R, L, C, H = ev['rechits'], ev['layerclusters'], ev['candidates'], ev['truthhits']

# candidate of each LayerCluster: LayerClusters have candidate_index directly
lc_cand = L['candidate_index']

# candidate of each RecHit, in two steps: RecHit -> LayerCluster -> candidate
rh_cand = np.full(len(R['x']), -1)
has_lc = R['lc_index'] >= 0
rh_cand[has_lc] = L['candidate_index'][R['lc_index'][has_lc]]

# from a candidate index to a candidate property: energy of the candidate of each RecHit
rh_cand_energy = np.zeros(len(R['x']))
has_cand = rh_cand >= 0
rh_cand_energy[has_cand] = C['energy'][rh_cand[has_cand]]

# RecHits in the cells hit by truth particle 0 (True/False per RecHit)
cells = H['detid'][H['branch_index'] == 0]
rh_in_particle = np.isin(R['detid'], cells)
```

Always select the entries with an index >= 0 before using an index field to look up another collection,
as in the examples. Otherwise -1 silently picks the last row, because numpy reads index -1 as "last".


## Producing the files

The files are produced with `run_dump.py`, which runs the CMSSW job
`cmssw_packages/HGCalCustomization/EventDumper/python/dump_events_cfg.py` (see its README) once per sample
and writes `events_pu.root` and `events_nopu.root` to `output_events`.
All plots and animations are then made from these files with `run_plots.py`, which needs no CMS software.
