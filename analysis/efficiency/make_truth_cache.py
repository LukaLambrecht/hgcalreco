# Make a truth cache for an input file with the MC-truth graph (a sample-production file or a re-reco output):
# per event (run, lumi and event number) and truth level, the truth objects of the level partition
# (see tools/truthbranchtools.py::get_level_partition and the truth cache description there), as one parquet file.
# It only depends on the truth::Graph, so it can be made once per input file and used for every re-reco of it
# (e.g. for every trial of a hyperopt run) with calculate_associations.py --truth_cache,
# which then does not need to read the truth::Graph (and the re-reco output does not need to contain it).
#
# Example: python3 make_truth_cache.py -i <production file>.root -o <production file>_truthcache.parquet


import os
import sys
import argparse
import numpy as np
import pandas as pd

thisdir = os.path.dirname(os.path.abspath(__file__))
topdir = os.path.abspath(os.path.join(thisdir, '..'))
sys.path.append(topdir)

from DataFormats.FWLite import Events
from tools.iotools import Reader
from tools.truthbranchtools import get_truth_cache_rows


if __name__=='__main__':

    parser = argparse.ArgumentParser(description='Make a truth cache (level partitions of the truth graph) for an input file')
    parser.add_argument('-i', '--inputfile', required=True)
    parser.add_argument('-o', '--outputfile', required=True)
    parser.add_argument('--levels', default=['signal'], nargs='+', help='Truth levels (default: signal)')
    parser.add_argument('-n', '--nentries', default=-1, type=int)
    args = parser.parse_args()

    reader = Reader({'truthgraph': ['truth::Graph', 'truthLogicalGraphProducer', '']})
    dfs = []
    for event_idx, event in enumerate(Events(args.inputfile)):
        if args.nentries > 0 and event_idx >= args.nentries: break
        aux = event.eventAuxiliary()
        graph = reader.read_event(event)['truthgraph']
        for level in args.levels:
            df = pd.DataFrame(get_truth_cache_rows(graph, level))
            df.insert(0, 'level', level)
            df.insert(0, 'event', int(aux.event()))
            df.insert(0, 'lumi', int(aux.luminosityBlock()))
            df.insert(0, 'run', int(aux.run()))
            dfs.append(df)
        print(f'Event {event_idx}: {len(dfs[-1])} truth objects')
    df = pd.concat(dfs, ignore_index=True)
    os.makedirs(os.path.dirname(os.path.abspath(args.outputfile)), exist_ok=True)
    df.to_parquet(args.outputfile, index=False)
    print(f'Written {args.outputfile} ({len(df)} rows)')
