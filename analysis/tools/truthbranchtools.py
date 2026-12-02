# Tools for deriving LayerCluster / TICLCandidate - truth Branch association scores,
# with truth Branches of the MC-truth graph (see truth-graph-validation/status.md)
# as truth objects instead of CaloParticles or SimClusters.
#
# Inputs are the flattened reco-to-truth association maps with the "Fixed" working point
# (which list all candidate Branches that share energy with a reco object, with the shared energy),
# produced in the re-reco step, and the truth::Graph itself.
#
# Definitions (chosen to mirror the CaloParticle-based metrics in tcassociationtools.py and lcassociationtools.py,
# so that for a non-interacting particle gun the "signal" level reproduces the CaloParticle-based TICLCandidate metrics):
# - For a given truth level (e.g. "signal" or "caloBoundary"), the truth objects are completed
#   into a partition of all truth energy in the event: the members of the level, plus all
#   caloBoundary particles (of any interaction) that do not descend from a member of the level.
#   E.g. for the "signal" level of a particle gun sample with pileup, this is the gun particles
#   plus the caloBoundary particles of the pileup interactions.
#   This is the analogue of the full CaloParticle collection (including pileup),
#   so that reco objects can be matched to the truth object that explains them best,
#   before selecting only the level members from the signal interaction.
# - Purity-like matrix: entry [truth, reco] is the fraction of the reco object's shared energy
#   with all truth objects of the partition that is shared with this truth object.
#   For LayerClusters instead, as for CaloParticles, the purity is 1 - the (reco-normalized) association score.
# - Efficiency-like matrix: entry [truth, reco] is the fraction of the truth object's shared
#   energy with all reco objects that is shared with this reco object
#   (for LayerClusters, normalized per layer instead; note that this differs from the CaloParticle-based
#   LayerCluster efficiency, which is 1 - the per-layer sim-normalized score,
#   since the truth Branch association only provides a score normalized over the full Branch).
# Both matrices have shape (ntruth, nreco), as for the CaloParticle-based tools.


import math
import numpy as np


# level flag bits (see SimDataFormats/TruthInfo/interface/ParticleData.h)
LEVEL_BITS = {
    'stableLegsFromInitialState': 1 << 0,
    'hardProcess': 1 << 1,
    'stableDecayProducts': 1 << 2,
    'caloBoundary': 1 << 3,
    'signal': 1 << 4,
    'reconstructableFromSignal': 1 << 5,
}


class TruthParticle(object):
    '''
    Lightweight truth object for a truth Branch, identified by its root particle in the truth::Graph.
    Exposes the same kinematic accessors as CaloParticle / SimCluster as used in the efficiency code.
    '''

    def __init__(self, particle):
        p4 = particle.p4()
        self.id = int(particle.id())
        self._pt = p4.pt()
        self._eta = p4.eta() if p4.pt() > 0 else math.copysign(1e6, p4.pz())
        self._phi = p4.phi()
        self._energy = p4.energy()
        self._pdgid = int(particle.pdgId())
        self.is_signal = bool(particle.isSignal())

    @classmethod
    def from_values(cls, pid, pt, eta, phi, energy, pdgid, is_signal):
        '''Construct from stored values (e.g. from a truth cache, see get_truth_cache_rows).'''
        t = cls.__new__(cls)
        t.id, t._pt, t._eta, t._phi, t._energy = int(pid), float(pt), float(eta), float(phi), float(energy)
        t._pdgid, t.is_signal = int(pdgid), bool(is_signal)
        return t

    def pt(self): return self._pt
    def eta(self): return self._eta
    def phi(self): return self._phi
    def energy(self): return self._energy
    def pdgId(self): return self._pdgid


