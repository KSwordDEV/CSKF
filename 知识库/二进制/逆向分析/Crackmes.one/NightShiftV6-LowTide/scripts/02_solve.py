"""Night Shift V6 · Low Tide 独立求解器，Python 3.9+，只使用标准库。

用法  python scripts/02_solve.py NightShiftV6.exe
按本题的 RVA 读取两段虚拟机的初始数据。只读文件，不启动 EXE。
指令编号从 0 开始。每条指令有两个并行槽，两个槽都读取写回前的值。
"""

from collections import defaultdict
from hashlib import sha256
from itertools import combinations, permutations, product
from pathlib import Path
from struct import unpack_from
import sys

BUILD = "b67250fbf31ecd96dffc5b2cd1cad843a2fd8a105f233f0f4f7599d060ffe8d8"
P = 12289


def read_tables(path):
    data = Path(path).read_bytes()
    if sha256(data).hexdigest() != BUILD:
        raise ValueError("EXE 与本题样本不符，请使用原始 NightShiftV6.exe")

    def words(rva, n):
        # .rdata 在文件中的偏移是 0x5c00，在映像中的 RVA 是 0x7000。
        return unpack_from(f"<{n}I", data, rva - 0x7000 + 0x5c00)

    assert words(0x9E70, 4)[2] == P
    return words(0x9930, 334), words(0xAF50, 104)


def trace(values):
    """第一段指令 243–250。依次右乘 [[x,-1],[1,0]]，返回矩阵的迹。"""
    a, b, c, d = 1, 0, 0, 1
    for x in values:
        a, b, c, d = (x*a+b) % P, -a, (x*c+d) % P, -c
    return (a+d) % P


def signatures(m):
    """第一段指令 26–88。由全部圆周短距离还原 12 个有序点，首点为 0。"""
    distances = set(m[256:322])
    assert len(distances) == 66
    residues = m[322:334]

    def dist(x, y):
        delta = abs(x-y)
        return min(delta, P-delta)

    def extend(points, remaining, pool):
        if len(points) == 12:
            yield points
            return
        for i, x in enumerate(pool):
            used = {dist(x, y) for y in points}
            if len(used) != len(points) or not used <= remaining:
                continue
            left = remaining - used
            rest = [y for y in pool[i+1:] if dist(x, y) in left]
            yield from extend(points+[x], left, rest)

    def triple(a, b, c):
        u, v = a-b, c-b
        return (u*u + 3*u*v + 5*v*v) % P % 7

    def order(seq, remaining):
        if not remaining:
            if (triple(seq[-2], seq[-1], 0) == residues[-1]
                    and triple(seq[-1], 0, seq[1]) == residues[0]):
                yield tuple(seq)
            return
        for x in sorted(remaining):
            k = len(seq)-1
            if not k or triple(seq[-2], seq[-1], x) == residues[k]:
                yield from order(seq+[x], remaining-{x})

    # 每个解中都有最短边。平移后把该边固定为 (0,d)，再枚举真实的首点。
    d = min(distances)
    offsets = distances | {P-x for x in distances}
    pool = sorted(x for x in offsets if (x-d) % P in offsets)
    for pts in extend([0, d], distances-{d}, pool):
        for base in pts:
            yield from order([0], {(x-base) % P for x in pts if x != base})


def poly(coeff, x):
    value = 0
    for a in reversed(coeff):
        value = (value*x+a) % P
    return value


def invariant(t):
    u = t*(t-1) % P
    return (u+1)**3 * pow(u, -2, P) % P


def polynomials(m):
    """第一段指令 100–156。Q 的 8 个根分别对应 8 行的迹经变换后的值。"""
    A, B = m[32:47], m[47:60]

    def get(coeff, i):
        return coeff[i] if 0 <= i < len(coeff) else 0

    # A Q'' - A' Q' + B Q 在 0..20 处为 0，次数最多 20。
    # 令每一项的系数为 0。第 j 列对应 Q 的 x^j 项。
    eq = []
    for i in range(21):
        row = []
        for j in range(9):
            k = i-j+2
            row.append((j*(j-1-k)*get(A, k) + get(B, k-2)) % P)
        eq.append(row)
    rank = 0
    pivots = []
    for j in range(9):
        pivot = next((i for i in range(rank, len(eq)) if eq[i][j]), None)
        if pivot is None:
            continue
        eq[rank], eq[pivot] = eq[pivot], eq[rank]
        inv = pow(eq[rank][j], -1, P)
        eq[rank] = [a*inv % P for a in eq[rank]]
        for i, row in enumerate(eq):
            if i != rank:
                eq[i] = [(a-row[j]*b) % P for a, b in zip(row, eq[rank])]
        pivots.append(j)
        rank += 1
    assert pivots == list(range(7))

    # Q 首一，故 Q = Q0 + k Q1，k 是七次项系数。
    # 按可实现的根 z 求 k。指令 178 要求根互异，因而必须恰有 8 个。
    q0 = [-row[8] % P for row in eq[:7]] + [0, 1]
    q1 = [-row[7] % P for row in eq[:7]] + [1, 0]
    groups = defaultdict(set)
    image = {t: invariant(t) for t in range(2, P)}
    for z in set(image.values()):
        a, b = poly(q0, z), poly(q1, z)
        if b:
            groups[-a*pow(b, -1, P) % P].add(z)
        else:
            assert a
    for k, roots in sorted(groups.items()):
        if len(roots) != 8:
            continue
        q = [(a+k*b) % P for a, b in zip(q0, q1)]
        derivative = [j*q[j] % P for j in range(1, 9)]
        roots = sorted(roots)
        targets = [(-poly(A, z)*pow(poly(derivative, z), -2, P)) % P % 11
                   for z in roots]
        index = {t: roots.index(z) for t, z in image.items() if z in roots}
        yield k, targets, index


