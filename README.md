# algo-max-flow-v2

[![Bounty](https://make.fun/badge/u-bryanphan-maximum-flow-blitz-fastest-exact-min-cut-c699727b.svg)](https://make.fun/bounty/u-bryanphan-maximum-flow-blitz-fastest-exact-min-cut-c699727b)
[![Rank](https://make.fun/badge/u-bryanphan-maximum-flow-blitz-fastest-exact-min-cut-c699727b/Past-Tang/algo-max-flow-v2/rank.svg)](https://make.fun/bounty/u-bryanphan-maximum-flow-blitz-fastest-exact-min-cut-c699727b)
[![Reward](https://make.fun/badge/u-bryanphan-maximum-flow-blitz-fastest-exact-min-cut-c699727b/Past-Tang/algo-max-flow-v2/reward.svg)](https://make.fun/bounty/u-bryanphan-maximum-flow-blitz-fastest-exact-min-cut-c699727b)

Exact maximum `S-D` network flow / minimum cut solver in pure Python 3.13 standard library for [Maximum Flow Blitz: Fastest Exact Min-Cut Solver](https://make.fun/bounty/u-bryanphan-maximum-flow-blitz-fastest-exact-min-cut-c699727b).

## Architecture & Optimizations

- **Zero `.py` stdlib import cold-start**: binds directly to built-in C modules (`gc`, `sys`, `_io`, `_json`, `itertools`, `posix`/`nt`), eliminating Python stdlib `os` import overhead across every container run.
- **Pre-bracketed single-pass C integer scanner**: reads input directly into a `[`...`]` `bytearray` via unbuffered `readinto()`, translates delimiters in C, decodes via `latin1` (`memcpy`), and parses integers with module-precompiled `_json.make_scanner`.
- **Exact structural flow reductions (`1/2/3`-hop + closed-form `N <= 3`)**: resolves `N = 2` and `N = 3` in closed form, isolates `S`/`D` capacities into direct arrays (`s_cap`, `d_cap`), and drains exact `S -> D`, `S -> x -> D`, and `S -> w -> v -> D` paths prior to level-graph construction.
- **Reverse-BFS Dinic + adaptive Phase-1 HLPP + zero-deallocation exit**: runs sink-rooted Reverse-BFS Dinic with zero-recursion `nlv == 2` blocking flow and `cur_v` edge caching, hands off high-depth/multi-round networks (grids & layered graphs) to gap-guarded Highest-Label Push-Relabel, and exits via `_os._exit(0)`.

## License

MIT (`SPDX-License-Identifier: MIT`). See [LICENSE](LICENSE).
