# Make animated "flower" pictures, in the same style as the static flower plots.
#
# Two modes:
# - reco: the RecHits merge into LayerClusters, then into (CLUE3D or recovery) Tracksters,
#   linked Tracksters and finally TICLCandidates.
#   RecHits and LayerClusters are drawn as points: every RecHit moves to the position of its LayerCluster.
#   From the Tracksters on, the objects are drawn as vectors.
#   Objects that do not end up in an object of the next stage fade out.
# - truth: every Branch is drawn as a vector along the axis of its hits,
#   growing with the speed of light from the time of its first hit.
#   Then every simulated hit is a point that leaves the Branch vector where its head passed,
#   and arrives in its cell at the time of the hit.
#   At the end, the simulated hits turn into the RecHits they produced.
# - full: truth and reco back to back, for the same event(s): truth Branches -> hits -> RecHits produced by them,
#   then the other RecHits (noise, pileup) appear, then RecHits -> LayerClusters -> Tracksters -> TICLCandidates.
#
# Input: the flat ntuples of the dumpers in cmssw_packages/HGCalCustomization:
# - RecHitDumper (both modes), LayerClusterDumper (reco mode, with selection=all), TruthHitDumper (truth mode).
#
# Output: an animated image; the format follows the file extension:
# - .webp: animated WebP, full colour and transparency, small files (default)
#   (needs a Pillow build with WebP support, e.g. the lxplus system python3, not the CMSSW one);
# - .png: animated PNG (APNG), full colour and transparency, larger files;
# - .gif: GIF (only 256 colours and binary transparency; but e.g. supported by Google Slides).
# Several output files can be given (e.g. -o flower.webp flower.gif): the frames are rendered only once.


import os
import random
import argparse
import numpy as np
import uproot
import matplotlib
import matplotlib.pyplot as plt
from matplotlib.collections import LineCollection
from mpl_toolkits.mplot3d.art3d import Line3DCollection
from PIL import Image
from flowertools import get_allowed_cmaps


# names of the reco stages
RECO_STAGES = ['RecHits', 'LayerClusters', 'Tracksters', 'linked Tracksters', 'TICLCandidates']

# speed of light in cm/ns
C_LIGHT = 29.9792458

# number of pieces per vector (for the colour gradient along the vector)
NPIECES = 16


def read_events(filename, treename, first, nevents, branches=None):
    '''
    Read the given events (0-based index of the first event, number of events) from a flat ntuple,
    as a list (one element per event) of dicts of numpy arrays.
    '''
    tree = uproot.open(filename)[treename]
    if first + nevents > tree.num_entries:
        raise Exception(f'ERROR: requested events {first+1} to {first+nevents},'
                        f' but {filename}:{treename} has only {tree.num_entries} events.')
    arrays = tree.arrays(branches, entry_start=first, entry_stop=first + nevents, library='np')
    return [{k: v[i] for k, v in arrays.items()} for i in range(nevents)]


def smoothstep(u):
    ''' Smooth interpolation between 0 and 1 (zero derivative at both ends) '''
    u = np.clip(u, 0, 1)
    return u * u * (3 - 2 * u)


def unit(v):
    ''' Normalize vectors (along the last axis; zero vectors stay zero) '''
    n = np.linalg.norm(v, axis=-1, keepdims=True)
    return np.where(n > 1e-9, v / np.maximum(n, 1e-12), 0.)


def direction(axis, ref):
    '''
    Direction of an object: its axis (if non-zero), else the direction of ref (e.g. its position, i.e. pointing
    to the origin), oriented away from the origin (positive dot product with ref).
    '''
    axis = unit(np.asarray(axis, dtype=float))
    ref = np.asarray(ref, dtype=float)
    if np.linalg.norm(axis) < 1e-6: axis = unit(ref)
    return -axis if np.dot(axis, ref) < 0 else axis


def segment(points, center, axis, minlength, quantile=0.):
    '''
    Vector (start, end) along axis through center, covering the projections of the given points on the axis
    (between the given quantile and 1 - quantile, to be robust against outliers; with a minimum length).
    '''
    s = (points - center) @ axis if len(points) > 0 else np.zeros(1)
    smin, smax = np.quantile(s, [quantile, 1 - quantile])
    if smax - smin < minlength:
        mid = 0.5 * (smin + smax)
        smin, smax = mid - 0.5 * minlength, mid + 0.5 * minlength
    return center + smin * axis, center + smax * axis


def interpolate(x0, x1, u):
    return x0 + u * (x1 - x0)


