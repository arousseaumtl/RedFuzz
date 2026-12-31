#!/usr/bin/env python3
"""Python counterpart of bench/bench.blood: same LCG corpora (seed 42), same workloads.
Reports median ns/op over 3 runs. Usage: python3 bench/bench.py"""
import statistics
import timeit

from fuzzywuzzy import fuzz, process


class Lcg:
    def __init__(self, state=42):
        self.state = state

    def next(self):
        self.state = (self.state * 6364136223846793005 + 1442695040888963407) & 0xFFFFFFFFFFFFFFFF
        return self.state >> 33

    def letter(self):
        return chr(97 + self.next() % 26)

    def string(self, n):
        return "".join(self.letter() for _ in range(n))

    def mutated(self, orig):
        out = []
        for ch in orig:
            out.append(self.letter() if self.next() % 10 == 0 else ch)
        return "".join(out)


def medium_pair():
    g = Lcg()
    a = g.string(100)
    return a, g.mutated(a)


def partial_pair():
    g = Lcg()
    hay = [g.letter() for _ in range(100)]
    query = g.string(10)
    hay.extend(query)
    hay.extend(g.letter() for _ in range(90))
    return query, "".join(hay)


def extract_corpus():
    g = Lcg()
    return [g.string(6 + g.next() % 7) for _ in range(1000)]


def measure(name, fn, repeats):
    times = []
    for _ in range(3):
        t = timeit.Timer(fn)
        times.append(t.timeit(number=repeats) / repeats * 1e9)
    print(f"{name:18s} {statistics.median(times):12.0f} ns/op")


def main():
    a, b = medium_pair()
    query, hay = partial_pair()
    choices = extract_corpus()
    measure("ratio_short", lambda: fuzz.ratio("hello", "hallo"), 20000)
    measure("ratio_medium", lambda: fuzz.ratio(a, b), 2000)
    measure("partial_10/200", lambda: fuzz.partial_ratio(query, hay), 2000)
    measure("token_set", lambda: fuzz.token_set_ratio(
        "the quick brown fox jumps over the lazy dog",
        "quick brown fox the lazy dog jumps over"), 2000)
    measure("ratio_repeated", lambda: fuzz.ratio("a" * 1000, "a" * 999 + "b"), 2000)
    measure("extract_1000", lambda: process.extract("sarah", choices, limit=5), 200)


if __name__ == "__main__":
    main()
