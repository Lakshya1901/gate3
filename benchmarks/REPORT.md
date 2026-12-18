# Synthetic allocation benchmark

1,000 synthetic nights · Local · Python 3.12.14 · OR-Tools 9.15.6755

Online policies saw one arrival at a time. Wave policies saw the same pending groups at each five-minute decision point. Shelter closures affected the same decisions. All policies used one eligibility check and straight-line distance.

| Policy | Placed | Unplaced | Families together | Travel m per person placed | Placed wait person-seconds | Unplaced wait person-seconds | p50 / p95 ms | Samples | Solver fallbacks | Violations |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: | ---: |
| nearest-online | 11708 | 19432 | 2784 | 395.32 | 0 | 9405300 | 0.0087 / 0.0367 | 15082 | 0 | 0 |
| online | 11833 | 19307 | 2742 | 402.26 | 0 | 9347880 | 0.0197 / 0.099 | 15082 | 0 | 0 |
| nearest | 11708 | 19432 | 2784 | 395.32 | 2273520 | 9405300 | 0.0388 / 0.1453 | 3893 | 0 | 0 |
| largest | 11858 | 19282 | 2808 | 397.22 | 2203020 | 9324600 | 0.0371 / 0.1429 | 3893 | 0 | 0 |
| batch | 12016 | 19124 | 2792 | 402.85 | 2235300 | 9095820 | 2.7304 / 9.6026 | 3889 | 0 | 0 |

- Gate 3 online vs nearest-first online by people placed: 182 wins, 769 ties, 49 losses.
- CP-SAT vs nearest-first wave by people placed: 281 wins, 683 ties, 36 losses.
- CP-SAT vs largest-first wave by people placed: 177 wins, 788 ties, 35 losses.

Results measure generated inputs under a simulation policy. Travel uses synthetic coordinates. Timings use one local runner and are not AWS endpoint timings. The JSON preserves each case, configuration, input hash and solver status.