def stage_alpha(alive_prev, alive_now, u):
    ''' Opacity during a transition: objects appear, stay or fade out '''
    return np.where(alive_now, np.where(alive_prev, 1., u), np.where(alive_prev, 1. - u, 0.))


def build_reco(args):
    '''
    Build the reco animation data, per stage:
    - points (RecHits): positions (nstages, npoints, 3), alive mask (nstages, npoints), colour values (layer);
    - vectors (CLUE3D and recovery Tracksters, followed through the stages): start and end (nstages, nvectors, 3),
      alive mask (nstages, nvectors), energy (nstages, nvectors).
    '''
    sel = (args.first_event - 1, args.nevents)
    rechits = read_events(args.rechits, 'dumper/rechits', *sel, ['x', 'y', 'z', 'layer', 'lc_index'])
    lcs = read_events(args.layerclusters, 'dumper/layerclusters', *sel,
                      ['x', 'y', 'z', 'lc_index', 'trackster_index', 'recovery_index', 'linked_index', 'candidate_index'])
    tss = read_events(args.layerclusters, 'dumper/tracksters', *sel,
                      ['collection', 'index', 'x', 'y', 'z', 'raw_energy', 'axis_x', 'axis_y', 'axis_z',
                       'linked_index', 'candidate_index'])
    cands = read_events(args.layerclusters, 'dumper/candidates', *sel, ['index', 'x', 'y', 'z', 'energy', 'eta', 'phi'])
    nstages = len(RECO_STAGES)
    out = {k: [] for k in ['pos', 'alive', 'colors', 'seg_a', 'seg_b', 'seg_alive', 'seg_energy']}
    for R, L, T, C in zip(rechits, lcs, tss, cands):

        # LayerClusters: positions, and the row in the Trackster tree of the CLUE3D or recovery Trackster
        lcpos = np.stack([L['x'], L['y'], L['z']], axis=1)
        tsrow = {(int(c), int(i)): row for row, (c, i) in enumerate(zip(T['collection'], T['index']))}
        lc_element = np.array([tsrow[(0, int(t))] if t >= 0 else (tsrow[(1, int(r))] if r >= 0 else -1)
                               for t, r in zip(L['trackster_index'], L['recovery_index'])], dtype=int)

        # vectors of all Tracksters (covering their LayerClusters) and of the candidates
        tspos = np.stack([T['x'], T['y'], T['z']], axis=1)
        tsaxis = np.stack([T['axis_x'], T['axis_y'], T['axis_z']], axis=1)
        ts_vec = {}
        for row, (c, i) in enumerate(zip(T['collection'], T['index'])):
            if c == 2: m = (L['linked_index'] == i)
            else: m = (lc_element == row)
            axis = direction(tsaxis[row], tspos[row])
            ts_vec[row] = segment(lcpos[m], tspos[row], axis, args.min_length) + (axis,)
        cand_vec, cand_energy = {}, {}
        for i, x, y, z, e, eta, phi in zip(C['index'], C['x'], C['y'], C['z'], C['energy'], C['eta'], C['phi']):
            m = (L['candidate_index'] == i)
            if not np.any(m): continue
            theta = 2 * np.arctan(np.exp(-eta))
            center = np.array([x, y, z])
            axis = direction([np.cos(phi) * np.sin(theta), np.sin(phi) * np.sin(theta), np.cos(theta)], center)
            cand_vec[int(i)] = segment(lcpos[m], center, axis, args.min_length)
            cand_energy[int(i)] = e
        linkedrow = {int(i): row for row, (c, i) in enumerate(zip(T['collection'], T['index'])) if c == 2}

        # vectors followed through the stages: one per CLUE3D or recovery Trackster
        elements = [row for row, c in enumerate(T['collection']) if c in (0, 1)]
        m = len(elements)
        seg_a, seg_b = np.zeros((nstages, m, 3)), np.zeros((nstages, m, 3))
        seg_alive, seg_energy = np.zeros((nstages, m), dtype=bool), np.zeros((nstages, m))
        for k, row in enumerate(elements):
            a, b, _ = ts_vec[row]
            seg_a[:, k], seg_b[:, k], seg_energy[:, k] = a, b, T['raw_energy'][row]
            seg_alive[2, k] = True
            li, ci = int(T['linked_index'][row]), int(T['candidate_index'][row])
            if li >= 0:
                seg_a[3:, k], seg_b[3:, k] = ts_vec[linkedrow[li]][:2]
                seg_energy[3:, k] = T['raw_energy'][linkedrow[li]]
                seg_alive[3, k] = True
            if ci >= 0 and ci in cand_vec:
                seg_a[4, k], seg_b[4, k] = cand_vec[ci]
                seg_energy[4, k] = cand_energy[ci]
                seg_alive[4, k] = True

        # points: RecHits, moving to their LayerCluster and then lining up along their Trackster vector
        # (where they fade out, while the vectors appear)
        n = len(R['x'])
        pos = np.zeros((nstages, n, 3))
        alive = np.zeros((nstages, n), dtype=bool)
        pos[0] = np.stack([R['x'], R['y'], R['z']], axis=1)
        alive[0] = True
        lcrow = {int(idx): row for row, idx in enumerate(L['lc_index'])}
        rows = np.array([lcrow.get(int(i), -1) for i in R['lc_index']], dtype=int)
        has = rows >= 0
        pos[1] = pos[0]
        pos[1][has] = lcpos[rows[has]]
        alive[1] = has
        pos[2] = pos[1]
        for idx in np.where(has)[0]:
            el = lc_element[rows[idx]]
            if el < 0: continue
            a, b, axis = ts_vec[el]
            pos[2][idx] = a + np.dot(pos[1][idx] - a, axis) * axis
        pos[3:] = pos[2]

        out['pos'].append(pos)
        out['alive'].append(alive)
        out['colors'].append(R['layer'])
        out['seg_a'].append(seg_a)
        out['seg_b'].append(seg_b)
        out['seg_alive'].append(seg_alive)
        out['seg_energy'].append(seg_energy)
    data = {k: np.concatenate(v, axis=1 if k != 'colors' else 0) for k, v in out.items()}
    data['zlayer'] = (np.abs(data['pos'][0][:, 2]), data['colors'])
    return data


