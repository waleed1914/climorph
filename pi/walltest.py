"""Full wall test before installation. Runs against the Pi controller and reports problems.

  python pi/walltest.py                     all modes, 60 s each, normal + strong settings
  python pi/walltest.py --secs 20           shorter
  python pi/walltest.py --sweep             also sweeps every node one by one (16 s each)
  python pi/walltest.py --expect 60         number of nodes that must be online (default 60)

Watch the wall while it runs. Press Ctrl+C at any time: the wall is put on HOLD (flat).
"""
import argparse
import json
import re
import sys
import time
import urllib.request as u

import climorph_env as env

A = None


def get(path):
    return json.loads(u.urlopen(f"http://{A.host}{path}", timeout=5).read())


def post(path, body):
    req = u.Request(f"http://{A.host}{path}", json.dumps(body).encode(), {"Content-Type": "application/json"})
    try:
        return json.loads(u.urlopen(req, timeout=5).read())
    except u.HTTPError as e:
        if e.code != 409:                  # 409 = mode lock (one mode change per 5 s): wait, then retry
            raise
        time.sleep(json.loads(e.read()).get("locked", 1) + 0.3)
        return post(path, body)


def link_counts(st):
    m = dict(re.findall(r"(\w+)=(\d+)", st["link"].get("reply") or ""))
    return int(m.get("bad", 0)), int(m.get("fail", 0))


def alive(st):
    return {int(k): v for k, v in (st["link"].get("alive") or {}).items()}


problems = []


def check(label, expect):
    st = get("/api/state")
    al = alive(st)
    missing = [i for i in range(1, expect + 1) if i not in al]
    notm = [i for i, s in al.items() if s != "m"]
    bad, fail = link_counts(st)
    print(f"  [{label}] online {len(al)}/{expect}  missing {missing or '-'}  not following {notm or '-'}  bad={bad} fail={fail}")
    if not st["link"]["ok"]:
        problems.append(f"{label}: master not answering")
    if missing:
        problems.append(f"{label}: missing nodes {missing}")
    if notm:
        problems.append(f"{label}: nodes not following the master {notm}")
    return st


def phase(label, settings, secs, ripple=False):
    print(f"\n== {label}  ({secs} s) -- watch the wall")
    post("/api/settings", settings)
    t0 = time.time()
    k = 0
    while time.time() - t0 < secs:
        if ripple and k % 3 == 0:
            post("/api/ripple", {"x": -7.5 + (k * 1.3) % 15, "y": 6.0, "str": 1.0})
        time.sleep(1)
        k += 1
    check(label, A.expect)


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--host", default=env.api_host())
    ap.add_argument("--secs", type=int, default=60)
    ap.add_argument("--expect", type=int, default=60)
    ap.add_argument("--sweep", action="store_true")
    A = ap.parse_args()

    st = get("/api/state")
    S = st["S"]
    print(f"controller OK, master {st['link']['port']}, limits L/R {S.get('limLR')} U/D {S.get('limUD')}")
    bad0, fail0 = link_counts(st)
    try:
        print("\n== HOLD flat 10 s: every disk must sit flat and still")
        post("/api/hold", {"on": True})
        time.sleep(10)
        check("hold", A.expect)
        post("/api/hold", {"on": False})

        if A.sweep:
            print("\n== one by one: each node sweeps up/down then left/right (16 s each)")
            for i in range(1, A.expect + 1):
                print(f"  node {i} ...", flush=True)
                post("/api/node", {"id": i, "cmd": "sweep"})
                time.sleep(16.5)

        s = A.secs
        phase("sun, live (today, looped)", {"mode": "sun", "play": "live"}, s)
        phase("sun, play year (today .. Dec 6)", {"mode": "sun", "play": "year"}, s)
        phase("wind normal", {"mode": "wind", "windSpeed": 8, "windDir": 240}, s)
        phase("wind STRONG", {"mode": "wind", "windSpeed": 25, "windDir": 90}, s)
        phase("rain normal", {"mode": "rain", "rainRate": 18, "rainSlant": 12}, s)
        phase("rain HEAVY", {"mode": "rain", "rainRate": 50, "rainSlant": -40}, s)
        phase("heat normal", {"mode": "heat", "heatTemp": 32}, s)
        phase("heat MAX", {"mode": "heat", "heatTemp": 45}, s)
        phase("visitor + ripples", {"mode": "audience"}, s, ripple=True)
        phase("compose (built-in patterns)", {"mode": "compose"}, s)
        post("/api/compose", {"playing": True})
        time.sleep(s)
        check("compose playing", A.expect)
    except KeyboardInterrupt:
        print("\nstopped -> HOLD")
        post("/api/hold", {"on": True})
        sys.exit(1)

    post("/api/compose", {"playing": False})
    post("/api/settings", {"mode": "sun", "play": "live"})
    bad, fail = link_counts(get("/api/state"))
    print(f"\nradio: {bad - bad0} bad frames, {fail - fail0} send failures during the test")
    print("\nRESULT:", "PASS" if not problems else "PROBLEMS")
    for p in dict.fromkeys(problems):
        print("  -", p)
    print("Also check by eye: no disk touching a neighbour, no servo buzzing at the ends, no board resetting.")


if __name__ == "__main__":
    main()
