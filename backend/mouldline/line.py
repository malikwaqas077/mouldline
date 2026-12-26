"""How long parts take to cool, and what the whole line then makes in a shift.

Cooling: heat moves through the thickness of the part and leaves from both faces to the air. Line: a queue model in which every machine
stop, wait and buffer is played through event by event."""

import heapq
from dataclasses import dataclass, field

import numpy as np

PVC = dict(k=0.17, rho=1400.0, c=1000.0)                                 # typical handbook values for PVC: W/mK, kg/m3, J/kgK


def cooling(wall, start=110.0, air=20.0, goal=40.0, h=10.0, nodes=41, longest=8 * 3600.0):
    """Temperature through the wall over time. `h` is the heat leaving the surface: about 10 W/m2K in still air, 40 with fans.

    Returns the time until the hottest point is at `goal`, with the curves for the middle and the surface."""
    if goal <= air:
        raise ValueError("Parts cannot cool below the air around them.")
    a, dx = PVC["k"] / (PVC["rho"] * PVC["c"]), wall / (nodes - 1)
    dt = min(20.0, longest / 200)
    r, bi = a * dt / dx ** 2, h * dx / PVC["k"]
    A = np.diag(np.full(nodes, 1 + 2 * r)) + np.diag(np.full(nodes - 1, -r), 1) + np.diag(np.full(nodes - 1, -r), -1)
    A[0, 0] = A[-1, -1] = 1 + 2 * r * (1 + bi)
    A[0, 1] = A[-1, -2] = -2 * r
    inv = np.linalg.inv(A)
    T, t, out = np.full(nodes, float(start)), 0.0, [(0.0, start, start)]
    push = np.zeros(nodes)
    push[0] = push[-1] = 2 * r * bi * air
    while T.max() > goal and t < longest:
        T = inv @ (T + push)
        t += dt
        out.append((t, float(T[nodes // 2]), float(T[0])))
    return t, out


@dataclass(order=True)
class Event:
    t: float
    n: int
    what: str = field(compare=False)
    who: int = field(compare=False, default=0)


@dataclass(frozen=True)
class Station:
    name: str
    count: int                                                            # people or machines side by side
    seconds: float                                                        # work per part
    spread: float = 0.15                                                  # how much that varies (standard deviation over mean)
    buffer: int = 10 ** 6                                                 # room in front of it
    up: float = 0.0                                                       # mean minutes between stops, 0 for never
    down: float = 0.0                                                     # mean minutes to repair


def work(r, mean, cv):
    if cv <= 0:
        return mean
    if cv == 1:
        return r.exponential(mean)
    s = np.sqrt(np.log(1 + cv ** 2))
    return r.lognormal(np.log(mean) - s ** 2 / 2, s)


def run(stations, moulds, cool, hours=8.0, warm=2.0, seed=0, arrive_cv=0.02):
    """Play one shift. `moulds` is a list of moulding cycle times in seconds, one per machine. Machines stop when there is no room.

    `cool` is the cooling time in seconds and happens between the moulding machines and the first station, on racks."""
    r = np.random.default_rng(seed)
    end, start = (hours + warm) * 3600, warm * 3600
    q, n = [], 0

    def at(t, what, who=0):
        nonlocal n
        n += 1
        heapq.heappush(q, Event(t, n, what, who))
    k = len(stations)
    wait, busy, held, stopped = [0] * k, [0] * k, [0] * k, [0] * k
    area, made, racks, last = np.zeros(k), 0, 0.0, 0.0
    queue = np.zeros(k)
    on_rack = 0
    for m, c in enumerate(moulds):
        at(work(r, c, arrive_cv) + r.uniform(0, c), "moulded", m)
    for i, s in enumerate(stations):
        if s.up:
            for _ in range(s.count):
                at(r.exponential(s.up * 60), "break", i)
    peak = np.zeros(k)

    def go(t):
        """Start whatever can start, from the end of the line backwards, so that freed space is used at once."""
        again = True
        while again:
            again = False
            for i in range(k - 1, -1, -1):
                s = stations[i]
                while held[i] and (i == k - 1 or wait[i + 1] < stations[i + 1].buffer):
                    held[i] -= 1
                    if i < k - 1:
                        wait[i + 1] += 1
                    again = True
                while wait[i] and busy[i] + held[i] + stopped[i] < s.count:
                    wait[i] -= 1
                    busy[i] += 1
                    at(t + work(r, s.seconds, s.spread), "done", i)
                    again = True
    while q:
        e = heapq.heappop(q)
        t = min(e.t, end)
        if t > start:
            d = t - max(last, start)
            area += np.array(busy) * d
            queue += np.array(wait) * d
            racks += on_rack * d
        last = t
        if e.t > end:
            break
        if e.what == "moulded":
            on_rack += 1
            at(t + cool, "cool")
            at(t + work(r, moulds[e.who], arrive_cv), "moulded", e.who)
        elif e.what == "cool":
            if wait[0] < stations[0].buffer:
                on_rack -= 1
                wait[0] += 1
            else:
                at(t + 10, "cool")                                                       # stays on the rack until there is room
        elif e.what == "done":
            busy[e.who] -= 1
            held[e.who] += 1
            if e.who == k - 1:
                held[e.who] -= 1
                made += t > start
        elif e.what == "break":
            stopped[e.who] += 1
            at(t + r.exponential(stations[e.who].down * 60), "fixed", e.who)
        elif e.what == "fixed":
            stopped[e.who] -= 1
            at(t + r.exponential(stations[e.who].up * 60), "break", e.who)
        go(t)
        peak = np.maximum(peak, wait)
    span = hours * 3600
    use = area / span / np.array([s.count for s in stations])
    return dict(made=int(made), per_hour=made / hours, racks=racks / span, stations=[dict(name=s.name, count=s.count, busy=float(u), waiting=float(w / span), peak=int(p))
                for s, u, w, p in zip(stations, use, queue, peak, strict=True)])


def compare(stations, moulds, cool, hours=8.0, runs=12, **kw):
    """Several shifts with different luck, so that the answer comes with its spread."""
    R = [run(stations, moulds, cool, hours, seed=s, **kw) for s in range(runs)]
    made = np.array([x["made"] for x in R], float)
    st = [dict(name=s.name, count=s.count, busy=float(np.mean([x["stations"][i]["busy"] for x in R])), waiting=float(np.mean([x["stations"][i]["waiting"] for x in R])),
               peak=int(max(x["stations"][i]["peak"] for x in R))) for i, s in enumerate(stations)]
    supply = hours * 3600 * sum(1 / m for m in moulds)
    slow = max(st, key=lambda s: s["busy"])
    return dict(made=float(made.mean()), low=float(np.quantile(made, 0.1)), high=float(np.quantile(made, 0.9)), supply=supply, racks=float(np.mean([x["racks"] for x in R])),
                stations=st, slowest=slow["name"] if made.mean() < 0.98 * supply else "Moulding")
