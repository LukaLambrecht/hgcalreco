# Reader for the flower event files.
#
# This file format is the output of the custom dumper in
# cmssw_packages/HGCalCustomization/EventDumper/python/dump_events_cfg.py.
#
# Needs only numpy and uproot (pip install uproot); no ROOT or CMSSW.
# The file format (collections, fields, units, links between collections) is described in DATAFORMAT.md.
#
# Example:
#   import flowerdata
#   events = flowerdata.read_events('events.root', nevents=10)
#   ev = events[0]
#   ev['rechits']['x'], ev['rechits']['energy']     # numpy arrays, one entry per RecHit
#   ev['candidates']['eta']                         # one entry per TICLCandidate
#   ev['run'], ev['lumi'], ev['event']              # event identifiers
#
# Or from the command line, to print the content of a file:
#   python3 flowerdata.py events.root

import sys
import numpy as np
import uproot


# collection name -> path of its tree in the file
COLLECTIONS = {
    'rechits': 'rechits/rechits',
    'layerclusters': 'ticl/layerclusters',
    'clue3d_tracksters': 'ticl/clue3d_tracksters',
    'recovery_tracksters': 'ticl/recovery_tracksters',
    'linked_tracksters': 'ticl/linked_tracksters',
    'candidates': 'ticl/candidates',
    'truthparticles': 'truth/branches',
    'truthhits': 'truth/hits',
}

# event identifiers (stored in every tree)
EVENT_IDS = ['run', 'lumi', 'event']


def num_events(filename):
    '''
    Number of events in the file.
    '''
    with uproot.open(filename) as f:
        return f[COLLECTIONS['rechits']].num_entries


def list_fields(filename):
    '''
    Fields per collection, as a dict {collection: [field names]} (without the event identifiers).
    '''
    with uproot.open(filename) as f:
        return {c: [k for k in f[path].keys() if k not in EVENT_IDS] for c, path in COLLECTIONS.items()}


def read_events(filename, collections=None, fields=None, first=0, nevents=None):
    '''
    Read events from a flower event file.

    Arguments:
    - collections: list of collections to read (default: all, see COLLECTIONS).
    - fields: dict {collection: [field names]} to read only some fields of some collections
      (default: all fields; collections not in the dict get all fields).
    - first: index of the first event to read (0-based).
    - nevents: number of events to read (default: all events from first on).

    Returns a list (one element per event) of dicts, with the event identifiers ('run', 'lumi', 'event')
    and per collection a dict {field: numpy array with one entry per object}.
    '''

    # parse collection and field names
    collections = list(COLLECTIONS) if collections is None else list(collections)
    fields = fields or {}
    for c in collections:
        if c not in COLLECTIONS:
            raise ValueError(f'unknown collection {c}; choose from {list(COLLECTIONS)}')

    # open the file
    with uproot.open(filename) as f:

        # check requested number of entries
        ntot = f[COLLECTIONS['rechits']].num_entries
        stop = ntot if nevents is None else first + nevents
        if first < 0 or stop > ntot:
            raise ValueError(f'requested events {first} to {stop - 1} (0-based), but {filename} has {ntot} events')

        # initializations
        n = stop - first
        events = [{} for _ in range(n)]
        ids = None

        # loop over collections to read
        for c in collections:
            tree = f[COLLECTIONS[c]]
            names = fields.get(c)
            names = [k for k in tree.keys() if k not in EVENT_IDS] if names is None else list(names)
            # read fields as numpy arrays
            arrays = tree.arrays(names + EVENT_IDS, entry_start=first, entry_stop=stop, library='np')
            # all trees are filled in the same job, so entry i is the same event in every tree; check it anyway
            these_ids = np.stack([arrays[k] for k in EVENT_IDS], axis=1).astype(np.int64)
            if ids is None:
                ids = these_ids
            elif not np.array_equal(ids, these_ids):
                raise RuntimeError(f'the events in the {c} tree do not match those in the other trees')
            # add the arrays into the events
            for i in range(n):
                events[i][c] = {k: np.asarray(arrays[k][i]) for k in names}

        # set event IDs if not done before
        if ids is None:
            ids = np.stack([f[COLLECTIONS['rechits']][k].array(entry_start=first, entry_stop=stop, library='np')
                            for k in EVENT_IDS], axis=1).astype(np.int64)
        
        # add event IDs to events
        for i in range(n):
            events[i].update(dict(zip(EVENT_IDS, (int(v) for v in ids[i]))))

    return events


def read_event(filename, index, collections=None, fields=None):
    '''
    Read a single event (0-based index); see read_events.
    '''
    return read_events(filename, collections=collections, fields=fields, first=index, nevents=1)[0]


def concatenate(events, collection):
    '''
    Concatenate a collection over several events (e.g. to plot a group of events together),
    as a dict {field: numpy array}, with an extra field 'event_number' (index of the event in the given list).
    Note: index fields (e.g. lc_index, trackster_index) refer to objects within their own event.
    '''
    out = {k: np.concatenate([ev[collection][k] for ev in events]) for k in events[0][collection]}
    out['event_number'] = np.concatenate([np.full(len(next(iter(ev[collection].values()), [])), i)
                                          for i, ev in enumerate(events)])
    return out


if __name__ == '__main__':
    '''Print file contents'''

    # check command line args
    if len(sys.argv) != 2:
        print('Usage: python3 flowerdata.py <events.root>')
        sys.exit(1)
    filename = sys.argv[1]

    # read number of events and the full content of a single event
    nev = num_events(filename)
    print(f'{filename}: {nev} events')
    ev = read_event(filename, 0) if nev > 0 else None
    for c, names in list_fields(filename).items():
        size = f' ({len(next(iter(ev[c].values())))} in the first event)' if ev is not None and names else ''
        print(f'- {c}{size}: {", ".join(names)}')
