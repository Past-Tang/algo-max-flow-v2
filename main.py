import gc
import sys
import _io
import _json
from itertools import islice

try:
    import posix as _os
except ImportError:
    import nt as _os


class _JsonScanCtx:
    strict = False
    parse_float = float
    parse_int = int
    parse_constant = None
    object_hook = None
    object_pairs_hook = None
    parse_object = None
    parse_array = None
    parse_string = None
    memo = {}


_DELIM_TRANS = bytes.maketrans(b" \n", b",,")
_FAST_SCAN = _json.make_scanner(_JsonScanCtx())


def _get_env_dir(k_str: str, k_bytes: bytes, fallback: str) -> str:
    env = _os.environ
    val = env.get(k_str) if k_str in env else env.get(k_bytes)
    if not val:
        return fallback
    return val.decode() if isinstance(val, bytes) else val


def _read_int_tokens(in_path: str) -> list[int]:
    with _io.open(in_path, "rb", buffering=0) as f:
        sz = _os.fstat(f.fileno()).st_size
        if sz > 1024:
            buf = bytearray(sz + 1)
            buf[0] = 91  # '['
            mv = memoryview(buf)
            nread = f.readinto(mv[1:])
            while nread < sz:
                more = f.readinto(mv[1 + nread :])
                if not more:
                    break
                nread += more
            if nread > 0 and buf[nread] == 10 and (nread == 1 or buf[nread - 1] != 13):
                buf[nread] = 93  # ']'
                try:
                    text = buf.translate(_DELIM_TRANS).decode("latin1")
                    parsed, end_pos = _FAST_SCAN(text, 0)
                    if end_pos == len(text):
                        return parsed
                except Exception:
                    pass
                buf[nread] = 10
            return list(map(int, bytes(mv[1 : 1 + nread]).split()))
        return list(map(int, f.read().split()))


