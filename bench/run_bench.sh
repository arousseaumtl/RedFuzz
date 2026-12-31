#!/bin/sh
# Runs the Blood and Python benchmarks on identical LCG corpora (seed 42) and
# records both outputs in bench/results.txt.
set -e
cd "$(dirname "$0")/.."
export PATH="$HOME/.blood/bin:$PATH"
{
    echo "## Blood (blood bench bench/bench.blood, -O3)"
    echo
    blood bench bench/bench.blood
    echo
    echo "## Python (fuzzywuzzy, median of 3)"
    echo
    python3 bench/bench.py
} | tee bench/results.txt
