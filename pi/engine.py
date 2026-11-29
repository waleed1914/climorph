"""CLIMORPH motion engine - a direct port of the animation logic in climorph-circle.html.

The Pi runs this all the time; it decides where every disk points, whether or not
any screen is open. Units match the HTML: world units are feet, angles radians.

Disk index i = r * COLS + c, with r = 0 the BOTTOM row and c = 0 the LEFT column
seen from the white side (same as the HTML). Mechanism numbers on the wall are
numbered PANEL-WISE, see node_id(): 5 panels of 2 x 6, panel 1 = ids 1-12 (left bay) ...
panel 5 = 49-60, inside a panel left/right row by row from the top (white side):
  1  2 | 13 14 | 25 26 | 37 38 | 49 50
  3  4 | 15 16 | 27 28 | 39 40 | 51 52
  5  6 | 17 18 | 29 30 | 41 42 | 53 54
  7  8 | 19 20 | 31 32 | 43 44 | 55 56
  9 10 | 21 22 | 33 34 | 45 46 | 57 58
 11 12 | 23 24 | 35 36 | 47 48 | 59 60
"""
import datetime
import math
import random
import threading
import time

# ---- wall spec (keep in sync with the HTML) ----
W, H, COLS, ROWS, R = 17.0, 10.0, 10, 6, 0.75
PX, PY = W / COLS, H / ROWS    # 20.4 x 20 in centres, 5 bays of 2 x 6
BASE = 1.0
CY = BASE + H / 2
MAXA = 0.9                     # +-52 deg (old mechanical stop, only used before scaling)
NC = ROWS * COLS

# ---- angle limits of a disk, the same for every mode (degrees) ----
# Changeable at any time WITHOUT reflashing:  python pi/nodecmd.py limits <lr> <ud>
# (the controller saves them on the Pi and sends "limits" to every node, which saves them too)
LIM_LR = 24.0                  # default left/right, symmetric (= servo 40 with yawgain 1.69)
LIM_UD = 25.0                  # default up/down, symmetric (tested with the circles on)
# Soft limit, the same for every mode: out = limit * tanh(angle / reach).
# 'reach' = how far the mode usually moves (yaw deg, pitch deg, measured at normal settings).
# Normal motion then uses ~75% of the limit, bigger motion eases into the limit - never a flat stop.
MODE_REACH = {"sun": (25, 12), "wind": (20, 18), "rain": (30, 35), "heat": (40, 38),
              "audience": (40, 35), "compose": (30, 28)}


def soft_limit(a_rad, reach_deg, lim_deg):
    return math.radians(lim_deg) * math.tanh(math.degrees(a_rad) / reach_deg)

SETTING_KEYS = ("mode", "sunTime", "play", "sunPlay", "sunSpeed", "year", "month", "day",
                "windSpeed", "windDir", "rainRate", "rainSlant", "heatTemp")
MODES = ("sun", "wind", "rain", "heat", "audience", "compose")
PLAYS = ("live", "year", "off")  # live = today's sun on a loop; year = today .. RANGE_END, then again
MODE_PARK = 5.0                # s: on a mode change every mechanism eases from where it is to 90 (flat)
MODE_LOCK = MODE_PARK          # s: after a mode change the next one is refused for this long (no fast switching)
MODE_BLEND = 1.5               # s: after parking, the new movement fades in from flat
SUN_YEAR = datetime.date.today().year
RANGE_END = (12, 6)            # (month, day): dates offered on the wall run from today to this day (installation week)


def clamp(a, lo, hi):
    return lo if a < lo else hi if a > hi else a


def lerp(a, b, t):
    return a + (b - a) * t


PANEL_COLS = 2                 # one panel (bay) = 2 columns x 6 rows = 12 mechanisms


def node_id(i):
    """HTML disk index -> mechanism number on the wall, panel-wise (see the map at the top)."""
    r, c = divmod(i, COLS)
    top = ROWS - 1 - r                          # 0 = top row
    panel, pc = divmod(c, PANEL_COLS)
    return panel * ROWS * PANEL_COLS + top * PANEL_COLS + pc + 1