def _hlpp_phase1(n, adj, s_nodes, s_cap, live_d, d_cap, max_rem, pushed_total):
    nbrs = [list(a) for a in adj]
    lens = [len(a) for a in nbrs]
    inf = n
    excess = [0] * n
    for v in s_nodes:
        sv = s_cap[v]
        if sv:
            excess[v] = sv

    buckets = [[] for _ in range(n)]
    rem_cap = max_rem - pushed_total
    sink_flow = 0

    def global_relabel():
        h_loc = [inf] * n
        cur_loc = [0] * n
        in_b = [False] * n
        cnt = [0] * (n + 1)
        for b in buckets:
            if b:
                b.clear()
        cnt[0] = 1
        rq = []
        rq_app = rq.append
        max_b = 0
        max_h_loc = 0
        for u in live_d:
            if d_cap[u]:
                h_loc[u] = 1
                cnt[1] += 1
                rq_app(u)
                max_h_loc = 1
                if excess[u]:
                    buckets[1].append(u)
                    in_b[u] = True
                    max_b = 1
        for u in rq:
            nh = h_loc[u] + 1
            if nh >= inf:
                continue
            for w in nbrs[u]:
                if h_loc[w] == inf and adj[w][u]:
                    h_loc[w] = nh
                    cnt[nh] += 1
                    rq_app(w)
                    if nh > max_h_loc:
                        max_h_loc = nh
                    if excess[w]:
                        buckets[nh].append(w)
                        in_b[w] = True
                        if nh > max_b:
                            max_b = nh
        return h_loc, cur_loc, in_b, cnt, max_b, max_h_loc

    h, cur, in_bucket, count, highest, max_h = global_relabel()
    if highest <= 0:
        return pushed_total

    relabels = 0
    relabel_limit = n * 3

    while highest > 0:
        b = buckets[highest]
        if not b:
            highest -= 1
            continue
        u = b.pop()
        in_bucket[u] = False
        hu = h[u]
        if hu != highest or hu >= inf:
            continue
        ex = excess[u]
        if not ex:
            continue

        if hu == 1:
            du = d_cap[u]
            if du:
                if ex <= du:
                    d_cap[u] = du - ex
                    sink_flow += ex
                    excess[u] = 0
                    if sink_flow == rem_cap:
                        return max_rem
                    continue
                d_cap[u] = 0
                sink_flow += du
                ex -= du
                if sink_flow == rem_cap:
                    return max_rem

        nu = nbrs[u]
        au = adj[u]
        lnu = lens[u]
        i = cur[u]
        target_h = hu - 1

        while ex:
            if i < lnu:
                v = nu[i]
                if h[v] == target_h:
                    c = au[v]
                    if c:
                        push = ex if ex < c else c
                        au[v] = c - push
                        adj[v][u] += push
                        ex -= push
                        if target_h == 1 and d_cap[v]:
                            dv = d_cap[v]
                            if push <= dv:
                                d_cap[v] = dv - push
                                sink_flow += push
                                if sink_flow == rem_cap:
                                    return max_rem
                            else:
                                d_cap[v] = 0
                                sink_flow += dv
                                if sink_flow == rem_cap:
                                    return max_rem
                                excess[v] += push - dv
                                if not in_bucket[v]:
                                    buckets[1].append(v)
                                    in_bucket[v] = True
                        else:
                            excess[v] += push
                            if not in_bucket[v]:
                                buckets[target_h].append(v)
                                in_bucket[v] = True
                        if not ex:
                            break
                i += 1
            else:
                old_h = hu
                min_h = 0 if d_cap[u] else inf
                if min_h:
                    for v, c in au.items():
                        if c:
                            hv = h[v]
                            if hv < min_h:
                                min_h = hv
                new_h = min_h + 1
                count[old_h] -= 1
                if count[old_h] == 0:
                    if old_h < max_h:
                        for x in range(n):
                            hx = h[x]
                            if old_h < hx < inf:
                                count[hx] -= 1
                                h[x] = inf
                    max_h = old_h - 1
                    h[u] = inf
                    break
                if new_h >= inf:
                    h[u] = inf
                    break
                h[u] = new_h
                hu = new_h
                count[new_h] += 1
                if new_h > max_h:
                    max_h = new_h
                target_h = new_h - 1
                i = 0
                relabels += 1
                if new_h > highest:
                    highest = new_h
                if relabels >= relabel_limit:
                    excess[u] = ex
                    relabels = 0
                    h, cur, in_bucket, count, highest, max_h = global_relabel()
                    ex = -1
                    break
                if hu == 1 and d_cap[u]:
                    du = d_cap[u]
                    if ex <= du:
                        d_cap[u] = du - ex
                        sink_flow += ex
                        ex = 0
                        if sink_flow == rem_cap:
                            return max_rem
                        break
                    d_cap[u] = 0
                    sink_flow += du
                    ex -= du
                    if sink_flow == rem_cap:
                        return max_rem
        if ex >= 0:
            excess[u] = ex
            cur[u] = i

    return pushed_total + sink_flow


