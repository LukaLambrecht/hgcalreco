#!/usr/bin/env python3

# Ad-hoc script to compose several animated GIFs onto a static background
# and write the result as a single animated GIF.
#
# The background is expected to contain the first frame of each GIF (as in a Google
# Slides PNG export). Each GIF's placement is either given explicitly
# (--gif file x y w h, in background pixels) or fitted automatically by matching the
# GIF's first frame to the background (--gif file).
# Inside the GIF rectangles, all non-"keep" pixels of the background (i.e. the static
# first frames) are erased; the remaining background (e.g. green stems) is kept.
# GIFs are blended with "darken" (pixel-wise minimum), so white GIF background is
# effectively transparent.
#
# Example:
#   python3 compose_gif.py -b slide.png -o slide.gif -s 2 \
#     --gif left.gif --gif middle.gif --gif right.gif

import argparse
import numpy as np
from PIL import Image


def darkness(rgb, keep):
    return (255. - rgb.min(axis=-1)) * ~keep


def keep_mask(rgb, keep_color):
    r, g, b = rgb[..., 0], rgb[..., 1], rgb[..., 2]
    if keep_color == 'green':
        return (g > r + 20) & (g > b + 20)
    if keep_color == 'none':
        return np.zeros(rgb.shape[:2], dtype=bool)
    raise ValueError(keep_color)


def first_frame(gif):
    im = Image.open(gif)
    im.seek(0)
    return im.convert('RGB')


def fit_placement(bg_dark, frame, scales, region=None):
    """Find (x, y, w, h) maximizing the normalized cross-correlation of darkness."""
    H, W = bg_dark.shape
    target = bg_dark if region is None else bg_dark * region
    best = None
    for s in scales:
        w, h = round(frame.width * s), round(frame.height * s)
        t = 255. - np.asarray(frame.resize((w, h), Image.LANCZOS)).astype(float).min(axis=-1)
        norm = np.sqrt((t ** 2).sum())
        if norm == 0:
            continue
        shape = (H + h, W + w)
        A = np.zeros(shape)
        A[:H, :W] = target
        B = np.zeros(shape)
        B[:h, :w] = t
        c = np.fft.irfft2(np.fft.rfft2(A) * np.conj(np.fft.rfft2(B)), s=shape) / norm
        iy, ix = np.unravel_index(c.argmax(), c.shape)
        x = ix if ix < W else ix - shape[1]
        y = iy if iy < H else iy - shape[0]
        if best is None or c[iy, ix] > best[0]:
            best = (c[iy, ix], x, y, w, h)
    return best[1:]


def read_frames(gif):
    im = Image.open(gif)
    frames, durations = [], []
    for i in range(im.n_frames):
        im.seek(i)
        frames.append(im.convert('RGB'))
        durations.append(im.info.get('duration', 100))
    return frames, durations