def reco_frames(data, args):
    '''
    Generator of frames (dicts with points and vectors) for the reco animation.
    '''
    nstages = len(RECO_STAGES)
    nseg = data['seg_a'].shape[1]
    yield {'pos': data['pos'][0], 'alpha': data['alive'][0].astype(float), 'colors': data['colors'],
           'seg_a': data['seg_a'][0], 'seg_b': data['seg_b'][0], 'seg_alpha': np.zeros(nseg),
           'seg_energy': data['seg_energy'][0], 'hold': args.hold, 'label': RECO_STAGES[0]}
    for stage in range(1, nstages):
        nframes = args.lc_frames if stage == 1 else args.frames
        for f in range(1, nframes + 1):
            u = smoothstep(f / nframes)
            yield {'pos': interpolate(data['pos'][stage - 1], data['pos'][stage], u),
                   'alpha': stage_alpha(data['alive'][stage - 1], data['alive'][stage], u),
                   'colors': data['colors'],
                   'seg_a': interpolate(data['seg_a'][stage - 1], data['seg_a'][stage], u),
                   'seg_b': interpolate(data['seg_b'][stage - 1], data['seg_b'][stage], u),
                   'seg_alpha': stage_alpha(data['seg_alive'][stage - 1], data['seg_alive'][stage], u),
                   'seg_energy': interpolate(data['seg_energy'][stage - 1], data['seg_energy'][stage], u),
                   'hold': args.hold if f == nframes else 1, 'label': RECO_STAGES[stage]}


