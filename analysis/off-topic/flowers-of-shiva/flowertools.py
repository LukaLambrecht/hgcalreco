# Common plotting tools for the flower plots (plot_flower.py and plot_flower_rechits.py)

import os
import random
import numpy as np
import matplotlib.pyplot as plt
from PIL import Image


# colour maps that are excluded from the random choice
# (see https://matplotlib.org/stable/users/explain/colors/colormaps.html for the categories;
#  reversed versions ending in '_r' are excluded as well)
EXCLUDED_CMAPS = {
    # cyclic
    'twilight', 'twilight_shifted', 'hsv',
    # diverging
    'PiYG', 'PRGn', 'BrBG', 'PuOr', 'RdGy', 'RdBu', 'RdYlBu', 'RdYlGn', 'Spectral',
    'coolwarm', 'bwr', 'seismic', 'berlin', 'managua', 'vanimo',
    # qualitative (also caught by the check on the number of colours below)
    'Pastel1', 'Pastel2', 'Paired', 'Accent', 'Dark2', 'Set1', 'Set2', 'Set3',
    'tab10', 'tab20', 'tab20b', 'tab20c',
    # miscellaneous colour maps that are effectively discrete/cyclic (many repetitions)
    'flag', 'prism',
}


def get_allowed_cmaps():
    '''
    Get the names of all colour maps available for the random choice:
    all matplotlib colour maps, except the cyclic, diverging and discrete ones.
    '''
    allowed = []
    for name in sorted(plt.colormaps()):
        base = name[:-2] if name.endswith('_r') else name
        if base in EXCLUDED_CMAPS: continue
        # discrete colour maps (with only a few colours)
        if plt.get_cmap(name).N < 256: continue
        allowed.append(name)
    return allowed


def save_cropped(fig, outputfile, dpi=600, margin=0.02, threshold=250, transparent=True):
    '''
    Render a figure and save it cropped to its visible content.
    margin: fraction of the cropped image size to keep as empty border on each side.
    threshold: for a white background, pixels with all RGB values above this are considered empty.
    transparent: if True, the background is transparent (and the image is saved as RGBA);
                 else white.
    '''
    fig.set_dpi(dpi)
    if transparent:
        fig.patch.set_alpha(0)
        for ax in fig.axes: ax.patch.set_alpha(0)
    fig.canvas.draw()
    img = np.asarray(fig.canvas.buffer_rgba())
    if transparent:
        visible = (img[:, :, 3] > 0)
    else:
        img = img[:, :, :3]
        visible = np.any(img < threshold, axis=2)
    if not np.any(visible):
        fig.savefig(outputfile, dpi=dpi, transparent=transparent)
        return
    rows = np.where(np.any(visible, axis=1))[0]
    cols = np.where(np.any(visible, axis=0))[0]
    r0, r1, c0, c1 = rows[0], rows[-1] + 1, cols[0], cols[-1] + 1
    pad = int(margin * max(r1 - r0, c1 - c0))
    r0, c0 = max(r0 - pad, 0), max(c0 - pad, 0)
    r1, c1 = min(r1 + pad, img.shape[0]), min(c1 + pad, img.shape[1])
    Image.fromarray(np.ascontiguousarray(img[r0:r1, c0:c1])).save(outputfile)


def make_flower_plots(xs, ys, zs, colors, outputdir, prefix, tag,
                      markersize=5, xstretch=1.5, zstretch=0.6, cmap=None,
                      elev_range=(10, 60), azim_range=(-90, 90), transparent=True, dpi=600):
    '''
    Make the flower plots (3D for the positive endcap, and x-y projection for both endcaps).
    xs, ys, zs: positions (numpy arrays), colors: values for the colour map (e.g. layer numbers).
    xstretch: stretch factor of the x-axis in the 3D plot (for more depth).
    zstretch: stretch factor of the z-axis in the 3D plot (relative to equal scale with y).
    cmap: name of the colour map (same for both plots); if None, a random one is picked
          from all colour maps available in matplotlib, except cyclic, diverging and discrete ones.
    elev_range, azim_range: ranges (in degrees) from which the viewing angles of the 3D plot are randomly drawn
          (elevation 0 = side view with the z-axis pointing upward, 90 = top view;
          azimuth = rotation around the z-axis).
    transparent: if True, the background is transparent, else white.
    Output files: <prefix>_<tag>_<cmap>.png and <prefix>_xy_<tag>_<cmap>.png in outputdir.
    '''
    if len(xs) == 0:
        print(f'WARNING: nothing to plot for {tag}, skipping plots.')
        return
    maxxy = max(np.amax(np.abs(xs)), np.amax(np.abs(ys)))
    if cmap is None: cmap = random.choice(get_allowed_cmaps())
    print(f'Using colour map {cmap} for {tag}')

    # 3D plot (positive endcap only)
    mask = (zs > 0)
    if np.any(mask):
        fig = plt.figure(figsize=(8, 8))
        ax = fig.add_axes([0, 0, 1, 1], projection='3d')
        ax.scatter(xs[mask], ys[mask], zs[mask], c=colors[mask], cmap=cmap, s=markersize, linewidths=0)
        zmin, zmax = np.amin(zs[mask]), np.amax(zs[mask])
        ax.set_xlim((-maxxy, maxxy))
        ax.set_ylim((-maxxy, maxxy))
        ax.set_zlim((zmin, zmax))
        # x and y on equal scale (except for the x-stretch),
        # z on the same scale as y multiplied by zstretch (< 1 for a flatter look)
        ax.set_box_aspect((xstretch, 1, zstretch * (zmax - zmin) / (2 * maxxy)))
        elev = random.uniform(*elev_range)
        azim = random.uniform(*azim_range)
        print(f'Using viewing angles elev={elev:.0f}, azim={azim:.0f} for {tag}')
        ax.view_init(elev=elev, azim=azim)
        ax.axis('off')
        save_cropped(fig, os.path.join(outputdir, f'{prefix}_{tag}_{cmap}.png'), dpi=dpi, transparent=transparent)
        plt.close(fig)

    # same plot in x-y projection (both endcaps)
    fig = plt.figure(figsize=(8, 8))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.scatter(xs, ys, c=colors, cmap=cmap, s=markersize, linewidths=0)
    ax.set_xlim((-maxxy, maxxy))
    ax.set_ylim((-maxxy, maxxy))
    ax.set_aspect('equal')
    ax.axis('off')
    save_cropped(fig, os.path.join(outputdir, f'{prefix}_xy_{tag}_{cmap}.png'), dpi=dpi, transparent=transparent)
    plt.close(fig)