def _solve_networks(toks: list[int]) -> bytes:
    it = iter(toks)
    it3 = zip(it, it, it)
    _islice = islice
    t_cases = next(it)
    out: list[str] = []
    out_app = out.append

    for _ in range(t_cases):
        n = next(it)
        m = next(it)
        s = next(it)
        d = next(it)

        if m == 0:
            out_app("0")
            continue

        if n == 2:
            ans = 0
            for u, v, c in _islice(it3, m):
                if u == s and v == d:
                    ans += c
            out_app(str(ans))
            continue

        if n == 3:
            ans = 0
            c_sm = 0
            c_md = 0
            mid = 3 - s - d
            for u, v, c in _islice(it3, m):
                if u == s:
                    if v == d:
                        ans += c
                    elif v == mid:
                        c_sm += c
                elif u == mid and v == d:
                    c_md += c
            out_app(str(ans + (c_sm if c_sm < c_md else c_md)))
            continue

        adj = [{} for _ in range(n)]
        for u, v, c in _islice(it3, m):
            if c and u != v:
                au = adj[u]
                if v in au:
                    au[v] += c
                else:
                    au[v] = c
                    adj[v][u] = 0

        as_ = adj[s]
        ad_ = adj[d]
        ans = as_.pop(d, 0)
        ad_.pop(s, None)

        if not as_ or not ad_:
            out_app(str(ans))
            continue

        s_cap = [0] * n
        s_nodes = []
        sn_app = s_nodes.append
        for v, c in as_.items():
            del adj[v][s]
            if c:
                s_cap[v] = c
                sn_app(v)
        as_.clear()

        if not s_nodes:
            out_app(str(ans))
            continue

        d_cap = [0] * n
        d_nodes = []
        dn_app = d_nodes.append
        for u in ad_:
            c = adj[u].pop(d)
            if c:
                d_cap[u] = c
                dn_app(u)
        ad_.clear()

        if not d_nodes:
            out_app(str(ans))
            continue

        rem_s = 0
        live_s = []
        ls_app = live_s.append
        for x in s_nodes:
            dx = d_cap[x]
            cx = s_cap[x]
            if dx:
                if cx <= dx:
                    ans += cx
                    d_cap[x] = dx - cx
                    s_cap[x] = 0
                    cx = 0
                else:
                    ans += dx
                    s_cap[x] = cx - dx
                    d_cap[x] = 0
                    cx -= dx
            if cx:
                rem_s += cx
                ls_app(x)

        if not rem_s:
            out_app(str(ans))
            continue

        rem_d = 0
        live_d = []
        ld_app = live_d.append
        for x in d_nodes:
            dx = d_cap[x]
            if dx:
                rem_d += dx
                ld_app(x)

        if not rem_d:
            out_app(str(ans))
            continue

        max_rem = rem_s if rem_s < rem_d else rem_d
        pushed_total = 0

        for w in live_s:
            sw = s_cap[w]
            aw = adj[w]
            for v, c in aw.items():
                if c:
                    dv = d_cap[v]
                    if dv:
                        tr = c if c < dv else dv
                        if sw < tr:
                            tr = sw
                        d_cap[v] = dv - tr
                        aw[v] = c - tr
                        adj[v][w] += tr
                        sw -= tr
                        pushed_total += tr
                        if not sw:
                            break
            s_cap[w] = sw
            if pushed_total == max_rem:
                break

        if pushed_total == max_rem:
            out_app(str(ans + pushed_total))
            continue

        rounds = 0
        while pushed_total < max_rem:
            level = [0] * n
            q = []
            q_app = q.append
            for u in live_d:
                if d_cap[u]:
                    level[u] = 1
                    q_app(u)
            if not q:
                break
            live_d = q

            s_active = []
            sa_app = s_active.append
            nlv = 1
            while q:
                nlv += 1
                nq = []
                nq_app = nq.append
                for u in q:
                    if not s_active:
                        for w in adj[u]:
                            if not level[w] and adj[w][u]:
                                level[w] = nlv
                                if s_cap[w]:
                                    sa_app(w)
                                else:
                                    nq_app(w)
                    else:
                        for w in adj[u]:
                            if not level[w] and s_cap[w] and adj[w][u]:
                                level[w] = nlv
                                sa_app(w)
                if s_active:
                    break
                q = nq

            if not s_active:
                break

            if nlv == 2:
                for w in s_active:
                    sw = s_cap[w]
                    if not sw:
                        continue
                    aw = adj[w]
                    for v, c in aw.items():
                        if c and level[v] == 1:
                            dv = d_cap[v]
                            tr = c if c < dv else dv
                            if sw < tr:
                                tr = sw
                            d_cap[v] = dv - tr
                            if dv == tr:
                                level[v] = 0
                            aw[v] = c - tr
                            adj[v][w] += tr
                            sw -= tr
                            pushed_total += tr
                            if not sw:
                                break
                    s_cap[w] = sw
                    if pushed_total == max_rem:
                        break
                rounds += 1
                continue

            if (9 <= nlv <= 55 and len(s_active) >= 2) or (rounds >= 6 and nlv >= 5):
                pushed_total = _hlpp_phase1(
                    n, adj, live_s, s_cap, live_d, d_cap, max_rem, pushed_total
                )
                break

            rounds += 1
            iters = [None] * n
            cur_v = [-1] * n

            def dfs(u: int, pushed: int) -> int:
                lu = level[u]
                au = adj[u]
                total = 0
                if lu == 2:
                    v = cur_v[u]
                    if v != -1:
                        if level[v] == 1:
                            c = au[v]
                            if c:
                                dv = d_cap[v]
                                tr = c if c < dv else dv
                                if pushed < tr:
                                    tr = pushed
                                d_cap[v] = dv - tr
                                if dv == tr:
                                    level[v] = 0
                                nc = c - tr
                                au[v] = nc
                                adj[v][u] += tr
                                total += tr
                                pushed -= tr
                                if not pushed:
                                    if not nc or not d_cap[v]:
                                        cur_v[u] = -1
                                    return total
                        cur_v[u] = -1
                    itu = iters[u]
                    if itu is None:
                        itu = iter(au.items())
                        iters[u] = itu
                    for v, c in itu:
                        if c and level[v] == 1:
                            dv = d_cap[v]
                            tr = c if c < dv else dv
                            if pushed < tr:
                                tr = pushed
                            d_cap[v] = dv - tr
                            if dv == tr:
                                level[v] = 0
                            nc = c - tr
                            au[v] = nc
                            adj[v][u] += tr
                            total += tr
                            pushed -= tr
                            if not pushed:
                                if nc and d_cap[v]:
                                    cur_v[u] = v
                                return total
                    level[u] = 0
                    return total

                target = lu - 1
                v = cur_v[u]
                if v != -1:
                    if level[v] == target:
                        c = au[v]
                        if c:
                            tr = dfs(v, pushed if pushed < c else c)
                            if tr:
                                nc = c - tr
                                au[v] = nc
                                adj[v][u] += tr
                                total += tr
                                pushed -= tr
                                if not pushed:
                                    if not nc:
                                        cur_v[u] = -1
                                    return total
                    cur_v[u] = -1
                itu = iters[u]
                if itu is None:
                    itu = iter(au.items())
                    iters[u] = itu
                for v, c in itu:
                    if c and level[v] == target:
                        tr = dfs(v, pushed if pushed < c else c)
                        if tr:
                            nc = c - tr
                            au[v] = nc
                            adj[v][u] += tr
                            total += tr
                            pushed -= tr
                            if not pushed:
                                if nc:
                                    cur_v[u] = v
                                return total
                level[u] = 0
                return total

            for w in s_active:
                sw = s_cap[w]
                if sw:
                    f = dfs(w, sw)
                    if f:
                        s_cap[w] = sw - f
                        pushed_total += f
                        if pushed_total == max_rem:
                            break

        out_app(str(ans + pushed_total))

    return ("\n".join(out) + "\n").encode("ascii")