def get_level_partition(graph, level):
    '''
    Get the truth objects for a given truth level, completed into a partition of all truth energy.
    Returns:
    - truth objects: list of TruthParticle (level members first, then the completion);
    - selected ids: indices (in the above list) of the level members from the signal interaction.
    '''
    levelbit = LEVEL_BITS[level]
    cbbit = LEVEL_BITS['caloBoundary']
    members = []
    calo_boundary = []
    for pid, data in enumerate(graph.particles()):
        flags = data.levelFlags
        if flags & levelbit: members.append(pid)
        if flags & cbbit: calo_boundary.append(pid)
    if level == 'caloBoundary':
        completion = []
    else:
        # caloBoundary particles that are not (descendants of) a member of the level
        covered = set(members)
        for pid in members:
            for descendant in graph.particle(pid).descendants():
                covered.add(int(descendant.id()))
        completion = [pid for pid in calo_boundary if pid not in covered]
    truth = [TruthParticle(graph.particle(pid)) for pid in members + completion]
    selected_ids = np.array([idx for idx in range(len(members)) if truth[idx].is_signal], dtype=int)
    return truth, selected_ids


def prune_truth(truth, selected_ids, *branch_id_arrays):
    '''
    Keep only the truth objects that are selected or that appear in at least one of the given
    flattened maps (i.e. that share energy with at least one reco object);
    the others do not affect the matching but can be very numerous (e.g. with pileup).
    Returns the pruned truth objects and the selected ids re-indexed accordingly.
    '''
    present = set()
    for branch_ids in branch_id_arrays: present.update(int(b) for b in branch_ids)
    selected = set(int(idx) for idx in selected_ids)
    keep = [idx for idx, t in enumerate(truth) if idx in selected or t.id in present]
    new_index = {old: new for new, old in enumerate(keep)}
    return [truth[idx] for idx in keep], np.array([new_index[int(idx)] for idx in selected_ids], dtype=int)


def get_shared_energy_matrix(reco_ids, branch_ids, shared_energies, truth, nreco):
    '''
    Build a (ntruth, nreco) matrix of shared energies from a flattened reco-to-truth Branch map.
    Entries for Branches that are not in the provided truth objects are ignored.
    '''
    index = {t.id: idx for idx, t in enumerate(truth)}
    shared = np.zeros((len(truth), nreco))
    for reco_idx, branch_idx, shared_energy in zip(reco_ids, branch_ids, shared_energies):
        truth_idx = index.get(int(branch_idx))
        if truth_idx is None: continue
        shared[truth_idx, int(reco_idx)] += shared_energy
    return shared


def get_purity_matrix_from_scores(reco_ids, branch_ids, scores, truth, nreco):
    '''
    Build a (ntruth, nreco) purity-like matrix (1 - score) from a flattened reco-to-truth Branch map,
    where the score is the reco-normalized association score (0 = Branch explains all of the reco object).
    Pairs without an entry (no shared energy) get a purity of 0.
    This mirrors the CaloParticle-based LayerCluster purity (see lcassociationtools.py).
    '''
    index = {t.id: idx for idx, t in enumerate(truth)}
    pur = np.zeros((len(truth), nreco))
    for reco_idx, branch_idx, score in zip(reco_ids, branch_ids, scores):
        truth_idx = index.get(int(branch_idx))
        if truth_idx is None: continue
        pur[truth_idx, int(reco_idx)] = 1 - score
    return pur


