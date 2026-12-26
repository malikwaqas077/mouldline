"""Stacking parts on a pallet: how many fit in a layer, how layers lock together, and whether the stack stands safely."""

from functools import lru_cache

import numpy as np

PALLET = (1200, 1000)                             # UK standard pallet, millimetres
DECK = 150                                        # its own height


def rows(L, W, a, b):
    """A block of a x b boxes laid from the corner of an L x W space."""
    return [(i * a, j * b, a, b) for i in range(int(L // a)) for j in range(int(W // b))]


@lru_cache(maxsize=256)
def layer(a, b, L=PALLET[0], W=PALLET[1]):
    """The fullest layer found with up to four blocks of equal boxes, a well-known method for pallets.

    One block sits in each corner, alternately lengthways and sideways."""
    a, b = int(np.ceil(a)), int(np.ceil(b))
    best = max(rows(L, W, a, b), rows(L, W, b, a), key=len)
    room = min(L * W // (a * b), 10 ** 6)
    for n1 in range(L // a + 1):
        for m1 in range(W // b + 1):
            x1, y1 = n1 * a, m1 * b                                             # corner 1, lengthways
            for n2 in range((L - x1) // b + 1):
                x2 = n2 * b                                                     # corner 2, sideways
                m2 = W // a if n2 else 0
                for k2 in range(m2 + 1):
                    y2 = k2 * a
                    for n3 in range(L // a + 1):                                # corner 3, lengthways, above corner 2
                        x3, m3 = n3 * a, (W - y2) // b
                        if x1 + x3 > L:
                            m3 = min(m3, max(0, W - y1) // b)
                        y3 = m3 * b
                        x4 = (L - x3) // b * b                                  # corner 4, sideways, above corner 1
                        y4 = (W - y1) // a * a
                        if x4 + x2 > L:
                            y4 = min(y4, max(0, W - y2) // a * a)
                        count = n1 * m1 + n2 * k2 + n3 * m3 + (x4 // b) * (y4 // a)
                        if count > len(best):
                            put = ([(x, y, p, q) for x, y, p, q in rows(x1, y1, a, b)] + [(L - x - p, y, p, q) for x, y, p, q in rows(x2, y2, b, a)]
                                   + [(L - x - p, W - y - q, p, q) for x, y, p, q in rows(x3, y3, a, b)] + [(x, W - y - q, p, q) for x, y, p, q in rows(x4, y4, b, a)])
                            if clear(put, L, W):
                                best = put
                        if len(best) >= room:
                            return tuple(best)
    return tuple(best)


def clear(put, L, W):
    """No box over the edge and no two boxes in the same place."""
    b = np.array(put, float)
    if (b[:, :2] < 0).any() or (b[:, 0] + b[:, 2] > L).any() or (b[:, 1] + b[:, 3] > W).any():
        return False
    x, y, w, h = b.T
    hit = (x[:, None] < x + w) & (x < (x + w)[:, None]) & (y[:, None] < y + h) & (y < (y + h)[:, None])
    return hit.sum() == len(b)


def centred(put, L, W):
    b = np.array(put, float)
    dx = (L - (b[:, 0] + b[:, 2]).max() - b[:, 0].min()) / 2
    dy = (W - (b[:, 1] + b[:, 3]).max() - b[:, 1].min()) / 2
    b[:, 0] += dx
    b[:, 1] += dy
    return b


def turned(b, L, W, how):
    """The same layer seen in a mirror or turned half round, which is how layers are made to lock."""
    c = b.copy()
    if how in ("half turn", "mirror x"):
        c[:, 0] = L - b[:, 0] - b[:, 2]
    if how in ("half turn", "mirror y"):
        c[:, 1] = W - b[:, 1] - b[:, 3]
    return c


def overlap(top, low):
    """Area each top box shares with each box below."""
    w = np.minimum(top[:, None, 0] + top[:, None, 2], low[None, :, 0] + low[None, :, 2]) - np.maximum(top[:, None, 0], low[None, :, 0])
    h = np.minimum(top[:, None, 1] + top[:, None, 3], low[None, :, 1] + low[None, :, 3]) - np.maximum(top[:, None, 1], low[None, :, 1])
    return np.maximum(w, 0) * np.maximum(h, 0)


def plan(length, width, height, mass, max_height=1500, max_mass=1000, gap=8, grip=2.0, want=None):
    """Pallet pattern and checks for one product. Lengths in millimetres, masses in kilograms."""
    if min(length, width, height, mass) <= 0:
        raise ValueError("Sizes and mass must be above zero.")
    L, W = PALLET
    a, b = max(length, width) + gap, min(length, width) + gap
    if a > L or b > W:
        raise ValueError("One part is larger than the pallet.")
    if a * b < 90 * 90:
        raise ValueError("Parts this small belong in a crate, not placed one by one.")
    base = centred(layer(a, b), L, W)
    ways = {h: turned(base, L, W, h) for h in ("same", "half turn", "mirror x", "mirror y")}

    def locking(t):
        o = overlap(t, base)
        return float(((o > 0.05 * t[:, 2:3] * t[:, 3:4]).sum(1) >= 2).mean())

    def held(t):
        return float(min((overlap(t, base).sum(1) / (t[:, 2] * t[:, 3])).min(), 1.0))
    how = max(ways, key=lambda h: (held(ways[h]) >= 0.7, round(locking(ways[h]), 3), round(held(ways[h]), 3), h == "same"))      # first carry, then lock
    per = len(base)
    layers = min(int((max_height - DECK) // height), int(max_mass // (per * mass)))
    if want:
        layers = min(layers, int(np.ceil(want / per)))
    if layers < 1:
        raise ValueError("Not even one layer fits the height and mass limits.")
    boxes = [dict(layer=k, x=float(x), y=float(y), w=float(w), h=float(h)) for k in range(layers) for x, y, w, h in (base if k % 2 == 0 else ways[how])]
    boxes = boxes[:want] if want else boxes
    support = held(ways[how]) if layers > 1 else 1.0
    cx = np.mean([q["x"] + q["w"] / 2 for q in boxes]) - L / 2
    cy = np.mean([q["y"] + q["h"] / 2 for q in boxes]) - W / 2
    top = DECK + layers * height
    cz = DECK + np.mean([(q["layer"] + 0.5) * height for q in boxes])
    foot_x, foot_y = (base[:, 0].min(), (base[:, 0] + base[:, 2]).max()), (base[:, 1].min(), (base[:, 1] + base[:, 3]).max())
    half = min(L / 2 + cx - foot_x[0], foot_x[1] - L / 2 - cx, W / 2 + cy - foot_y[0], foot_y[1] - W / 2 - cy)
    return dict(per_layer=per, layers=layers, total=len(boxes), boxes=boxes, how=how, locked=locking(ways[how]), support=support, height=float(top), mass=float(len(boxes) * mass),
                used=float(per * a * b / (L * W)), offset=[float(cx), float(cy)], tip_g=float(half / (cz - DECK)), lift=mass + grip,
                notes=notes(mass + grip, support, locking(ways[how]), half / (cz - DECK), len(boxes) * mass))


def notes(lift, support, locked, tip, mass):
    n = []
    if lift > 12.5:
        n.append(f"Part and gripper weigh {lift:.1f} kg. The UR10e carries 12.5 kg at most, so stacking this part needs a larger robot than painting it.")
    if support < 0.7:
        n.append(f"Some parts rest on only {support:.0%} of their base.")
    if locked < 0.5:
        n.append("The layers do not lock together, so the pallet needs a sheet between layers, or wrapping, before it moves.")
    if tip < 0.5:
        n.append(f"The stack would start to tip at {tip:.2f} g. The usual target for road loads is 0.5 g sideways.")
    return n