def disk_of(node):
    """Mechanism number -> HTML disk index (inverse of node_id)."""
    panel, k = divmod(node - 1, ROWS * PANEL_COLS)
    top, pc = divmod(k, PANEL_COLS)
    return (ROWS - 1 - top) * COLS + panel * PANEL_COLS + pc


# ---- real sun position (NOAA solar equations), same as the HTML ----
# Site: Oakville, Ontario. Wall face (+z) looks due south; +x is east (screen right).
LAT, LON = 43.45, -79.69
RAD, DEG = math.pi / 180, 180 / math.pi


def days_in(y, m):
    return (datetime.date(y + (m == 12), m % 12 + 1, 1) - datetime.timedelta(days=1)).day


def _nth_sunday(y, m, n):
    first = (datetime.date(y, m, 1).weekday() + 1) % 7        # 0 = Sunday, like JS getUTCDay
    return 1 + ((7 - first) % 7) + (n - 1) * 7


def tz_offset(y, m, d):  # Eastern time: DST from 2nd Sunday of March to 1st Sunday of November
    k, a, b = m * 100 + d, 300 + _nth_sunday(y, 3, 2), 1100 + _nth_sunday(y, 11, 1)
    return -4 if a <= k < b else -5


_EPOCH = datetime.date(1970, 1, 1)


def _solar_core(y, m, d, h):
    tz = tz_offset(y, m, d)
    jd = (datetime.date(y, m, d) - _EPOCH).days + (h - tz) / 24 + 2440587.5
    T = (jd - 2451545) / 36525
    L0 = (280.46646 + T * (36000.76983 + T * 0.0003032)) % 360
    M = 357.52911 + T * (35999.05029 - 0.0001537 * T)
    e = 0.016708634 - T * (0.000042037 + 0.0000001267 * T)
    C = (math.sin(M * RAD) * (1.914602 - T * (0.004817 + 0.000014 * T))
         + math.sin(2 * M * RAD) * (0.019993 - 0.000101 * T) + math.sin(3 * M * RAD) * 0.000289)
    om = 125.04 - 1934.136 * T
    lam = L0 + C - 0.00569 - 0.00478 * math.sin(om * RAD)
    eps0 = 23 + (26 + (21.448 - T * (46.815 + T * (0.00059 - T * 0.001813))) / 60) / 60
    eps = eps0 + 0.00256 * math.cos(om * RAD)
    decl = math.asin(math.sin(eps * RAD) * math.sin(lam * RAD))
    yv = math.tan(eps * RAD / 2) ** 2
    eot = 4 * DEG * (yv * math.sin(2 * L0 * RAD) - 2 * e * math.sin(M * RAD)
                     + 4 * e * yv * math.sin(M * RAD) * math.cos(2 * L0 * RAD)
                     - 0.5 * yv * yv * math.sin(4 * L0 * RAD) - 1.25 * e * e * math.sin(2 * M * RAD))
    return decl, eot, tz


def sun_at(y, m, d, h):
    """(elevation rad, azimuth deg from north) at local clock hour h."""
    decl, eot, tz = _solar_core(y, m, d, h)
    lat = LAT * RAD
    ha = ((h * 60 + eot + 4 * LON - 60 * tz) / 4 - 180) * RAD
    cz = clamp(math.sin(lat) * math.sin(decl) + math.cos(lat) * math.cos(decl) * math.cos(ha), -1, 1)
    el = math.pi / 2 - math.acos(cz)
    az = (math.atan2(math.sin(ha), math.cos(ha) * math.sin(lat) - math.tan(decl) * math.cos(lat)) * DEG + 540) % 360
    return el, az


def sun_day(y, m, d):
    """(sunrise, sunset) local hours."""
    decl, eot, tz = _solar_core(y, m, d, 12)
    lat = LAT * RAD
    noon = (720 - 4 * LON - eot + tz * 60) / 60
    c = clamp(math.cos(90.833 * RAD) / (math.cos(lat) * math.cos(decl)) - math.tan(lat) * math.tan(decl), -1, 1)
    h0 = math.acos(c) * DEG / 15
    return noon - h0, noon + h0