def covers(values, index):
    """四块的迹为 abcd - (a+c)(b+d) + 2。先忽略每行的旋转和翻转。"""
    rows = [[] for _ in range(8)]
    for a, b, c, d in combinations(range(32), 4):
        mask = (1 << a) | (1 << b) | (1 << c) | (1 << d)
        for row in [(a,b,c,d), (a,c,b,d), (a,b,d,c)]:
            u, v, w, x = (values[t] for t in row)
            tr = (u*v*w*x - (u+w)*(v+x) + 2) % P
            if tr in index:
                rows[index[tr]].append((mask, row, tr))

    # 每个根选一行，每块恰好出现一次。候选少的根先选。
    order = sorted(range(8), key=lambda i: len(rows[i]))
    chosen = [None]*8

    def visit(used, i):
        if i == 8:
            yield tuple(chosen)
            return
        root = order[i]
        for mask, row, tr in rows[root]:
            if not mask & used:
                chosen[root] = (row, tr)
                yield from visit(used | mask, i+1)

    yield from visit(0, 0)


# 四列的 8 个对称操作。COMPOSE[g][h] 表示先 h 后 g。
D4 = [tuple((b+d*i) % 4 for i in range(4)) for d in (1,-1) for b in range(4)]
COMPOSE = [[D4.index(tuple(g[i] for i in h)) for h in D4] for g in D4]


def grids(cover, values, targets):
    """第一段指令 157–201。成对放置相隔 4 行的拼块，沿两条路径同步扩展。"""
    rows, traces = zip(*cover)
    variants = [[tuple(row[i] for i in op) for op in D4] for row in rows]
    weights = [[values[x]*(values[x]+37) % P for x in row] for row in rows]

    def edges(i, j):
        possible = defaultdict(list)
        for op, row in enumerate(variants[j]):
            residue = sum(w*values[t] for w, t in zip(weights[i], row)) % P % 11
            possible[residue].append(op)
        return possible

    def match(i, u, v):
        t = traces[i]
        return (u*u + u*v + (t+1)*v + t) % 11 == targets[i]

    links = [[edges(i, j) for j in range(8)] for i in range(8)]
    pairs = {(i,j): [(u,v) for u,v in product(range(11), repeat=2)
                     if match(i,u,v) and match(j,v,u)]
             for i,j in permutations(range(8), 2)}

    def extend(top, bottom, left):
        i, oi = top[-1]
        j, oj = bottom[-1]
        if not left:
            # 第 3 行接第 4 行，第 7 行接第 0 行。绕一圈后方向也要闭合。
            for u, v in pairs[i,j]:
                for g in links[i][bottom[0][0]].get(u, ()):
                    for h in links[j][top[0][0]].get(v, ()):
                        shift = COMPOSE[g][oi]
                        if COMPOSE[COMPOSE[h][oj]][shift] == 0:
                            upper = [variants[t][o] for t, o in top]
                            lower = [variants[t][COMPOSE[o][shift]] for t, o in bottom]
                            yield upper + lower
            return
        for u, v in pairs[i,j]:
            for k in left:
                for g in links[i][k].get(u, ()):
                    for l in left:
                        if k == l or not pairs[k,l]:
                            continue
                        for h in links[j][l].get(v, ()):
                            yield from extend(top+[(k, COMPOSE[g][oi])],
                                              bottom+[(l, COMPOSE[h][oj])], left-{k,l})

    for j in range(1, 8):
        yield from extend([(0, 0)], [(j, 0)], set(range(1, 8))-{j})