def get_truth_rechit_energies(truth, lc_ids, branch_ids, shared_energies,
        truth_branch_ids, truth_lc_ids, truth_fractions):
    '''
    Get the RecHit energy of each truth object (array of length len(truth)): the sum over all its HGCAL cells
    of the RecHit energy times its energy fraction in the cell (NaN if it shares no energy with any LayerCluster).
    This is the denominator of the shared energy fraction in the truth-to-reco direction of the truth Branch
    associations (see BranchHitAssociator in PhysicsTools/TruthInfo), so it is recovered from a single
    (LayerCluster, Branch) pair as shared energy / shared energy fraction (the same for all pairs of a Branch,
    up to float precision), with:
    - lc_ids, branch_ids, shared_energies: the flattened LayerCluster-to-truth-Branch map (Fixed working point,
      which contains all pairs), with the shared energy;
    - truth_branch_ids, truth_lc_ids, truth_fractions: the flattened truth-Branch-to-LayerCluster map, with the
      shared energy fraction (stored as "SharedEnergy" in the flattened product).
    '''
    ids = np.array([t.id for t in truth], dtype=np.uint64)
    energies = np.full(len(truth), np.nan)
    if len(ids) == 0 or truth_branch_ids is None or lc_ids is None: return energies
    truth_branch_ids = np.asarray(truth_branch_ids).astype(np.uint64)
    truth_lc_ids = np.asarray(truth_lc_ids).astype(np.uint64)
    truth_fractions = np.asarray(truth_fractions)
    # per truth object: the pair with the largest shared energy fraction (numerically most precise)
    mask = np.isin(truth_branch_ids, ids) & (truth_fractions > 0)
    b, lc, frac = truth_branch_ids[mask], truth_lc_ids[mask], truth_fractions[mask]
    order = np.lexsort((-frac, b))
    b, lc, frac = b[order], lc[order], frac[order]
    b, first = np.unique(b, return_index=True)
    lc, frac = lc[first], frac[first]
    # shared energy of the same pairs in the reco-to-truth map (keyed by LayerCluster and Branch index)
    branch_ids = np.asarray(branch_ids).astype(np.uint64)
    mask = np.isin(branch_ids, b)
    keys = (np.asarray(lc_ids).astype(np.uint64)[mask] << np.uint64(32)) | branch_ids[mask]
    shared = np.asarray(shared_energies)[mask]
    order = np.argsort(keys)
    keys, shared = keys[order], shared[order]
    wanted = (lc << np.uint64(32)) | b
    if len(keys) == 0: return energies
    pos = np.minimum(np.searchsorted(keys, wanted), len(keys) - 1)
    found = (keys[pos] == wanted)
    index = {int(bid): idx for idx, bid in enumerate(ids)}
    for bid, ok, p, f in zip(b, found, pos, frac):
        if ok: energies[index[int(bid)]] = shared[p] / f
    return energies


def get_matrices_from_shared_energy(shared, reco_groups=None):
    '''
    Get purity- and efficiency-like matrices from a (ntruth, nreco) shared energy matrix.
    If reco_groups is provided (array of length nreco, e.g. the layer of each LayerCluster),
    the efficiency is normalized to the truth energy in the reco objects per group,
    else to the truth energy in all reco objects.
    '''
    reco_total = np.sum(shared, axis=0)
    pur_matrix = np.divide(shared, reco_total[np.newaxis, :],
        out=np.zeros_like(shared), where=reco_total[np.newaxis, :] > 0)
    if reco_groups is None:
        truth_total = np.sum(shared, axis=1)[:, np.newaxis]
    else:
        reco_groups = np.asarray(reco_groups)
        truth_total = np.zeros_like(shared)
        for group in np.unique(reco_groups):
            mask = (reco_groups == group)
            truth_total[:, mask] = np.sum(shared[:, mask], axis=1)[:, np.newaxis]
    eff_matrix = np.divide(shared, truth_total,
        out=np.zeros_like(shared), where=truth_total > 0)
    return pur_matrix, eff_matrix


def _divide_sparse(shared, denominators, axis):
    '''
    Divide each stored entry of a sparse (CSC) matrix by denominators[row] (axis=0) or denominators[col] (axis=1),
    with entries with a non-positive denominator set to 0 (as np.divide with where=... > 0 in the dense version).
    '''
    shared = shared.tocsc()
    cols = np.repeat(np.arange(shared.shape[1]), np.diff(shared.indptr))
    den = denominators[shared.indices] if axis == 0 else denominators[cols]
    data = np.divide(shared.data, den, out=np.zeros_like(shared.data), where=den > 0)
    result = shared.copy()
    result.data = data
    return result


