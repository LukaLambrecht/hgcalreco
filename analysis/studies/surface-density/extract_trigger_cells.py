# Extract the L1 HGCAL trigger cells of each event and store them for plot_trigger_cell_density.py.
#
# Input: production files with the "l1trigger" output mode (see sample-production/README.md, e.g. a neutrino gun
# sample with PU200), which contain the trigger cells after the front-end processing (l1tHGCalVFEProducer, all trigger
# cells) and after the concentrator selection (l1tHGCalConcentratorProducer, the trigger cells sent to the back-end).
#
# Per trigger cell (of the in-time bunch crossing), for each stage: the layer (1-47, from the |z| position,
# see surfacedensitytools.py), the distance from the beam line r (cm) and the transverse energy in MIPs (mipPt),
# the latter two as float16 (about 1 MB per PU200 event), and the scintillator ring number from the detector id
# (0 for silicon);
# event_offsets_<stage> gives the first trigger cell of each event. Both endcaps are stored together.
#
# This is the slow step (~140k trigger cells per PU200 event after the front-end); the plotting runs on its output.
#
# Example: python3 extract_trigger_cells.py -i <production files> -o <output npz file>


import os
import sys
import glob
import time
import argparse
import numpy as np

thisdir = os.path.dirname(os.path.abspath(__file__))
sys.path.append(thisdir)

from surfacedensitytools import LAYERS, LAYER_Z


DEFAULT_INPUT = '/eos/home-l/llambrec/hgcalreco-data/production/NuGun_201X_D127_PU200_l1trigger'
DEFAULT_OUTPUT = '/eos/home-l/llambrec/hgcalreco-data/surface-density/trigger_cells_NuGun_201X_D127_PU200.npz'

# trigger cell stages: name -> (module label, instance label)
STAGES = {
    'vfe': ('l1tHGCalVFEProducer', 'HGCalVFEProcessorSums'),
    'concentrator': ('l1tHGCalConcentratorProducer', 'HGCalConcentratorProcessorSelection'),
}

# C++ helper to extract the trigger cells of the in-time bunch crossing (a python loop is too slow)
CPP_HELPER = '''
#include "DataFormats/L1THGCal/interface/HGCalTriggerCell.h"
#include "DataFormats/L1Trigger/interface/BXVector.h"
#include "DataFormats/ForwardDetId/interface/HGCScintillatorDetId.h"
#include <vector>
#include <cmath>
std::vector<std::vector<float>> getTriggerCells(const BXVector<l1t::HGCalTriggerCell>& cells) {
  // returns {|z|, r, mipPt, ring (0 for silicon)} of the trigger cells in bunch crossing 0
  std::vector<std::vector<float>> out(4);
  for (auto it = cells.begin(0); it != cells.end(0); ++it) {
    const auto& pos = it->position();
    out[0].push_back(std::abs(pos.z()));
    out[1].push_back(std::hypot(pos.x(), pos.y()));
    out[2].push_back(it->mipPt());
    const DetId id(it->detId());
    out[3].push_back(id.det() == DetId::HGCalHSc ? HGCScintillatorDetId(id).ring() : 0);
  }
  return out;
}
'''


def get_layers(absz, tolerance=1.):
    '''Layer number (1-47) from |z| (nearest layer within the tolerance in cm, else 0).'''
    zs = np.array([LAYER_Z[layer] for layer in LAYERS])
    idx = np.abs(absz[:, None] - zs[None, :]).argmin(axis=1)
    layers = np.array(LAYERS)[idx]
    return np.where(np.abs(absz - zs[idx]) < tolerance, layers, 0)


if __name__=='__main__':

    parser = argparse.ArgumentParser(description='Extract the L1 HGCAL trigger cells')
    parser.add_argument('-i', '--inputfiles', nargs='+', default=[DEFAULT_INPUT],
        help='Input (production) files, or directories with file_*.root files (default: the neutrino gun PU200 sample)')
    parser.add_argument('-n', '--nevents', default=-1, type=int, help='Maximum number of events (default: all)')
    parser.add_argument('-o', '--outputfile', default=DEFAULT_OUTPUT)
    args = parser.parse_args()

    inputfiles = []
    for inputfile in args.inputfiles:
        if os.path.isdir(inputfile): inputfiles += sorted(glob.glob(os.path.join(inputfile, 'file_*.root')))
        else: inputfiles.append(inputfile)
    print(f'Found {len(inputfiles)} input files.')

    import ROOT
    from DataFormats.FWLite import Events, Handle
    ROOT.gInterpreter.Declare(CPP_HELPER)

    handle = Handle('BXVector<l1t::HGCalTriggerCell>')
    events = Events(inputfiles)
    nevents = events.size() if args.nevents < 0 else min(args.nevents, events.size())
    print(f'Processing {nevents} events...')
    data = {stage: {'layer': [], 'r': [], 'mipPt': [], 'ring': []} for stage in STAGES}
    offsets = {stage: [0] for stage in STAGES}
    nunmatched = 0
    start = time.time()
    for idx, event in enumerate(events):
        if idx >= nevents: break
        for stage, label in STAGES.items():
            event.getByLabel(label, handle)
            res = ROOT.getTriggerCells(handle.product())
            absz = np.array(res[0], dtype=np.float32)
            # r and mipPt as float16 to keep the output small (~0.1 cm precision in r)
            r, mippt = (np.array(res[i], dtype=np.float16) for i in (1, 2))
            layers = get_layers(absz)
            nunmatched += int((layers == 0).sum())
            data[stage]['layer'].append(layers.astype(np.uint8))
            data[stage]['r'].append(r)
            data[stage]['ring'].append(np.array(res[3], dtype=np.uint8))
            data[stage]['mipPt'].append(mippt)
            offsets[stage].append(offsets[stage][-1] + len(r))
        if (idx + 1) % 10 == 0 or idx + 1 == nevents:
            elapsed = time.time() - start
            print(f'  {idx + 1}/{nevents} events ({elapsed:.0f} s, ETA {elapsed / (idx + 1) * (nevents - idx - 1):.0f} s)')
    if nunmatched > 0: print(f'WARNING: {nunmatched} trigger cells could not be assigned to a layer (layer 0).')

    os.makedirs(os.path.dirname(os.path.abspath(args.outputfile)), exist_ok=True)
    arrays = {}
    for stage in STAGES:
        for key, values in data[stage].items(): arrays[f'{key}_{stage}'] = np.concatenate(values)
        arrays[f'event_offsets_{stage}'] = np.array(offsets[stage], dtype=np.int64)
    np.savez(args.outputfile, inputfiles=np.array(inputfiles), **arrays)
    for stage in STAGES:
        print(f'{stage}: {offsets[stage][-1] / nevents:.0f} trigger cells per event')
    print(f'Written {args.outputfile}')