def arrangements(m):
    candidates = list(polynomials(m))
    for s in signatures(m):
        values = [(m[i]+s[i % 12]+37*s[(i+5) % 12]) % P for i in range(32)]
        for k, targets, index in candidates:
            groups = count = 0
            for cover in covers(values, index):
                groups += 1
                for grid in grids(cover, values, targets):
                    # 指令 202–225 的列检查对行循环移位和统一的列对称操作不变。
                    a, b, c, d = [trace(values[x] for x in col) for col in zip(*grid)]
                    if ((a+c)*(b+d) + a*b*c*d) % P % 31 != m[60]:
                        continue
                    for offset, op in product(range(8), D4):
                        p = [grid[(r+offset) % 8][i] for r in range(8) for i in op]
                        diagonal = [p[4*(i % 8)+(i+i//8) % 4] for i in range(32)]
                        if trace(values[t] for t in diagonal) % 89 != m[61]:
                            continue
                        # 按最初的定义重算 12 个点，排除碰巧通过后续检查的布局。
                        initial = trace(x+3 for x in p)
                        if all((trace(x+i+3 for x in p)-initial) % P == s[i]
                               for i in range(1, 12)):
                            count += 1
                            yield p
            print(f"s[1]={s[1]:5d}  q[7]={k:5d}  covers={groups:2d}  layouts={count}")


def encode_tiles(p, alphabet):
    """第一段指令 2–23。按原始字符下标的前 1 项和前 3 项逐个还原。"""
    raw = [0, 0, 0]
    for i, v in enumerate(p):
        raw.append((v-(2*raw[i]+1)*raw[i+2]-7*i*i-19) % 32)
    return "".join(alphabet[t] for t in raw[3:])


def switches(p, m):
    """第二段指令 28–64、97–113。每个四元组内的映射是一个 S4 置换。"""
    ops = list(permutations(range(4)))
    ids = range(24)
    # then[a][b] 表示沿路线先经过 a，再经过 b。
    then = [[ops.index(tuple(b[i] for i in a)) for b in ops] for a in ops]

    def valid(group, op):
        h = ops[op]
        x, y, z = p[4*group:4*group+3]
        t = h[z % 4] & (y % 3+1)
        return ((h[0] ^ h[x % 3+1]) == m[64+group]
                and ((t ^ (t >> 1)) & 1) == m[72+group])

    def table(group):
        # 五次查表顺序为 g, g+1, g+3, g+4, g，组号按模 8 计算。
        # a 是 g 的映射，e 是 g+4 的映射，v 合并了 g+1 和 g+3。
        ok = [valid(group, v) for v in ids]
        return [[[ok[then[then[then[a][v]][e]][a]] for v in ids]
                 for e in ids] for a in ids]

    tables = [table(i) for i in range(8)]

    def opposite(i):
        return [[[(b,f) for b in ids for f in ids
                  if tables[i][b][f][x] and tables[i+4][f][b][y]]
                 for y in ids] for x in ids]

    # 固定偶数组后，奇数组拆成 (1,5) 和 (3,7) 两对，各自查表。
    bf, dh = opposite(1), opposite(3)
    for a, c, e, g in product(ids, repeat=4):
        choices = dh[then[e][g]][then[a][c]]
        if not choices:
            continue
        t0, t2 = tables[0][a][e], tables[2][c][g]
        t4, t6 = tables[4][e][a], tables[6][g][c]
        for b, f in bf[then[c][e]][then[g][a]]:
            left, right = then[b], then[f]
            for d, h in choices:
                if t0[left[d]] and t2[then[d][f]] and t4[right[h]] and t6[then[h][b]]:
                    yield [ops[j] for j in (a,b,c,d,e,f,g,h)]


def cycles(successor):
    seen = [False]*32
    count = 0
    for x in range(32):
        if not seen[x]:
            count += 1
            while not seen[x]:
                seen[x] = True
                x = successor[x]
    return count


def routes(p, m):
    """第二段指令 65–96。每个交换掩码都从相同的原始后继表出发。"""
    local = single = passed = 0
    for ops in switches(p, m):
        local += 1
        successor = [(v & ~3)+ops[v >> 2][v & 3] for v in p]
        if cycles(successor) != 1:
            continue
        single += 1
        for mask, expected in zip(m[80:92], m[92:104]):
            changed = successor.copy()
            for i in range(16):
                if mask & (1 << i):
                    a, b = p[2*i:2*i+2]
                    changed[a], changed[b] = changed[b], changed[a]
            if cycles(changed) != expected:
                break
        else:
            path = [0]
            for _ in range(31):
                path.append(successor[path[-1]])
            assert len(set(path)) == 32 and successor[path[-1]] == 0
            passed += 1
            yield path
    print(f"connections={local}  single_cycles={single}  routes={passed}")


def solve(path):
    m, n = read_tables(path)
    alphabet = "".join(map(chr, n[32:64]))
    assert m[62:94] == n[32:64]
    results = []
    for p in list(arrangements(m)):
        print("tiles", *p)
        first = encode_tiles(p, alphabet)
        for route in routes(p, n):
            print("route", *route)
            results.append(first+"".join(alphabet[x] for x in route))
    if len(results) != 1:
        raise RuntimeError(f"找到 {len(results)} 个候选，需要重新核查")
    return results[0]


if __name__ == "__main__":
    print(solve(sys.argv[1] if len(sys.argv) > 1 else "NightShiftV6.exe"))