def paste_box(x, y, w, h, W, H):
    """Clip a box to the canvas: return (canvas slice, source slice) or None."""
    x0, y0, x1, y1 = max(x, 0), max(y, 0), min(x + w, W), min(y + h, H)
    if x1 <= x0 or y1 <= y0:
        return None
    return (slice(y0, y1), slice(x0, x1)), (slice(y0 - y, y1 - y), slice(x0 - x, x1 - x))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('-b', '--background', required=True, help='Background image (e.g. slide PNG).')
    parser.add_argument('-o', '--outputfile', required=True, help='Output GIF.')
    parser.add_argument('--gif', nargs='+', action='append', required=True, metavar='ARG',
                        help='GIF file, optionally followed by x y w h in background pixels'
                             ' (otherwise fitted automatically). Repeat for each GIF.')
    parser.add_argument('-s', '--scale', type=float, default=1.,
                        help='Output scale factor w.r.t. the background size (default: 1).')
    parser.add_argument('--keep-color', choices=['green', 'none'], default='green',
                        help='Background pixels of this colour are kept inside GIF boxes'
                             ' (default: green, for the stems).')
    parser.add_argument('--scale-range', type=float, nargs=2, default=None,
                        help='Range of GIF scale factors to scan in the automatic fit'
                             ' (default: 0.05 up to the scale where the GIF fills the background).')
    parser.add_argument('--scale-step', type=float, default=0.0025)
    parser.add_argument('--colors', type=int, default=256, help='Number of palette colours.')
    args = parser.parse_args()

    bg = Image.open(args.background).convert('RGB')
    bg_arr = np.asarray(bg).astype(float)
    keep = keep_mask(bg_arr, args.keep_color)
    bg_dark = darkness(bg_arr, keep)
    W, H = bg.size

    # placements in background pixels
    placements = []
    used = np.zeros((H, W), dtype=bool)
    for entry in args.gif:
        gif = entry[0]
        if len(entry) == 5:
            x, y, w, h = (int(round(float(v))) for v in entry[1:])
        elif len(entry) == 1:
            # fit on the part of the background not yet claimed by previous GIFs
            region = ~used
            frame = first_frame(gif)
            smin, smax = args.scale_range or (0.05, min(W / frame.width, H / frame.height))
            scales = np.arange(smin, smax, args.scale_step)
            # coarse scan, then refine around the best scale
            coarse = np.arange(smin, smax, 0.02)
            x, y, w, h = fit_placement(bg_dark, frame, coarse, region)
            s0 = w / frame.width
            fine = scales[np.abs(scales - s0) < 0.03]
            x, y, w, h = fit_placement(bg_dark, frame, fine, region)
        else:
            parser.error('--gif takes a file, optionally followed by exactly x y w h')
        print('{}: x={} y={} w={} h={}'.format(gif, x, y, w, h))
        placements.append((gif, x, y, w, h))
        box = paste_box(x, y, w, h, W, H)
        if box is not None:
            used[box[0]] = True

    # clean background: erase non-keep pixels inside the GIF boxes, then rescale
    clean = bg_arr.copy()
    for gif, x, y, w, h in placements:
        box = paste_box(x, y, w, h, W, H)
        if box is not None:
            sub = clean[box[0]]
            sub[~keep[box[0]]] = 255.
    OW, OH = round(W * args.scale), round(H * args.scale)
    clean = Image.fromarray(clean.astype(np.uint8)).resize((OW, OH), Image.LANCZOS)
    clean = np.asarray(clean)

    # read and resize GIFs
    gifs = []
    for gif, x, y, w, h in placements:
        frames, durations = read_frames(gif)
        x, y = round(x * args.scale), round(y * args.scale)
        w, h = round(w * args.scale), round(h * args.scale)
        frames = [np.asarray(f.resize((w, h), Image.LANCZOS)) for f in frames]
        gifs.append((frames, durations, paste_box(x, y, w, h, OW, OH)))

    nframes = max(len(g[0]) for g in gifs)
    if len(set(len(g[0]) for g in gifs)) > 1 or len(set(tuple(g[1]) for g in gifs)) > 1:
        print('WARNING: GIFs have different frame counts or timings;'
              ' using the timing of the longest one, shorter ones are looped.')
    durations = max(gifs, key=lambda g: len(g[0]))[1]

    out = []
    for i in range(nframes):
        canvas = clean.copy()
        for frames, _, box in gifs:
            if box is None:
                continue
            frame = frames[i % len(frames)]
            canvas[box[0]] = np.minimum(canvas[box[0]], frame[box[1]])
        out.append(Image.fromarray(canvas).quantize(args.colors, method=Image.MEDIANCUT))
    out[0].save(args.outputfile, save_all=True, append_images=out[1:],
                duration=durations, loop=0, disposal=1, optimize=False)
    print('Written {} ({} frames, {}x{})'.format(args.outputfile, nframes, OW, OH))


if __name__ == '__main__':
    main()
