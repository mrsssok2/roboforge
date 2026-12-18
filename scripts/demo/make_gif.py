"""Frames (PNG) -> docs/media/roboforge_demo.gif, under a size cap (default 8 MB): shrinks the width until it fits."""

import sys
from pathlib import Path

from PIL import Image

frames_dir, out, cap = Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]) * 1e6 if len(sys.argv) > 3 else 8e6
paths = sorted(frames_dir.glob("*.png"))
for width in (960, 860, 760, 640):
    imgs = []
    for p in paths:
        im = Image.open(p).convert("RGB")
        im = im.resize((width, round(im.height * width / im.width)), Image.LANCZOS)
        imgs.append(im.quantize(colors=128, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE))
    imgs[0].save(out, save_all=True, append_images=imgs[1:], duration=300, loop=0, optimize=True, disposal=1)
    size = out.stat().st_size
    print(f"{len(paths)} frames, width {width}: {size / 1e6:.2f} MB")
    if size < cap:
        break
else:
    sys.exit(f"still over {cap / 1e6:.0f} MB")