def get_ticl_candidate_matrices_sparse(ticlcandidates, tc_ts_indices, ts_ids, branch_ids, shared_energies, truth,
        truth_energies):
    '''
    Sparse version of get_ticl_candidate_matrices (same arguments and return values, but with the purity and
    efficiency matrices as scipy.sparse CSC arrays): the dense (ntruth, ntc) matrices are very large in PU200
    events (O(10k) truth objects x O(2k) TICLCandidates), while only O(0.5%) of the entries are non-zero.
    The values are the same as in the dense version (bitwise identical in tests on PU200 events; in principle they could
    differ by floating-point rounding, since the summation order is different).
    '''
    from scipy import sparse
    ntruth, ntc = len(truth), len(ticlcandidates)
    nts = 0 if len(ts_ids) == 0 else int(np.max(ts_ids)) + 1
    nts = max([nts] + [max(indices) + 1 for indices in tc_ts_indices if len(indices) > 0])
    # Trackster - truth shared energies (entries for Branches that are not in truth are ignored)
    index = {t.id: idx for idx, t in enumerate(truth)}
    truth_idx = np.array([index.get(int(b), -1) for b in branch_ids], dtype=int)
    keep = (truth_idx >= 0)
    ts_shared = sparse.coo_array((np.asarray(shared_energies, dtype=float)[keep],
        (truth_idx[keep], np.asarray(ts_ids, dtype=int)[keep])), shape=(ntruth, nts)).tocsr()
    # sum over the constituent Tracksters of each TICLCandidate (membership matrix of shape (nts, ntc))
    member_ts = np.array([int(i) for indices in tc_ts_indices for i in indices], dtype=int)
    member_tc = np.repeat(np.arange(ntc), [len(indices) for indices in tc_ts_indices])
    membership = sparse.coo_array((np.ones(len(member_ts)), (member_ts, member_tc)), shape=(nts, ntc)).tocsr()
    tc_shared = (ts_shared @ membership).tocsc()
    tc_shared.sum_duplicates()
    tc_shared.sort_indices()
    truth_energy_in_tcs = np.asarray(tc_shared.sum(axis=1)).ravel()
    reco_total = np.asarray(tc_shared.sum(axis=0)).ravel()
    pur_matrix = _divide_sparse(tc_shared, reco_total, axis=1)
    eff_matrix = _divide_sparse(tc_shared, truth_energy_in_tcs, axis=0)
    truth_energies = np.nan_to_num(np.asarray(truth_energies, dtype=float), nan=0.)
    rechits_factor = np.divide(truth_energy_in_tcs, truth_energies,
        out=np.zeros_like(truth_energies), where=truth_energies > 0)
    return pur_matrix, {'tc': (eff_matrix, None), 'rechits': (eff_matrix, rechits_factor)}


def get_ticl_candidate_matrices(ticlcandidates, tc_ts_indices, ts_ids, branch_ids, shared_energies, truth,
        truth_energies):
    '''
    Build TICLCandidate - truth Branch matrices from the flattened Trackster-to-truth-Branch map
    (for the Trackster collection belonging to the TICLCandidates), summing over the
    constituent Tracksters of each TICLCandidate (as in tcassociationtools.py).
    Returns the purity matrix and the efficiencies, both of shape (ntruth, ntc), with two normalizations,
    as a dict {name: (efficiency matrix, rescaling factor per truth object or None)}:
    - "tc": the shared energy normalized to the truth object's energy in all TICLCandidates
      (the sum of its shared energy over all TICLCandidates);
    - "rechits": the shared energy normalized to truth_energies, the RecHit energy of each truth object
      (see get_truth_rechit_energies), i.e. the "tc" efficiency rescaled per truth object by its energy in all
      TICLCandidates divided by its RecHit energy (0 if the latter is not available); stored as a rescaling
      factor instead of a second (ntruth, ntc) matrix, to limit the memory usage.
    '''
    nts = 0 if len(ts_ids) == 0 else int(np.max(ts_ids)) + 1
    nts = max([nts] + [max(indices) + 1 for indices in tc_ts_indices if len(indices) > 0])
    ts_shared = get_shared_energy_matrix(ts_ids, branch_ids, shared_energies, truth, nts)
    tc_shared = np.zeros((len(truth), len(ticlcandidates)))
    for tc_idx, indices in enumerate(tc_ts_indices):
        if len(indices) == 0: continue
        tc_shared[:, tc_idx] = np.sum(ts_shared[:, indices], axis=1)
    truth_energy_in_tcs = np.sum(tc_shared, axis=1)
    pur_matrix, eff_matrix = get_matrices_from_shared_energy(tc_shared)
    del tc_shared
    truth_energies = np.nan_to_num(np.asarray(truth_energies, dtype=float), nan=0.)
    rechits_factor = np.divide(truth_energy_in_tcs, truth_energies,
        out=np.zeros_like(truth_energies), where=truth_energies > 0)
    return pur_matrix, {'tc': (eff_matrix, None), 'rechits': (eff_matrix, rechits_factor)}