def build_truth(args):
    '''
    Build the truth animation data:
    - per simulated hit: its cell position, the point where it leaves its Branch vector, departure and arrival time,
      and colour value (layer);
    - per Branch: start of its vector, direction, length, start time and energy;
    - the RecHits (positions and colour values) produced by the hits.
    '''
    sel = (args.first_event - 1, args.nevents)
    branches = read_events(args.truth, 'dumper/branches', *sel)
    hits = read_events(args.truth, 'dumper/hits', *sel)
    rechits = read_events(args.rechits, 'dumper/rechits', *sel, ['x', 'y', 'z', 'layer', 'detid'])
    keys = ['cell', 'start', 't_dep', 't', 'color', 'b_start', 'b_axis', 'b_length', 'b_t0', 'b_energy',
            'rh_pos', 'rh_color', 'rh_matched']
    out = {k: [] for k in keys}
    nfallback = [0]
    for B, H, R in zip(branches, hits, rechits):
        keep_branch = np.ones(len(B['index']), dtype=bool)
        if args.signal_only: keep_branch &= (B['is_signal'] > 0)
        m = keep_branch[H['branch_index']] & np.isfinite(H['time'])
        # mask of the RecHits with a simulated hit of the Branches (for all RecHits of the event)
        out['rh_matched'].append(np.isin(R['detid'], H['detid'][m]))
        if not np.any(m): continue
        cell = np.stack([H['x'][m], H['y'][m], H['z'][m]], axis=1)
        t, e, bidx = H['time'][m], H['energy'][m], H['branch_index'][m]
        start, t_dep = np.zeros_like(cell), np.zeros_like(t)
        for b in np.unique(bidx):
            hm = (bidx == b)
            # axis of the Branch: principal axis of its hits (energy weighted),
            # or its direction (eta, phi) if there are too few hits
            w = e[hm] / np.sum(e[hm])
            center = np.sum(cell[hm] * w[:, None], axis=0)
            theta = 2 * np.arctan(np.exp(-B['eta'][b]))
            axis = np.array([np.cos(B['phi'][b]) * np.sin(theta), np.sin(B['phi'][b]) * np.sin(theta), np.cos(theta)])
            if np.sum(hm) >= 3:
                d = cell[hm] - center
                eigval, eigvec = np.linalg.eigh((d * w[:, None]).T @ d)
                axis = eigvec[:, -1]
                # if the hits are mostly in a few layers, the principal axis lies in the layer plane:
                # then use the direction from the origin to the hits instead
                if abs(np.dot(axis, unit(center))) < args.min_axis_cos:
                    axis = unit(center)
                    nfallback[0] += 1
            axis = direction(axis, center)
            a, bend = segment(cell[hm], center, axis, args.min_length, quantile=args.truth_quantile)
            length = np.linalg.norm(bend - a)
            # each hit leaves the vector at its projection on the axis, when the head of the vector passes there
            # (moving with the speed of light from the time of the first hit of the Branch)
            s = np.clip((cell[hm] - a) @ axis, 0, length)
            t0 = np.amin(t[hm])
            start[hm] = a + s[:, None] * axis
            t_dep[hm] = np.minimum(t0 + s / C_LIGHT, t[hm])
            out['b_start'].append(a)
            out['b_axis'].append(axis)
            out['b_length'].append(length)
            out['b_t0'].append(t0)
            out['b_energy'].append(B['energy'][b])
        out['cell'].append(cell)
        out['start'].append(start)
        out['t_dep'].append(t_dep)
        out['t'].append(t)
        out['color'].append(H['layer'][m])
        # RecHits produced by these hits (or all RecHits)
        rm = np.ones(len(R['x']), dtype=bool) if args.all_rechits else out['rh_matched'][-1]
        out['rh_pos'].append(np.stack([R['x'][rm], R['y'][rm], R['z'][rm]], axis=1))
        out['rh_color'].append(R['layer'][rm])
    if len(out['t']) == 0: raise Exception('ERROR: no truth hits found for the selected events.')
    print(f'Number of Branches: {len(out["b_start"])}, of which {nfallback[0]} with the direction from the origin'
          f' instead of the principal axis of their hits')
    data = {}
    for k, v in out.items():
        data[k] = np.stack(v) if k.startswith('b_') else np.concatenate(v)
    data['zlayer'] = (np.abs(np.concatenate([data['cell'][:, 2], data['rh_pos'][:, 2]])),
                      np.concatenate([data['color'], data['rh_color']]))
    return data