class SunAim:
    """Where the disks point in sun mode (same rule as sunAim() in the HTML):
    day = the real sun for the date; night = a straight line along the bottom (pitch ~0)
    from the sunset bearing back across the front to the sunrise bearing."""

    def __init__(self):
        self.key = None

    def __call__(self, y, m, d, h):
        if self.key != (y, m, d):
            self.key = (y, m, d)
            self.rise, self.set = sun_day(y, m, d)
            self.rise_az = sun_at(y, m, d, self.rise)[1]
            self.set_az = sun_at(y, m, d, self.set)[1]
            noon_el = sun_at(y, m, d, (self.rise + self.set) / 2)[0]
            self.peak = 0.75 + 0.25 * min(math.degrees(noon_el) / 70, 1)   # higher arc in summer
        hh = h % 24
        if self.rise <= hh <= self.set:
            el, az = sun_at(y, m, d, hh)
        else:
            f = ((hh - self.set) if hh > self.set else (hh + 24 - self.set)) / (self.rise + 24 - self.set)
            az, el = lerp(self.set_az, self.rise_az, f), 0.0
        x, y_, z = math.sin(az * RAD) * math.cos(el), max(el, 0.02), -math.cos(az * RAD) * math.cos(el)
        n = math.sqrt(x * x + y_ * y_ + z * z)
        return x / n, y_ / n, z / n

    def lift(self, h):
        """0 at night, smooth sin^2 arc by day: zero speed at sunrise and sunset (no kick),
        top at solar noon. Call after __call__ for the same date."""
        hh = h % 24
        if not (self.rise <= hh <= self.set):
            return 0.0
        return self.peak * math.sin(math.pi * (hh - self.rise) / (self.set - self.rise)) ** 2


class Disk:
    __slots__ = ("i", "r", "c", "x", "y", "u", "v", "yaw", "pitch", "vy", "vp")

    def __init__(self, i):
        self.i = i
        self.r, self.c = divmod(i, COLS)
        self.x = -W / 2 + PX * (self.c + 0.5)
        self.y = BASE + PY * (self.r + 0.5)
        self.u = (self.c / (COLS - 1)) * 2 - 1
        self.v = (self.r / (ROWS - 1)) * 2 - 1
        self.yaw = self.pitch = self.vy = self.vp = 0.0


def fill_pose(disks, kind, A, base=None):
    out = [[0.0, 0.0] for _ in range(NC)]
    for d in disks:
        i = d.i
        if kind == "wave":
            out[i] = [A * math.sin(d.u * math.pi), A * 0.35 * math.cos(d.u * math.pi)]
        elif kind == "wave2":
            out[i] = [-A * math.sin(d.u * math.pi), -A * 0.35 * math.cos(d.u * math.pi)]
        elif kind == "rings":
            m = math.hypot(d.u, d.v) or 1
            k = A / max(m, 0.4) * min(m, 1)
            out[i] = [d.u * k, d.v * k]
        elif kind == "checker":
            out[i] = [0.0, A if (d.r + d.c) % 2 else -A]
    return out


def date_range():
    """(first, last) datetime.date the wall may show: today .. RANGE_END (just today once that has passed)."""
    today = datetime.date.today()
    end = datetime.date(today.year, *RANGE_END)
    return today, max(today, end)


def clamp_date(m, d):
    first, last = date_range()
    try:
        t = datetime.date(first.year, int(m), int(d))
    except ValueError:
        t = first
    t = min(max(t, first), last)
    return t.month, t.day