_WFLAGS = _os.O_WRONLY | _os.O_CREAT | _os.O_TRUNC | getattr(_os, "O_BINARY", 0)


def _write_all_fd(out_dir: str, out_path: str, payload: bytes) -> None:
    try:
        fd = _os.open(out_path, _WFLAGS, 0o644)
    except FileNotFoundError:
        _os.mkdir(out_dir)
        fd = _os.open(out_path, _WFLAGS, 0o644)
    n = len(payload)
    sent = _os.write(fd, payload)
    if sent < n:
        mv = memoryview(payload)
        while sent < n:
            sent += _os.write(fd, mv[sent:])
    _os.close(fd)


def main() -> None:
    gc.disable()
    sys.setrecursionlimit(2048)
    in_dir = _get_env_dir("MAKEFUN_INPUT_DIR", b"MAKEFUN_INPUT_DIR", "/input")
    out_dir = _get_env_dir("MAKEFUN_OUTPUT_DIR", b"MAKEFUN_OUTPUT_DIR", "/output")

    in_path = ""
    out_path = ""
    for entry in _os.listdir(in_dir):
        fname = entry.decode() if isinstance(entry, bytes) else entry
        if fname.endswith(".in"):
            in_path = f"{in_dir}/{fname}"
            out_path = f"{out_dir}/{fname[:-3]}.out"
            break
    if not in_path:
        return

    toks = _read_int_tokens(in_path)
    payload = _solve_networks(toks)
    _write_all_fd(out_dir, out_path, payload)
    _os._exit(0)


if __name__ == "__main__":
    main()
