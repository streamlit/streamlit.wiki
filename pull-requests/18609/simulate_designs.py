"""Randomized model of the rerun/cache protocol. Compares cache eviction designs.

Models: one-way latency, full and fragment requests, coalescing (newest hashes win), fast reruns
(full request replaces the runner and its later events are dropped), st.rerun() follow-ups that reuse
the run's hashes, and server-initiated runs (source change) that send no hashes.
Every run also emits one never-repeated message (live data), so peak cache size shows leaks.
Usage: uv run python work-tmp/bug-17265/simulate_designs.py
"""

import heapq
import random
from itertools import count

MAX_AGE = 2


class Client:
    def __init__(self, design):
        self.design, self.cache, self.runs = design, {}, 0  # key -> [run_count, last_advertised, expired_at]
        self.latest, self.seen_session, self.peak, self.finishes = 0, False, 0, 0

    def request(self):
        self.latest += 1
        self.seen_session = False
        adv = [k for k, e in self.cache.items() if self.design not in ("two_phase", "grace") or e[2] is None]
        for k in adv:
            self.cache[k][1] = self.latest
        return self.latest, frozenset(adv)

    def recv(self, msg):
        kind = msg[0]
        if kind == "new":
            self.seen_session = True
        elif kind == "full":
            e = self.cache.setdefault(msg[1], [0, 0, None])
            e[0], e[2] = self.runs, None
        elif kind == "ref":
            if msg[1] not in self.cache:
                return False
            e = self.cache[msg[1]]
            e[0], e[2] = self.runs, None
        elif kind == "fin":
            self.finish(msg[1])
        self.peak = max(self.peak, len(self.cache))
        return True

    def finish(self, answered):
        d = self.design
        if d == "current" and not self.seen_session:
            return
        if d == "exact_latest" and answered != self.latest:
            return
        self.runs += 1
        for k, e in list(self.cache.items()):
            if self.runs - e[0] > MAX_AGE:
                if d in ("current", "exact_latest"):
                    del self.cache[k]
                    continue
                if e[2] is None:
                    e[2] = self.runs
                if d == "two_phase" and e[1] <= answered:
                    del self.cache[k]
                if d == "grace" and self.runs - e[2] >= 5:
                    del self.cache[k]


def simulate(design, seed, *, fast=True, interval=None, run_time=None, latency=None, steps=400):
    r = random.Random(seed)
    lat = latency if latency is not None else r.choice([0.01, 0.15, 0.5])
    itv = interval or r.choice([0.1, 0.3, 1.0])
    rt = run_time or r.choice([0.02, 0.2, 0.6])
    c, q, n = Client(design), [], count()
    push = lambda t, k, *a: heapq.heappush(q, (t, next(n), k, a))
    # Server state. runner token invalidates events of a replaced runner.
    st = {"runner": 0, "run": None, "pending": None, "received": 0}
    fresh = count(1000)

    def start(t, req):  # req = (id, hashes, fragment)
        st["run"], st["pending"] = req, None
        tok = st["runner"]
        push(t + lat, "c", ("new",))
        dur = rt * r.uniform(0.3, 1.7)
        for key in r.sample(range(8), 2) + [next(fresh)]:
            push(t + dur * r.random(), "emit", tok, req, key)
        push(t + dur, "end", tok, req, r.random() < 0.15)

    def server_request(t, req):
        if st["run"] is None:
            start(t, req)
        elif fast and not req[2]:
            st["runner"] += 1
            start(t, req)
        else:
            old = st["pending"]
            st["pending"] = req if old is None else (req[0] or old[0], req[1], req[2] and old[2])

    for i in range(steps):
        push(i * itv + r.uniform(0, itv * 0.3), "tick")
        if r.random() < 0.1:
            push(i * itv + r.uniform(0, itv), "file")
    while q:
        t, _, kind, a = heapq.heappop(q)
        if kind == "tick":
            rid, adv = c.request()
            push(t + lat, "s", (rid, adv, r.random() < 0.6))
        elif kind == "s":
            st["received"] = a[0][0]
            server_request(t, a[0])
        elif kind == "file":
            server_request(t, (st["received"], frozenset(), False))
        elif kind == "emit":
            tok, req, key = a
            if tok == st["runner"]:
                push(t + lat, "c", ("ref" if key in req[1] else "full", key))
        elif kind == "end":
            tok, req, rerun = a
            if tok != st["runner"]:
                continue
            if rerun:  # st.rerun(): reuses the hashes; an id already queued by a client request is kept
                old = st["pending"]
                push(t + lat, "c", ("early",))
                start(t, (max(req[0], old[0]) if old else req[0], req[1], False))
            else:
                push(t + lat, "c", ("fin", req[0]))
                st["run"] = None
                if st["pending"]:
                    start(t, st["pending"])
        elif kind == "c" and not c.recv(a[0]):
            return True, c.peak
    return False, c.peak


if __name__ == "__main__":
    N = 400
    for d in ("current", "exact_latest", "grace", "two_phase"):
        res = [simulate(d, s, fast=s % 4 != 0) for s in range(N)]
        ov = [simulate(d, s, interval=0.3, run_time=0.05, latency=0.4) for s in range(50)]
        no_miss = [p for m, p in ov if not m]
        print(f"{d:13} miss {sum(m for m, _ in res):3}/{N}  peak cache {max(p for _, p in res):4} | "
              f"RTT > interval: miss {sum(m for m, _ in ov):2}/50, peak {max(no_miss, default=0)}")
