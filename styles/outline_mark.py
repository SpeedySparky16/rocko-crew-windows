"""Give a transparent mark a solid outline (used for the lower-third bolt, so it joins the name box).
usage: outline_mark.py <mark.png> <out.png> <#hex> <width as a share of mark height> [--solid] [--tint #hex] [--height px]
--inside a b backs only the opening of the mark between those shares of its height (shape unchanged; use width 0).
--flat share  makes the outline end straight across: from that share of the height down it is one flat-bottomed base.
--solid also backs the inside of an open mark (each row, first to last pixel); --tint recolours the mark."""
import math, sys
from PIL import Image, ImageChops

src, out, colour, share = sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4])
mark = Image.open(src).convert("RGBA")
opt = sys.argv[5:]
if "--height" in opt:
    h = int(opt[opt.index("--height") + 1])
    mark = mark.resize((round(mark.width * h / mark.height), h), Image.LANCZOS)
if "--tint" in opt:
    tinted = Image.new("RGBA", mark.size, opt[opt.index("--tint") + 1])
    tinted.putalpha(mark.getchannel("A"))
    mark = tinted
r = round(mark.height * share)
base = Image.new("RGBA", (mark.width + 2 * r, mark.height + 2 * r), (0, 0, 0, 0))
base.alpha_composite(mark, (r, r))
alpha = base.getchannel("A")
grown = alpha.copy()
for radius in range(4, r + 4, 4):                      # rings of offsets fill the outline with round corners
    radius = min(radius, r)
    for n in range(72):
        a = 2 * math.pi * n / 72
        grown = ImageChops.lighter(grown, ImageChops.offset(alpha, round(radius * math.cos(a)), round(radius * math.sin(a))))
if "--solid" in opt or "--inside" in opt:
    px = grown.load()
    first, last = 0, grown.height
    if "--inside" in opt:
        i = opt.index("--inside")
        first, last = (round(r + float(v) * mark.height) for v in opt[i + 1:i + 3])
    for y in range(first, last):
        xs = [x for x in range(grown.width) if px[x, y] > 127]
        if xs:
            for x in range(xs[0] + 1, xs[-1]):
                px[x, y] = 255
if "--flat" in opt:
    px = grown.load()
    top = round(r + float(opt[opt.index("--flat") + 1]) * mark.height)
    xs = [x for x in range(grown.width) for y in range(top - 8, top + 8) if px[x, y] > 127]
    floor = grown.getbbox()[3]
    for y in range(top, floor):
        for x in range(min(xs), max(xs) + 1):
            px[x, y] = 255
    cx, cy = max(xs) - r, floor - 1 - r                    # bottom right rounds like the outline's other corners
    for y in range(cy, floor):
        for x in range(cx, grown.width):
            px[x, y] = round(px[x, y] * min(1.0, max(0.0, r + 0.5 - math.hypot(x - cx, y - cy))))
edge = Image.new("RGBA", base.size, colour)
edge.putalpha(grown)
edge.alpha_composite(base)
edge.save(out)