def truth_frames(data, args):
    '''
    Generator of frames (dicts with points and vectors) for the truth animation.
    '''
    tmin = np.amin(data['b_t0'])
    tmax = args.tmax if args.tmax is not None else np.percentile(data['t'], 95)
    tmax = max(tmax, tmin + 0.1)
    print(f'Time window of the animation: {tmin:.2f} to {tmax:.2f} ns')
    nrec = len(data['rh_color'])
    colors = np.concatenate([data['color'], data['rh_color']])
    def frame(t, fade, recalpha, hold, label, show_hits=True, full_vectors=False, u=None):
        # simulated hits: leave the vector at t_dep, arrive in the cell at t
        # (or with the given progress u between 0 and 1)
        if u is None:
            u = np.clip((t - data['t_dep']) / np.maximum(data['t'] - data['t_dep'], 1e-6), 0, 1)
            departed = (t >= data['t_dep'])
        else:
            u, departed = u
        simpos = data['start'] + u[:, None] * (data['cell'] - data['start'])
        simalpha = np.where(departed, 0.2 + 0.8 * u, 0.) * (1 - fade) * show_hits
        # Branch vectors: grow with the speed of light from their start time
        length = np.clip(C_LIGHT * (t - data['b_t0']), 0, data['b_length'])
        if full_vectors: length = data['b_length']
        return {'pos': np.concatenate([simpos, data['rh_pos']]),
                'alpha': np.concatenate([simalpha, np.full(nrec, recalpha)]), 'colors': colors,
                'seg_a': data['b_start'], 'seg_b': data['b_start'] + length[:, None] * data['b_axis'],
                'seg_alpha': np.where((t >= data['b_t0']) | full_vectors, 1., 0.) * (1 - fade),
                'seg_energy': data['b_energy'],
                'hold': hold, 'label': label}
    # frame times: equidistant in time, or in quantiles of the hit times (default, since most hits
    # arrive within ~1 ns while late, slow hits go up to hundreds of ns)
    if args.linear_time:
        tframes = tmin + (tmax - tmin) * np.arange(args.frames + 1) / args.frames
    else:
        tsel = np.sort(data['t'][data['t'] <= tmax])
        tframes = np.concatenate([[tmin], np.quantile(tsel, np.arange(1, args.frames + 1) / args.frames)])
    if args.simultaneous:
        # Branch vectors and hits develop together in time
        for f, tf in enumerate(tframes):
            yield frame(tf, 0., 0., args.hold if f == 0 else 1, f't = {tf:.2f} ns')
    else:
        # first the Branch vectors shoot out (equidistant in time, until all of them are complete),
        # then the hits develop in time
        tvec = np.amax(data['b_t0'] + data['b_length'] / C_LIGHT)
        for f in range(1, args.frames + 1):
            tf = tmin + (tvec - tmin) * f / args.frames
            yield frame(tf, 0., 0., args.hold if f == args.frames else 1, f'Branches, t = {tf:.2f} ns', show_hits=False)
        # each hit leaves the vector in the order of its arrival time (the frame of its arrival time,
        # equidistant in time or in quantiles as above), and takes a fixed number of frames to reach its cell
        nf, travel = args.hit_frames, args.travel_frames
        if args.linear_time: fdep = np.clip((data['t'] - tmin) / (tmax - tmin), 0, 1) * nf
        else: fdep = np.clip(np.searchsorted(tsel, data['t']) / max(len(tsel), 1), 0, 1) * nf
        for f in range(1, nf + travel + 1):
            u = smoothstep((f - fdep) / travel)
            tf = np.quantile(tsel, min(f / nf, 1)) if not args.linear_time else tmin + (tmax - tmin) * min(f / nf, 1)
            yield frame(tf, 0., 0., args.hold if f == nf + travel else 1, f'hits, t = {tf:.2f} ns',
                        full_vectors=True, u=(np.where(f >= fdep, u, 0.), f >= fdep))
    # late hits arrive, and the simulated hits and Branch vectors turn into RecHits
    tlate = max(np.amax(data['t']), tmax)
    for f in range(1, args.final_frames + 1):
        v = smoothstep(f / args.final_frames)
        yield frame(tmax + v * (tlate - tmax), v, v, args.hold if f == args.final_frames else 1, 'RecHits',
                    full_vectors=not args.simultaneous, u=None if args.simultaneous else (np.ones(len(data['t'])), np.ones(len(data['t']), dtype=bool)))


def render(fig, ax, fr, cmap, norm, args, limits):
    '''
    Draw one frame and return it as an RGBA array.
    '''
    ax.cla()
    pos, alpha, colors = fr['pos'], fr['alpha'], fr['colors']
    m = alpha > 0
    if args.view == '3d': m &= (pos[:, 2] > 0)
    rgba = cmap(norm(colors[m]))
    rgba[:, 3] = alpha[m]
    if args.view == '3d':
        ax.scatter(pos[m, 0], pos[m, 1], pos[m, 2], c=rgba, s=args.markersize, linewidths=0)
    else:
        ax.scatter(pos[m, 0], pos[m, 1], c=rgba, s=args.markersize, linewidths=0)
    # vectors, with a colour gradient (layer at each piece of the vector) and a width growing with the energy
    a, b = fr['seg_a'], fr['seg_b']
    sm = (fr['seg_alpha'] > 0) & (np.linalg.norm(b - a, axis=1) > 1e-3)
    if args.view == '3d': sm &= (a[:, 2] > 0)
    if np.any(sm):
        a, b = a[sm], b[sm]
        t = np.linspace(0, 1, NPIECES + 1)
        pts = a[:, None, :] + t[None, :, None] * (b - a)[:, None, :]
        pieces = np.stack([pts[:, :-1], pts[:, 1:]], axis=2)
        mid = 0.5 * (pieces[:, :, 0] + pieces[:, :, 1])
        layer = np.interp(np.abs(mid[:, :, 2]), *limits['zlayer'])
        rgba = cmap(norm(layer.flatten()))
        rgba[:, 3] = np.repeat(fr['seg_alpha'][sm], NPIECES)
        width = args.min_linewidth + (args.linewidth - args.min_linewidth) * np.sqrt(
                np.clip(fr['seg_energy'][sm] / limits['emax'], 0, 1))
        width = np.repeat(width, NPIECES)
        if args.view == '3d':
            ax.add_collection3d(Line3DCollection(pieces.reshape(-1, 2, 3), colors=rgba, linewidths=width,
                                                 capstyle='round'))
        else:
            ax.add_collection(LineCollection(pieces.reshape(-1, 2, 3)[:, :, :2], colors=rgba, linewidths=width,
                                             capstyle='round'))
    if args.view == '3d':
        ax.set_xlim(limits['x']); ax.set_ylim(limits['y']); ax.set_zlim(limits['z'])
        ax.set_box_aspect((args.xstretch, 1, args.zstretch * (limits['z'][1] - limits['z'][0]) / (2 * limits['maxxy'])))
        ax.view_init(elev=limits['elev'], azim=limits['azim'])
    else:
        ax.set_xlim(limits['x']); ax.set_ylim(limits['y'])
        ax.set_aspect('equal')
    ax.axis('off')
    if args.background == 'transparent':
        fig.patch.set_alpha(0); ax.patch.set_alpha(0)
    else:
        fig.patch.set_facecolor('white'); fig.patch.set_alpha(1)
    fig.canvas.draw()
    return np.array(fig.canvas.buffer_rgba())


