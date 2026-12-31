# redfuzz — fuzzywuzzy for Blood

`pkg/fuzzy` in upstream Blood is an fzf-style *subsequence picker* (Smith–Waterman
scoring, `rank_lines`, `^`/`$`/`!` query terms). It does not do what Python's
`fuzzywuzzy` does: Levenshtein distance, `SequenceMatcher` similarity, partial
matches, and token-set scoring. `redfuzz` fills that gap with plain functions,
scores `0..=100`, no state, no capabilities:

```blood
redfuzz.ratio("hello", "hallo")                        // 80 (difflib, as in fuzzywuzzy)
redfuzz.partial_ratio("hello", "hello world")          // 100
redfuzz.token_sort_ratio("hello world", "world hello") // 100
redfuzz.token_set_ratio("hello world", "world hello")  // 100
redfuzz.levenshtein("kitten", "sitting")               // 3
let hits = redfuzz.extract("nathan", ["nathaniel", "nathan", "nate"], 2, 0)
redfuzz.extract_one("nathan", ["nathaniel", "nathan", "nate"])  // Some({ index: 1, score: 100 })
```

## Usage

Add the dep to your `package.blood` (or `workspace.blood`), then `blood pkg lock`:

```blood
deps: [
    Dep { name: "redfuzz" },
]
```

`redfuzz` needs no capabilities or grants. Then call the free functions — no
imports, no state:

```blood
// Score two strings (0..=100, difflib semantics).
let s: u64 = redfuzz.ratio("hello", "hallo")          // 80
let d: u64 = redfuzz.levenshtein("kitten", "sitting") // 3
let p: u64 = redfuzz.partial_ratio("hello", "hello world") // 100

// Word order / duplicates do not matter for the token scorers.
redfuzz.token_sort_ratio("hello world", "world hello") // 100
redfuzz.token_set_ratio("hello world", "world hello")  // 100
```

Rank a list of candidates against a query (`process.extract`):

```blood
let choices: Vec<str> = ["nathaniel", "nathan", "nate", "sarah"]
let hits: Vec<redfuzz.Scored> = redfuzz.extract("nathan", choices, 2u64, 0u64)
for h in hits {
    // h.index: position in `choices`, h.score: 0..=100, best first.
    std.sys.Stdio.write_out("${choices[h.index]}: ${h.score}\n") ?? ()
}
// Single best, or a custom scorer:
let best: Option<redfuzz.Scored> = redfuzz.extract_one("nathan", choices)
let by_set: Option<redfuzz.Scored> = redfuzz.extract_one_scored("nathan", choices, { a, b => redfuzz.token_set_ratio(a, b) })
```

`limit: 0` means all candidates; `score_cutoff` drops weaker hits; ties keep
input order. In a handler, just call `redfuzz.ratio(...)` directly — it declares
no `needs`, so it works inside any `service`/`layer`.

## Images

The same idea, for encoded images (PNG, JPEG, GIF, WebP, BMP, QOI, PPM —
anything `image.decode` reads), via the classic **difference hash** (dHash)
and **average hash** (aHash):

```blood
let s: u64 = redfuzz.image_ratio(png_a, png_b)?      // 0..=100, dHash Hamming
let d: u64 = redfuzz.image_distance(png_a, png_b)?   // 0..=64 differing bits
let h: u64 = redfuzz.dhash(png_a)?                   // 64-bit hash
let hits: Vec<redfuzz.Scored> = redfuzz.image_extract(query_png, candidates, 5u64, 0u64)?
```

`dhash` downsamples to a 9×8 luminance grid and records whether each pixel is
brighter than its right neighbour — robust to global brightness shifts and
mild blur, not rotation. `ahash` thresholds an 8×8 grid at its mean.
`image_ratio` is `100 * (64 - hamming) / 64`. `image_extract` decodes the
query once and ranks by `dhash`; `image_extract_one` returns the single best.
Decode failures fail with `image.Error`. `redfuzz.ppm_gray(w, h, shade)`
builds hand-made P6 fixtures (used by the tests).

**pHash** (`redfuzz.phash`, `phash_ratio`, `phash_distance`) is the DCT
variant: downsample to 32×32 luminance, separable DCT-II, keep the top-left
8×8 low-frequency coefficients, threshold at their median. It survives blur,
sharpening, and compression better than `dhash`, at the cost of a 32×32
transform per image.

**`image_auto`** runs all three (each image decoded once), returns an
`ImageAuto { dhash, ahash, phash, score, method }` where `score` is the
maximum and `method` the winner (`DHash` > `AHash` > `Phash` on ties).
`image_auto_ratio` returns just the winning score. Use it when you don't know
which hash suits the pair; use the single-hash functions when you do.

## Alternatives