class Engine:
    def __init__(self):
        self.lock = threading.Lock()
        self.disks = [Disk(i) for i in range(NC)]
        today = datetime.date.today()
        self.S = {"mode": "sun", "sunTime": 9.5, "play": "live", "sunSpeed": 7.0,
                  "year": SUN_YEAR, "month": today.month, "day": min(today.day, days_in(SUN_YEAR, today.month)),
                  "windSpeed": 8, "windDir": 240, "rainRate": 18, "rainSlant": 12, "heatTemp": 32,
                  "limLR": LIM_LR, "limUD": LIM_UD}
        self.aim = SunAim()
        self.year_acc = 0.0
        self.ver = 1                      # bumps whenever settings change
        self.clock = 0.0
        self.ripples = []                 # dicts x, y, t0, str
        self.hot = [[0.0, 0.0], [0.0, 0.0]]
        # compose
        ex = [("wave", 35, 2.5), ("wave2", 35, 2.5), ("rings", 30, 3.0), ("checker", 25, 2.0)]
        self.keys = [{"cells": fill_pose(self.disks, k, a), "dur": dur} for k, a, dur in ex]
        self.pose = [list(p) for p in self.keys[0]["cells"]]
        self.live = self.pose
        self.playing = False
        self.playT = 0.0
        self.cur = 0
        self.hold = False                 # True = everything parked flat (maintenance)
        # mode changes: at most one every MODE_LOCK s. The old movement is dropped: all disks ease from
        # their current pose to flat (90) over MODE_PARK s, then the new movement fades in over MODE_BLEND s
        self.mode_at = -1e9               # time.monotonic() of the last accepted mode change
        self.trans = 1e9                  # s since the last mode change (engine clock)
        self.park_from = None             # [(yaw, pitch)] per disk when the change came

    # ---------------- inputs ----------------
    def lock_left(self):
        """Seconds until the next mode change is allowed (0 = free)."""
        return max(0.0, MODE_LOCK - (time.monotonic() - self.mode_at))

    def set_settings(self, d):
        """Returns None when applied, or the seconds left when a mode change was refused (too soon)."""
        with self.lock:
            if d.get("mode") in MODES and d["mode"] != self.S["mode"]:
                left = self.lock_left()
                if left > 0:
                    return left           # too fast: ignore the whole tap
            for k in SETTING_KEYS:
                if k in d:
                    v = d[k]
                    if k == "mode":
                        if v in MODES and v != self.S[k]:
                            self.mode_at = time.monotonic()
                            self.trans = 0.0
                            self.park_from = [(d.yaw, d.pitch) for d in self.disks]
                            self.ripples = []         # forget the old movement
                            self.S[k] = v
                    elif k == "play":
                        if v == "day":
                            v = "live"              # old name
                        if v in PLAYS:
                            if v == "live" and self.S[k] != "live":
                                t = datetime.date.today()
                                self.S["month"], self.S["day"] = t.month, t.day
                            self.S[k] = v
                    elif k == "sunPlay":            # old API: true/false
                        self.S["play"] = "live" if v else "off"
                    elif k == "year":
                        pass                        # fixed: the UI loops one year
                    elif k in ("month", "day"):
                        self.S[k] = int(v)
                    else:
                        self.S[k] = float(v)
            if self.S["play"] == "live":
                t = datetime.date.today()
                self.S["month"], self.S["day"] = t.month, t.day
            else:
                self.S["month"], self.S["day"] = clamp_date(self.S["month"], self.S["day"])
            self.ver += 1
            return None

    def set_limits(self, lr, ud):
        with self.lock:
            self.S["limLR"] = clamp(float(lr), 2.0, 60.0)
            self.S["limUD"] = clamp(float(ud), 2.0, 60.0)
            self.ver += 1
            return self.S["limLR"], self.S["limUD"]

    def add_ripple(self, x, y, s=1.0):
        with self.lock:
            self.ripples.append({"x": float(x), "y": float(y), "t0": self.clock, "str": float(s)})
            del self.ripples[:-48]

    def set_compose(self, d):
        with self.lock:
            # cells are [yaw deg, pitch deg] (the UI may add a 3rd value, spin, which the wall ignores)
            if "pose" in d and len(d["pose"]) == NC:
                self.pose = [[float(p[0]), float(p[1])] for p in d["pose"]]
            if "keys" in d:
                self.keys = [{"cells": [[float(p[0]), float(p[1])] for p in k["cells"]],
                              "dur": max(0.2, float(k.get("dur", 2.4)))} for k in d["keys"] if len(k["cells"]) == NC]
            if "playing" in d:
                pl = bool(d["playing"]) and bool(self.keys)
                if pl and not self.playing:
                    self.playT, self.cur = 0.0, 0
                self.playing = pl
            self.ver += 1

    # ---------------- motion ----------------
    def target(self, d, t, m=None):
        S = self.S
        m = m or S["mode"]
        yaw = pitch = 0.0
        if m == "sun":
            lag = (d.u + 1) * 0.55 + (d.v + 1) * 0.15
            h = S["sunTime"] - lag
            x, y, z = self.aim(S["year"], S["month"], S["day"], h)
            yaw = math.atan2(x, z + 0.55)        # left/right: the real sun bearing (east -> west)
            pitch = -math.radians(S["limUD"]) * self.aim.lift(h)   # up/down: smooth day arc, flat at night
        elif m == "wind":
            b = S["windDir"] * math.pi / 180
            along, perp = -math.sin(b), math.cos(b)
            sp = S["windSpeed"] / 25
            gust = 0.6 + 0.4 * math.sin(t * 0.7 + d.x * 0.12) * math.sin(t * 1.31 + 0.4)
            amp = (0.06 + sp * 0.95) * gust
            sgn = math.copysign(1, along) if along else 1
            ph = (d.x * sgn * 0.55 + d.y * 0.12) - t * (1 + sp * 4)
            yaw = amp * math.sin(ph) * (0.35 + 0.65 * abs(along))
            pitch = amp * 0.55 * math.sin(ph * 0.7 + 1.3) + perp * sp * 0.35 * gust
        elif m == "rain":
            k = S["rainRate"] / 50
            pitch = 0.18 + k * 0.45 + 0.04 * math.sin(t * 2 + d.x)
            yaw = (S["rainSlant"] / 40) * 0.35 + 0.03 * math.sin(t * 1.4 + d.y * 0.8)
        elif m == "heat":
            hf = S["heatTemp"] / 45
            T = lerp(10, 3.6, hf)
            br = math.sin(t * 2 * math.pi / T)
            local = sum(math.exp(-((d.x - hx) ** 2 + (d.y - hy) ** 2) / 10) for hx, hy in self.hot)
            local = min(local, 1.2)
            amp = 0.08 + 0.55 * hf * (0.45 + local)
            yaw = br * amp * d.u
            pitch = -br * amp * 0.45 * d.v - local * hf * 0.35
        elif m == "compose":
            p = self.live[d.i]
            yaw = p[0] * math.pi / 180
            pitch = -p[1] * math.pi / 180
        else:
            yaw = 0.14 * math.sin(t * 0.8 + d.u * 1.6)
            pitch = 0.09 * math.sin(t * 0.6 + d.v * 2.1)
        rh = 0.4 if m == "compose" else 1
        yaw += rh * 0.035 * math.sin(t * 0.5 + d.u * 2 + d.v)
        if m != "sun":   # sun = straight sweep
            pitch += rh * 0.025 * math.sin(t * 0.43 + d.v * 2.4)
        for rp in self.ripples:
            age = t - rp["t0"]
            if age > 4.5:
                continue
            dx, dy = d.x - rp["x"], d.y - rp["y"]
            dd = math.hypot(dx, dy)
            ring = math.exp(-((dd - age * 7.5) ** 2) / 2.6) * rp["str"] * (1 - age / 4.5)
            yaw += ring * 0.95 * dx / (dd + 0.6)
            pitch -= ring * 0.95 * dy / (dd + 0.6)
        ry, rp = MODE_REACH.get(m, (40, 35))
        if m == "sun":   # up/down is already shaped to the limit
            lp = math.radians(S["limUD"])
            return soft_limit(yaw, ry, S["limLR"]), clamp(pitch, -lp, lp)
        return soft_limit(yaw, ry, S["limLR"]), soft_limit(pitch, rp, S["limUD"])

    def _update_compose(self, dt):
        if not self.playing or not self.keys:
            self.live = self.pose
            return
        self.playT += dt
        total = sum(k["dur"] for k in self.keys)
        tau, i = self.playT % total, 0
        while tau > self.keys[i]["dur"] and i < len(self.keys) - 1:
            tau -= self.keys[i]["dur"]
            i += 1
        a, b = self.keys[i], self.keys[(i + 1) % len(self.keys)]
        x = clamp((tau / a["dur"] - 0.2) / 0.8, 0, 1)
        e = x * x * (3 - 2 * x)
        self.live = [[lerp(a["cells"][j][0], b["cells"][j][0], e),
                      lerp(a["cells"][j][1], b["cells"][j][1], e)] for j in range(NC)]
        self.cur = i

    def _step_date(self, n):
        """Next day inside today .. RANGE_END; after the last day it starts again at today."""
        S = self.S
        first, last = date_range()
        try:
            t = datetime.date(first.year, S["month"], S["day"]) + datetime.timedelta(days=n)
        except ValueError:
            t = first
        if t > last or t < first:
            t = first
        S["month"], S["day"] = t.month, t.day

    def step(self, dt):
        with self.lock:
            self.clock += dt
            t = self.clock
            S = self.S
            if S["mode"] == "sun" and S["play"] in ("live", "year"):
                S["sunTime"] += dt * 0.55 * S.get("sunSpeed", 1.0)
                if S["sunTime"] >= 24:                # one sun day done
                    S["sunTime"] -= 24
                    if S["play"] == "live":           # live: today's sun again (the real date, so it follows midnight)
                        td = datetime.date.today()
                        S["month"], S["day"] = td.month, td.day
                    else:                             # year: next day, after RANGE_END back to today
                        self._step_date(1)
                    self.ver += 1
            self._update_compose(dt)
            self.hot[0] = [math.sin(t * 0.17) * W * 0.36, CY + math.sin(t * 0.23 + 1) * H * 0.32]
            self.hot[1] = [math.cos(t * 0.13 + 2) * W * 0.4, CY + math.cos(t * 0.19) * H * 0.3]
            self.ripples = [r for r in self.ripples if t - r["t0"] <= 4.5]
            # rain drops hitting disks: random kicks, like the HTML's particle hits
            hit_rate = S["rainRate"] * 0.3 * dt if S["mode"] == "rain" else 0.0
            kS, cS = 13.0, 5.2
            ly, lp = math.radians(S["limLR"]), math.radians(S["limUD"])
            self.trans += dt
            parking = self.park_from is not None and self.trans < MODE_PARK
            if parking:
                hit_rate = 0.0
                a = self.trans / MODE_PARK
                ep = a * a * (3 - 2 * a)          # smooth start and end
            elif self.trans < MODE_PARK + MODE_BLEND:
                a = (self.trans - MODE_PARK) / MODE_BLEND
                ef = a * a * (3 - 2 * a)
            else:
                ef = 1.0
            for d in self.disks:
                if self.hold:
                    ty = tp = 0.0
                elif parking:                     # current pose -> flat (90)
                    oy, op = self.park_from[d.i]
                    ty, tp = lerp(oy, 0.0, ep), lerp(op, 0.0, ep)
                else:
                    ty, tp = self.target(d, t)
                    if ef < 1:                    # flat -> new movement
                        ty, tp = ty * ef, tp * ef
                if hit_rate and random.random() < hit_rate:
                    d.vp += 2.2 + random.random() * 1.5
                    d.vy += (random.random() - 0.5) * 1.6
                d.vy += (kS * (ty - d.yaw) - cS * d.vy) * dt
                d.vp += (kS * (tp - d.pitch) - cS * d.vp) * dt
                d.yaw = clamp(d.yaw + d.vy * dt, -ly, ly)
                d.pitch = clamp(d.pitch + d.vp * dt, -lp, lp)

    # ---------------- outputs ----------------
    def poses(self):
        """[(yaw, pitch)] in radians, HTML disk order."""
        with self.lock:
            return [(d.yaw, d.pitch) for d in self.disks]

    def state(self):
        with self.lock:
            return {
                "ver": self.ver,
                "S": dict(self.S),
                "compose": {"playing": self.playing, "cur": self.cur},
                "hold": self.hold,
                "lockLeft": round(self.lock_left(), 1),   # s until the next mode change is allowed
                "poses": [[round(d.yaw, 3), round(d.pitch, 3)] for d in self.disks],
            }


def run_forever(engine, hz=50, on_tick=None):
    """Advance the engine at a fixed rate; on_tick(engine) is called every tick."""
    dt = 1.0 / hz
    nxt = time.monotonic()
    while True:
        engine.step(dt)
        if on_tick:
            on_tick(engine)
        nxt += dt
        delay = nxt - time.monotonic()
        if delay > 0:
            time.sleep(delay)
        else:
            nxt = time.monotonic()      # fell behind (slow Pi): don't try to catch up