# Truth cache: the level partition (see get_level_partition) only depends on the truth::Graph, which is the same
# for every re-reco of a given input file (e.g. for every trial of a hyperopt run), while reading the (large)
# truth::Graph and building the partition is a large part of the metric calculation time.
# The cache stores, per event (identified by run, lumi and event number) and truth level, the truth objects of the
# partition (in the same order) with their values, as a flat table (one row per truth object; written to parquet
# by analysis/efficiency/make_truth_cache.py). get_pruned_partition_from_cache then gives exactly the same result as
# prune_truth(*get_level_partition(...), ...), without creating Python objects for the truth objects that are pruned.

TRUTH_CACHE_COLUMNS = ['id', 'pt', 'eta', 'phi', 'energy', 'pdgid', 'is_signal', 'selected']


def get_truth_cache_rows(graph, level):
    '''Columns (dict of arrays) of the truth cache for one event and truth level (see get_level_partition).'''
    truth, selected_ids = get_level_partition(graph, level)
    selected = np.zeros(len(truth), dtype=bool)
    selected[selected_ids] = True
    return {
        'id': np.array([t.id for t in truth], dtype=np.int64),
        'pt': np.array([t._pt for t in truth], dtype=np.float64),
        'eta': np.array([t._eta for t in truth], dtype=np.float64),
        'phi': np.array([t._phi for t in truth], dtype=np.float64),
        'energy': np.array([t._energy for t in truth], dtype=np.float64),
        'pdgid': np.array([t._pdgid for t in truth], dtype=np.int64),
        'is_signal': np.array([t.is_signal for t in truth], dtype=bool),
        'selected': selected,
    }


class TruthCache(object):
    '''
    Truth cache (see above) read from one or more parquet files (written by make_truth_cache.py),
    with fast access per (run, lumi, event, level).
    '''

    def __init__(self, files):
        import pandas as pd
        if isinstance(files, str): files = [files]
        df = pd.concat([pd.read_parquet(f) for f in files], ignore_index=True)
        self.columns = {c: df[c].values for c in TRUTH_CACHE_COLUMNS}
        # (rows of one event and level are contiguous, in the original order)
        run, lumi, event = df['run'].values, df['lumi'].values, df['event'].values
        level = pd.Categorical(df['level']).codes
        change = np.nonzero((run[1:] != run[:-1]) | (lumi[1:] != lumi[:-1]) | (event[1:] != event[:-1])
                            | (level[1:] != level[:-1]))[0] + 1
        starts = np.concatenate([[0], change]).astype(int)
        ends = np.concatenate([change, [len(df)]]).astype(int)
        levels = df['level'].values
        self.slices = {}
        for start, end in zip(starts, ends):
            key = (int(run[start]), int(lumi[start]), int(event[start]), str(levels[start]))
            if key in self.slices: raise Exception(f'Duplicate event {key} in truth cache {files}.')
            self.slices[key] = slice(start, end)

    def get(self, run, lumi, event, level):
        '''The columns (dict of arrays) for one event and level, or None if not in the cache.'''
        sl = self.slices.get((int(run), int(lumi), int(event), level))
        if sl is None: return None
        return {c: values[sl] for c, values in self.columns.items()}


def get_pruned_partition_from_cache(rows, *branch_id_arrays):
    '''
    The same as prune_truth(*get_level_partition(graph, level), *branch_id_arrays),
    from the truth cache columns of one event and level (see TruthCache.get).
    '''
    present = np.unique(np.concatenate([np.asarray(b, dtype=np.int64) for b in branch_id_arrays])) \
        if len(branch_id_arrays) > 0 else np.zeros(0, dtype=np.int64)
    keep = rows['selected'] | np.isin(rows['id'], present)
    kept = np.nonzero(keep)[0]
    truth = [TruthParticle.from_values(*vals) for vals in zip(rows['id'][kept], rows['pt'][kept], rows['eta'][kept],
        rows['phi'][kept], rows['energy'][kept], rows['pdgid'][kept], rows['is_signal'][kept])]
    # (indices of the selected truth objects in the pruned list, in the original order)
    selected_ids = np.nonzero(rows['selected'][kept])[0].astype(int)
    return truth, selected_ids