def visible_bbox(img, args):
    ''' Bounding box (r0, r1, c0, c1) of the visible content of a rendered frame '''
    if args.background == 'transparent': visible = img[:, :, 3] > 0
    else: visible = np.any(img[:, :, :3] < 250, axis=2)
    rows = np.where(np.any(visible, axis=1))[0]
    cols = np.where(np.any(visible, axis=0))[0]
    if len(rows) == 0: return None
    return rows[0], rows[-1] + 1, cols[0], cols[-1] + 1


if __name__=='__main__':

    # read command line arguments
    parser = argparse.ArgumentParser(description='Make animated "flower" pictures')
    parser.add_argument('-m', '--mode', required=True, choices=['reco', 'truth', 'full'],
        help='reco: RecHits -> LayerClusters -> Tracksters -> TICLCandidates; truth: truth Branches -> hits -> RecHits;'
             ' full: truth and reco back to back')
    parser.add_argument('--rechits', required=True, help='Output file of the RecHit dumper')
    parser.add_argument('--layerclusters', default=None,
        help='Output file of the LayerCluster dumper, with selection=all (needed for reco mode)')
    parser.add_argument('--truth', default=None, help='Output file of the truth hit dumper (needed for truth mode)')
    parser.add_argument('-o', '--outputfile', default=None, nargs='+',
        help='Output file(s); the format follows the extension (.webp, .png = APNG, .gif; default: flower_<mode>.webp);'
             ' several files (e.g. a .webp and a .gif) can be given, the frames are rendered only once')
    parser.add_argument('-e', '--first-event', default=1, type=int, help='First event (1-based; default: 1)')
    parser.add_argument('-n', '--nevents', default=1, type=int,
        help='Number of events to stack in the animation (default: 1)')
    parser.add_argument('--view', default='3d', choices=['3d', 'xy'], help='3D view (positive endcap) or x-y projection')
    parser.add_argument('--frames', default=20, type=int,
        help='Number of frames per transition (reco) or for the time development (truth) (default: 20)')
    parser.add_argument('--final-frames', default=15, type=int,
        help='Number of frames of the transition from simulated hits to RecHits (truth mode; default: 15)')
    parser.add_argument('--lc-frames', default=40, type=int,
        help='Number of frames of the transition from RecHits to LayerClusters (reco and full mode; default: 40)')
    parser.add_argument('--hit-frames', default=40, type=int,
        help='Number of frames over which the hits leave the Branch vectors (truth and full mode; default: 40)')
    parser.add_argument('--travel-frames', default=12, type=int,
        help='Number of frames a hit takes to move from the Branch vector to its cell (truth and full mode; default: 12)')
    parser.add_argument('--other-rechits', default=False, action='store_true',
        help='Full mode: show the RecHits not produced by the truth Branches (noise, pileup) in a separate step'
             ' before the reco part (default: they only appear as part of the LayerClusters)')
    parser.add_argument('--fps', default=12, type=float, help='Frames per second (default: 12)')
    parser.add_argument('--hold', default=12, type=int,
        help='Duration (in frames) of the pause at the start and end of each stage (default: 12)')
    parser.add_argument('--tmax', default=None, type=float,
        help='End time of the time development in ns (truth mode; default: 95th percentile of the hit times)')
    parser.add_argument('--linear-time', default=False, action='store_true',
        help='Equidistant frame times (truth mode; default: frame times at equidistant quantiles of the hit times)')
    parser.add_argument('--simultaneous', default=False, action='store_true',
        help='Let the Branch vectors and the hits develop together in time'
             ' (truth mode; default: first the Branch vectors, then the hits)')
    parser.add_argument('--signal-only', default=False, action='store_true',
        help='Only use truth Branches from the signal interaction (truth mode)')
    parser.add_argument('--all-rechits', default=False, action='store_true',
        help='Show all RecHits at the end (truth mode; default: only those with a simulated hit of the Branches)')
    parser.add_argument('--markersize', default=1.5, type=float, help='Marker size of the points (default: 1.5)')
    parser.add_argument('--linewidth', default=3., type=float,
        help='Line width of the vectors of the highest-energy object; the width scales with sqrt(energy) (default: 3)')
    parser.add_argument('--min-linewidth', default=0.3, type=float, help='Minimum line width of the vectors (default: 0.3)')
    parser.add_argument('--min-length', default=3., type=float, help='Minimum length of the vectors in cm (default: 3)')
    parser.add_argument('--truth-quantile', default=0.02, type=float,
        help='The Branch vectors cover their hits between this quantile and 1 - this quantile'
             ' (along the axis; truth mode; default: 0.02)')
    parser.add_argument('--min-axis-cos', default=0.8, type=float,
        help='If the cosine of the angle between the principal axis of the hits of a Branch and the direction'
             ' from the origin is smaller than this, use the latter (truth mode; default: 0.8)')
    parser.add_argument('--dpi', default=150, type=int, help='Resolution (default: 150)')
    parser.add_argument('--xstretch', default=1.5, type=float,
        help='Stretch factor of the x-axis in the 3D view, for more depth (default: 1.5)')
    parser.add_argument('--zstretch', default=0.6, type=float,
        help='Stretch factor of the z-axis in the 3D view, relative to equal scale with y (default: 0.6)')
    parser.add_argument('--cmap', default=None,
        help='Colour map (default: a random one, from all matplotlib colour maps except cyclic, diverging and discrete ones)')
    parser.add_argument('--elev-range', default=[10, 60], type=float, nargs=2,
        help='Range of the (random) elevation angle in degrees of the 3D view (default: 10 60)')
    parser.add_argument('--azim-range', default=[-90, 90], type=float, nargs=2,
        help='Range of the (random) azimuthal angle in degrees of the 3D view (default: -90 90)')
    parser.add_argument('--background', default='white', choices=['transparent', 'white'],
        help='Background (default: white)')
    parser.add_argument('--seed', default=None, type=int,
        help='Random seed for the colour map and viewing angle choice (default: none, i.e. different on every run)')
    args = parser.parse_args()
    if args.seed is not None: random.seed(args.seed)
    if args.mode in ('reco', 'full') and args.layerclusters is None: raise Exception('ERROR: reco and full mode need --layerclusters')
    if args.mode in ('truth', 'full') and args.truth is None: raise Exception('ERROR: truth and full mode need --truth')
    if args.outputfile is None: args.outputfile = [f'flower_{args.mode}.webp']
    for outputfile in args.outputfile:
        ext = os.path.splitext(outputfile)[1].lower()
        if ext not in ['.png', '.webp', '.gif']: raise Exception(f'ERROR: unsupported output format {ext}')

    # build the frames
    # (and collect all positions, the energies of the vectors, and |z| and layer pairs, for the common scales)
    frames, allpos, energies, absz, layer = [], [], [], [], []
    if args.mode in ('truth', 'full'):
        tdata = build_truth(args)
        frames += list(truth_frames(tdata, args))
        allpos += [tdata['cell'], tdata['b_start'], tdata['rh_pos'],
                   tdata['b_start'] + tdata['b_length'][:, None] * tdata['b_axis']]
        energies.append(tdata['b_energy'])
        absz.append(tdata['zlayer'][0]); layer.append(tdata['zlayer'][1])
    if args.mode in ('reco', 'full'):
        rdata = build_reco(args)
        if args.mode == 'full' and not args.all_rechits and not args.other_rechits:
            # the RecHits not produced by the truth Branches (noise, pileup) are not shown at the start of the reco part;
            # those in a LayerCluster appear while the RecHits move into the LayerClusters
            rdata['alive'][0] = tdata['rh_matched']
        rframes = list(reco_frames(rdata, args))
        if args.mode == 'full':
            # optionally, the RecHits not produced by the truth Branches (noise, pileup) appear, then the reco part starts
            matched = tdata['rh_matched']
            if args.other_rechits and not args.all_rechits and not np.all(matched):
                for f in range(1, args.final_frames + 1):
                    u = smoothstep(f / args.final_frames)
                    fr = dict(rframes[0])
                    fr['alpha'] = np.where(matched, 1., u)
                    fr['hold'] = args.hold if f == args.final_frames else 1
                    fr['label'] = 'all RecHits'
                    frames.append(fr)
            rframes = rframes[1:]
        frames += rframes
        allpos += [rdata['pos'].reshape(-1, 3), rdata['seg_a'].reshape(-1, 3), rdata['seg_b'].reshape(-1, 3)]
        energies.append(rdata['seg_energy'].flatten())
        absz.append(rdata['zlayer'][0]); layer.append(rdata['zlayer'][1])
    allpos = np.concatenate(allpos)
    energies = np.concatenate(energies)
    emax = np.amax(energies) if energies.size > 0 else 1.
    print(f'Number of frames: {len(frames)}')

    # fixed axis limits, colour map and viewing angles (same for all frames)
    maxxy = max(np.amax(np.abs(allpos[:, 0])), np.amax(np.abs(allpos[:, 1])))
    zpos = allpos[allpos[:, 2] > 0, 2]
    limits = {'x': (-maxxy, maxxy), 'y': (-maxxy, maxxy), 'maxxy': maxxy, 'emax': emax,
              'z': (np.amin(zpos), np.amax(zpos)) if len(zpos) > 0 else (0, 1)}
    # mapping of |z| to layer, for the colour gradient along the vectors (median |z| per layer)
    absz, layer = np.concatenate(absz), np.concatenate(layer)
    layers = np.unique(layer)
    limits['zlayer'] = (np.array([np.median(absz[layer == l]) for l in layers]), layers.astype(float))
    order = np.argsort(limits['zlayer'][0])
    limits['zlayer'] = (limits['zlayer'][0][order], limits['zlayer'][1][order])
    cmap_name = args.cmap if args.cmap is not None else random.choice(get_allowed_cmaps())
    limits['elev'] = random.uniform(*args.elev_range)
    limits['azim'] = random.uniform(*args.azim_range)
    print(f'Using colour map {cmap_name}' + (f', viewing angles elev={limits["elev"]:.0f}, azim={limits["azim"]:.0f}' if args.view == '3d' else ''))
    cmap = plt.get_cmap(cmap_name)
    norm = matplotlib.colors.Normalize(vmin=np.amin(layers), vmax=np.amax(layers))

    # set up the figure
    fig = plt.figure(figsize=(8, 8), dpi=args.dpi)
    ax = fig.add_axes([0, 0, 1, 1], projection='3d' if args.view == '3d' else None)

    # determine the crop box from all frames, then render and crop all frames
    boxes = [visible_bbox(render(fig, ax, fr, cmap, norm, args, limits), args) for fr in frames]
    boxes = [b for b in boxes if b is not None]
    r0, r1 = min(b[0] for b in boxes), max(b[1] for b in boxes)
    c0, c1 = min(b[2] for b in boxes), max(b[3] for b in boxes)
    pad = int(0.02 * max(r1 - r0, c1 - c0))
    images, durations = [], []
    for i, fr in enumerate(frames):
        if i % 10 == 0: print(f'Rendering frame {i+1}/{len(frames)} ({fr["label"]})...', flush=True)
        img = render(fig, ax, fr, cmap, norm, args, limits)
        img = img[max(r0 - pad, 0):r1 + pad, max(c0 - pad, 0):c1 + pad]
        image = Image.fromarray(np.ascontiguousarray(img), mode='RGBA')
        if args.background == 'white': image = image.convert('RGB')
        images.append(image)
        durations.append(int(round(1000. / args.fps * fr['hold'])))
    plt.close(fig)

    # write the animation(s)
    for outputfile in args.outputfile:
        ext = os.path.splitext(outputfile)[1].lower()
        outputdir = os.path.dirname(outputfile)
        if outputdir and not os.path.exists(outputdir): os.makedirs(outputdir)
        kwargs = {'save_all': True, 'append_images': images[1:], 'duration': durations, 'loop': 0}
        if ext == '.png': kwargs.update({'disposal': 1, 'blend': 0})
        if ext == '.webp': kwargs.update({'lossless': False, 'quality': 90})
        if ext == '.gif': kwargs.update({'disposal': 2})
        images[0].save(outputfile, **kwargs)
        print(f'Written {outputfile} ({len(images)} frames, {os.path.getsize(outputfile)/1e6:.1f} MB)')