- [`pkg/fuzzy`](https://github.com/anomalyco/blood/tree/main/blood/pkg/fuzzy)
  (upstream) — Smith–Waterman subsequence matching for pickers: `rank_lines`,
  anchors, query terms. Different problem from `redfuzz`'s ratios; use it when
  you need highlight positions and `fzf`-style ranking.
- Python's [`fuzzywuzzy`](https://github.com/seatgeek/thefuzz) — the original
  `ratio` / `partial_ratio` / `token_sort_ratio` / `token_set_ratio` /
  `extract` semantics, and the oracle these scores are tested against.
- `imagehash` (Python) — dHash / aHash / pHash reference implementations; the
  hashes here follow the same definitions (9×8, 8×8, 32×32 DCT → 8×8).

## Run

```sh
export PATH="$HOME/.blood/bin:$PATH"   # after: curl -fsSL https://blood-lang.org/install.sh | sh
blood test                             # 27 tests, no socket, no deps
blood check && blood lint && blood build -o ./redfuzz
./redfuzz                              # demo
sh bench/run_bench.sh                  # Blood + Python benchmarks -> bench/results.txt
```

Verified on Blood `0.0.26` (Linux x86_64): `blood test` 27/27, `blood check`,
`blood lint` (0 findings), `blood build`, and `blood test --fuzz 500` (7 property
tests × 500 cases, all passing).

## Benchmarks

Identical LCG corpora (seed 42) in `bench/bench.blood` and `bench/bench.py`;
Blood numbers are `blood bench` medians (-O3), Python numbers are medians of 3
`timeit` runs. Full output: [`bench/results.txt`](bench/results.txt).

| Workload | redfuzz (Blood) | fuzzywuzzy (Python) | Speedup |
|---|---|---|---|
| `ratio` — short (5 chars) | 379 ns | 1,734 ns | 4.6× |
| `ratio` — medium (100 chars, 10% mutated) | 4,574 ns | 2,157 ns | 0.5× (2.1× slower) |
| `ratio` — repeated (`a`×1000 vs `a`×999+`b`) | 5,161 ns | 1,822 ns | 0.4× (2.8× slower) |
| `partial_ratio` — 10 in 200 | 656 ns | 10,854 ns | 17× |
| `token_set_ratio` — 9-token sentences | 4,954 ns | 16,170 ns | 3.3× |
| `extract` — 1,000 choices | 501 µs | 25,619 µs | 51× |

Honest note: Python's `difflib` still wins the two `ratio` cases. Its
`find_longest_match` uses a `j2len` DP (O(1) per candidate pair instead of
re-extending forward). redfuzz implements it too — measured sparse-`Map`
(29 µs), dense-`Vec` (19 µs), and two-generation `vals`/`stamps` (6.7 µs)
variants against forward extension (4.4 µs); the row transfer dominates in
Blood, so forward extension stays, with the `j2len` experiment kept in the
code comments. Everything else is 3–53× faster, dominated by Python
function-call overhead (`extract` scores 1,000 candidates through three
Python layers per call).

## Optimizations

- **ASCII fast path** — both strings ASCII ⇒ operate on `[u8]` directly, no
  `Vec<u32>` char materialization. Non-ASCII falls back to Unicode scalars.
- **Bucket `b2j` index** — ASCII matching indexes `b` in 128 byte buckets
  (no hashing, no clones) instead of a generic `Map<T, Vec<u64>>`; the generic
  path remains for Unicode. This was the single biggest win (partial: 6.1 µs → 1.5 µs).
- **Autojunk** — difflib's popular-character heuristic: when `len(b) >= 200`,
  elements occurring more than `len(b)/100 + 1` times are dropped from the
  index, and the best match is extended left/right over them afterwards.
  This keeps repeated-character inputs linear instead of quadratic
  (partial: 1.5 µs → 658 ns on a 200-char haystack).
- **Stack-based matching** — recursive longest-match decomposition as an
  explicit stack, no recursion depth limit; two-row Levenshtein DP.
- **`tokenize` writes UTF-8 directly** into one reusable `Bytes` buffer
  instead of `std.text.show` per scalar.
- **`extract`** scores once into a `Vec<u64>`, then picks the best remaining
  in `O(n · limit)` without sorting the whole result set.

## Testing

27 tests: 20 unit tests (12 string + 8 image) + 7 `std.Tape` property tests.

**Exact scores** — pin fuzzywuzzy values (`hello`/`hallo` = 80,
`kitten`/`sitting` = 62, `abcd`/`XXXbcdeEEE` partial = 75, token examples = 86,
`aaba`/`baaa` = 75 one way and 50 the other — `SequenceMatcher` is asymmetric).

**Edge / security battery** — the inputs most likely to trap or lie:

- Empty and single-char strings for every scorer (incl. `token_set_ratio`'s
  empty-input guard returning 0, as in fuzzywuzzy).
- `partial_ratio` windows clamped at the end of the longer string
  (`"abcde"` vs `"xxabcd"`, `"xbcde"` → 80).
- Unicode measured in scalars, not bytes: 2-byte (`é`), 3-byte (`Ω`), 4-byte
  (`😀`) — `levenshtein("é", "") == 1`, `ratio("café", "cafe") == 75`.
- `tokenize` under whitespace runs, tabs, newlines, unicode tokens.
- `extract` with `limit` above the choice count, `score_cutoff` of 101,
  duplicate choices, empty choice lists.
- Degenerate repeated inputs: 1,000 `a`s vs 999 `a`s + `b` (autojunk bait;
  99.9 rounds to 100), `"abababab"`, `"aaaaab"` vs `"aaaaac"`.
- Bounds audit: every index access is loop-bound — DP rows are `len+1`,
  the ASCII bucket index is guarded `< 128`, partial `end` is clamped to
  `long.len()`, and matching uses an explicit stack (no recursion).
- Images: decode is capped by `image.Caps.default()` (32M pixels), every hash
  works on fixed grids (9×8, 8×8, 32×32) with index arithmetic bounded by the
  grid size, and `phash`'s DCT is a fixed 32×32 separable transform.

**Properties** — random strings (ASCII and Unicode alphabets) assert bounds,
identity, `levenshtein` symmetry + triangle inequality, padded-copy
`partial_ratio` = 100, and `extract_one` being the true argmax of `ratio`.
Run deeper searches with `blood test --fuzz 500 -k 'fuzz:'` (VM, shrinking).
The search found four real issues during development: the empty-string
padded-copy case, the false `partial_ratio ≥ ratio` assumption, the false
symmetry assumption, and the `token_set_ratio` empty-input guard.

## API

| Function | Python equivalent | Notes |
|---|---|---|
| `levenshtein(a, b) -> u64` | `Levenshtein.distance` | Edit distance over Unicode scalar values, two-row DP |
| `ratio(a, b) -> u64` | `fuzz.ratio` | `2 * matched / (len(a)+len(b))` via recursive longest-matching blocks, rounded; `100` for equal, `0` if one empty |
| `partial_ratio(a, b) -> u64` | `fuzz.partial_ratio` | Best `ratio` of the shorter string against equal-length windows of the longer, aligned on a matching block |
| `token_sort_ratio(a, b) -> u64` | `fuzz.token_sort_ratio` | Whitespace tokens sorted, then `ratio`; duplicates kept, case preserved |
| `token_set_ratio(a, b) -> u64` | `fuzz.token_set_ratio` | Max of `ratio` over intersection+remainder-a, intersection+remainder-b, intersection (sorted, de-duplicated) |
| `extract(query, choices, limit, score_cutoff) -> Vec<Scored>` | `process.extract` | Best first, ties keep input order; `limit: 0` = all; `Scored { index, score }` |
| `extract_one(query, choices) -> Option<Scored>` | `process.extractOne` | Single best `ratio` match |
| `extract_scored` / `extract_one_scored` | — | Same, with a custom `|str, str| -> u64` scorer (e.g. `token_set_ratio`) |
| `tokenize(s) -> Vec<str>` | — | Whitespace-split, no empty tokens |

## Differences from fuzzywuzzy

- **Unicode scalars, not bytes** — `levenshtein("café", "cafe") == 1`.
- **No `fuzz.WRatio`, `fuzz.QRatio`, `process.dedupe`, or `fuzz.partial_token_*`** —
  add `partial_token_sort_ratio` / `partial_token_set_ratio` on top of
  `partial_ratio` if needed; the other three are thin combinations of what is here.
- **No scorer objects** — free functions only, so handlers just call
  `redfuzz.ratio(...)`. `pkg/fuzzy` stays the right tool for interactive pickers
  (`rank_lines`, `Matcher`).

## Upstream PR plan

Land as `pkg/redfuzz/` (`redfuzz.blood`, `package.blood` with `caps: []`, this
README, tests in-file, `bench/` alongside). No `pkg/fuzzy` changes; cross-link
from both READMEs.

## License

[MIT](LICENSE) — use it, modify it, ship it. Keep the copyright notice and
credit `redfuzz` (https://github.com/arousseaumtl/RedFuzz) where the code
appears.

## Files

- `redfuzz.blood` — the library and its tests.
- `main.blood` — demo (`blood build -o ./redfuzz && ./redfuzz`).
- `package.blood` — `redfuzz` package, entry `redfuzz.main`, no deps.
- `bench/` — `bench.blood`, `bench.py`, `run_bench.sh`, `results.txt`.
