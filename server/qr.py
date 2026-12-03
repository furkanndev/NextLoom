"""Pure-Python QR Code generator (ISO/IEC 18004, Byte mode, ECC M, Versions 1-10) -> SVG."""

from __future__ import annotations

import base64
import html

# Version 1..10 tables for Error Correction Level M (ISO/IEC 18004)
# (total_data_codewords, ec_codewords_per_block, g1_blocks, g1_data, g2_blocks, g2_data)
_VERSIONS_M: dict[int, tuple[int, int, int, int, int, int]] = {
    1: (16, 10, 1, 16, 0, 0),
    2: (28, 16, 1, 28, 0, 0),
    3: (44, 26, 1, 44, 0, 0),
    4: (64, 18, 2, 32, 0, 0),
    5: (86, 24, 2, 43, 0, 0),
    6: (108, 16, 4, 27, 0, 0),
    7: (124, 18, 4, 31, 0, 0),
    8: (154, 22, 2, 38, 2, 39),
    9: (182, 22, 3, 36, 2, 37),
    10: (216, 26, 4, 43, 1, 44),
}

_ALIGN_POS: dict[int, list[int]] = {
    1: [],
    2: [6, 18],
    3: [6, 22],
    4: [6, 26],
    5: [6, 30],
    6: [6, 34],
    7: [6, 22, 38],
    8: [6, 24, 42],
    9: [6, 26, 46],
    10: [6, 28, 50],
}

# GF(256) with primitive polynomial 0x11D
_EXP = [0] * 512
_LOG = [0] * 256
_v = 1
for _i in range(255):
    _EXP[_i] = _v
    _LOG[_v] = _i
    _v <<= 1
    if _v & 0x100:
        _v ^= 0x11D
for _i in range(255, 512):
    _EXP[_i] = _EXP[_i - 255]


def _gf_mul(a: int, b: int) -> int:
    if a == 0 or b == 0:
        return 0
    return _EXP[_LOG[a] + _LOG[b]]


def _rs_gen_poly(degree: int) -> list[int]:
    poly = [1]
    for i in range(degree):
        factor = [1, _EXP[i]]
        nxt = [0] * (len(poly) + 1)
        for j, pv in enumerate(poly):
            for k, fv in enumerate(factor):
                nxt[j + k] ^= _gf_mul(pv, fv)
        poly = nxt
    return poly


def _rs_remainder(data: list[int], ec_len: int) -> list[int]:
    gen = _rs_gen_poly(ec_len)
    buf = list(data) + [0] * ec_len
    for i in range(len(data)):
        coef = buf[i]
        if coef != 0:
            for j in range(1, len(gen)):
                buf[i + j] ^= _gf_mul(gen[j], coef)
    return buf[len(data):]


def _format_bits(mask: int) -> int:
    # ECC Level M = 0b00
    data = mask & 0x7
    rem = data << 10
    gen = 0x537
    for bit in range(14, 9, -1):
        if rem & (1 << bit):
            rem ^= gen << (bit - 10)
    return ((data << 10) | rem) ^ 0x5412


def _version_bits(ver: int) -> int:
    rem = ver << 12
    gen = 0x1F25
    for bit in range(17, 11, -1):
        if rem & (1 << bit):
            rem ^= gen << (bit - 12)
    return (ver << 12) | rem


def _pick_version(nbytes: int) -> int:
    for ver, (cap, *_) in _VERSIONS_M.items():
        hdr_bits = 4 + (8 if ver < 10 else 16)
        if hdr_bits + nbytes * 8 <= cap * 8:
            return ver
    raise ValueError("Data too long for QR Version 1-10 (max 213 bytes)")


def _encode_data(payload: bytes, ver: int) -> list[int]:
    cap, ec_len, g1_cnt, g1_data, g2_cnt, g2_data = _VERSIONS_M[ver]
    bits: list[int] = []

    def push(val: int, width: int) -> None:
        for shift in range(width - 1, -1, -1):
            bits.append((val >> shift) & 1)

    push(0b0100, 4)  # Byte mode
    push(len(payload), 8 if ver < 10 else 16)
    for b in payload:
        push(b, 8)

    max_bits = cap * 8
    term = min(4, max_bits - len(bits))
    bits.extend([0] * term)
    while len(bits) % 8 != 0:
        bits.append(0)

    data_bytes = []
    for i in range(0, len(bits), 8):
        val = 0
        for b in bits[i:i + 8]:
            val = (val << 1) | b
        data_bytes.append(val)

    pad = (0xEC, 0x11)
    idx = 0
    while len(data_bytes) < cap:
        data_bytes.append(pad[idx & 1])
        idx += 1

    blocks_data: list[list[int]] = []
    blocks_ec: list[list[int]] = []
    pos = 0
    for count, size in ((g1_cnt, g1_data), (g2_cnt, g2_data)):
        for _ in range(count):
            blk = data_bytes[pos:pos + size]
            pos += size
            blocks_data.append(blk)
            blocks_ec.append(_rs_remainder(blk, ec_len))

    codewords: list[int] = []
    max_d = max(len(b) for b in blocks_data)
    for i in range(max_d):
        for b in blocks_data:
            if i < len(b):
                codewords.append(b[i])
    for i in range(ec_len):
        for ec in blocks_ec:
            codewords.append(ec[i])
    return codewords


def _draw_finder(grid: list[list[int | None]], fn: list[list[bool]], r0: int, c0: int) -> None:
    size = len(grid)
    for dr in range(-1, 8):
        for dc in range(-1, 8):
            r, c = r0 + dr, c0 + dc
            if not (0 <= r < size and 0 <= c < size):
                continue
            dark = (
                (0 <= dr <= 6 and 0 <= dc <= 6)
                and (dr in (0, 6) or dc in (0, 6) or (2 <= dr <= 4 and 2 <= dc <= 4))
            )
            grid[r][c] = 1 if dark else 0
            fn[r][c] = True


def _draw_align(grid: list[list[int | None]], fn: list[list[bool]], r0: int, c0: int) -> None:
    for dr in range(-2, 3):
        for dc in range(-2, 3):
            r, c = r0 + dr, c0 + dc
            if fn[r][c]:
                continue
            dark = max(abs(dr), abs(dc)) in (0, 2)
            grid[r][c] = 1 if dark else 0
            fn[r][c] = True


def _build_base(ver: int) -> tuple[list[list[int | None]], list[list[bool]]]:
    size = ver * 4 + 17
    grid: list[list[int | None]] = [[None] * size for _ in range(size)]
    fn: list[list[bool]] = [[False] * size for _ in range(size)]

    _draw_finder(grid, fn, 0, 0)
    _draw_finder(grid, fn, 0, size - 7)
    _draw_finder(grid, fn, size - 7, 0)

    pos = _ALIGN_POS[ver]
    for r in pos:
        for c in pos:
            if fn[r][c]:
                continue
            _draw_align(grid, fn, r, c)

    for i in range(8, size - 8):
        val = 1 if i % 2 == 0 else 0
        if not fn[6][i]:
            grid[6][i] = val
            fn[6][i] = True
        if not fn[i][6]:
            grid[i][6] = val
            fn[i][6] = True

    grid[size - 8][8] = 1
    fn[size - 8][8] = True

    # Reserve format info cells
    for i in range(9):
        if i != 6:
            fn[8][i] = True
            fn[i][8] = True
    for i in range(size - 8, size):
        fn[8][i] = True
    for i in range(size - 7, size):
        fn[i][8] = True

    if ver >= 7:
        vbits = _version_bits(ver)
        for i in range(18):
            bit = (vbits >> i) & 1
            r = i // 3
            c = size - 11 + (i % 3)
            grid[r][c] = bit
            fn[r][c] = True
            grid[c][r] = bit
            fn[c][r] = True

    return grid, fn


def _place_codewords(grid: list[list[int | None]], fn: list[list[bool]], codewords: list[int]) -> None:
    size = len(grid)
    bit_idx = 0
    total_bits = len(codewords) * 8

    def next_bit() -> int:
        nonlocal bit_idx
        if bit_idx >= total_bits:
            return 0
        val = (codewords[bit_idx >> 3] >> (7 - (bit_idx & 7))) & 1
        bit_idx += 1
        return val

    col = size - 1
    up = True
    while col > 0:
        if col == 6:
            col -= 1
        rows = range(size - 1, -1, -1) if up else range(size)
        for r in rows:
            for c in (col, col - 1):
                if not fn[r][c]:
                    grid[r][c] = next_bit()
        up = not up
        col -= 2


def _mask_cond(mask: int, r: int, c: int) -> bool:
    if mask == 0:
        return (r + c) % 2 == 0
    if mask == 1:
        return r % 2 == 0
    if mask == 2:
        return c % 3 == 0
    if mask == 3:
        return (r + c) % 3 == 0
    if mask == 4:
        return ((r // 2) + (c // 3)) % 2 == 0
    if mask == 5:
        return ((r * c) % 2) + ((r * c) % 3) == 0
    if mask == 6:
        return (((r * c) % 2) + ((r * c) % 3)) % 2 == 0
    return (((r + c) % 2) + ((r * c) % 3)) % 2 == 0


def _apply_format(grid: list[list[int]], mask: int) -> None:
    size = len(grid)
    fb = _format_bits(mask)
    # Copy 1 (top-left): bits 0..5 at (0..5, 8), bit 6 at (7,8), bit 7 at (8,8), bit 8 at (8,7), bits 9..14 at (8, 5..0)
    for i in range(6):
        grid[i][8] = (fb >> i) & 1
    grid[7][8] = (fb >> 6) & 1
    grid[8][8] = (fb >> 7) & 1
    grid[8][7] = (fb >> 8) & 1
    for i in range(9, 15):
        grid[8][14 - i] = (fb >> i) & 1
    # Copy 2 (top-right + bottom-left): bits 0..7 at (8, size-1..size-8), bits 8..14 at (size-7..size-1, 8)
    for i in range(8):
        grid[8][size - 1 - i] = (fb >> i) & 1
    for i in range(8, 15):
        grid[size - 15 + i][8] = (fb >> i) & 1


def _penalty(grid: list[list[int]]) -> int:
    size = len(grid)
    score = 0
    for r in range(size):
        run = 1
        for c in range(1, size):
            if grid[r][c] == grid[r][c - 1]:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run = 1
        if run >= 5:
            score += run - 2
    for c in range(size):
        run = 1
        for r in range(1, size):
            if grid[r][c] == grid[r - 1][c]:
                run += 1
            else:
                if run >= 5:
                    score += run - 2
                run = 1
        if run >= 5:
            score += run - 2
    for r in range(size - 1):
        for c in range(size - 1):
            v = grid[r][c]
            if v == grid[r][c + 1] == grid[r + 1][c] == grid[r + 1][c + 1]:
                score += 3
    pat1 = [1, 0, 1, 1, 1, 0, 1, 0, 0, 0, 0]
    pat2 = [0, 0, 0, 0, 1, 0, 1, 1, 1, 0, 1]
    for r in range(size):
        row = grid[r]
        for c in range(size - 10):
            seg = row[c:c + 11]
            if seg == pat1 or seg == pat2:
                score += 40
    for c in range(size):
        col = [grid[r][c] for r in range(size)]
        for r in range(size - 10):
            seg = col[r:r + 11]
            if seg == pat1 or seg == pat2:
                score += 40
    dark = sum(sum(row) for row in grid)
    pct = (dark * 100) / (size * size)
    score += int(abs(pct - 50) // 5) * 10
    return score


def make_matrix(text: str) -> list[list[int]]:
    """Encode UTF-8 string into a QR boolean matrix (1=dark, 0=light)."""
    payload = text.encode("utf-8")
    ver = _pick_version(len(payload))
    codewords = _encode_data(payload, ver)
    base, fn = _build_base(ver)
    _place_codewords(base, fn, codewords)

    size = len(base)
    best_grid: list[list[int]] | None = None
    best_score = 10**9
    for mask in range(8):
        cand = [
            [
                (base[r][c] or 0) if fn[r][c] else ((base[r][c] or 0) ^ (1 if _mask_cond(mask, r, c) else 0))
                for c in range(size)
            ]
            for r in range(size)
        ]
        _apply_format(cand, mask)
        sc = _penalty(cand)
        if sc < best_score:
            best_score = sc
            best_grid = cand
    assert best_grid is not None
    return best_grid


def make_svg(text: str, *, scale: int = 5, quiet: int = 3, label: str = "QR") -> str:
    """Render QR code as crisp standalone SVG markup with white quiet zone."""
    mat = make_matrix(text)
    n = len(mat)
    dim = (n + quiet * 2) * scale
    paths: list[str] = []
    for r, row in enumerate(mat):
        c = 0
        while c < n:
            if row[c]:
                start = c
                while c < n and row[c]:
                    c += 1
                x = (start + quiet) * scale
                y = (r + quiet) * scale
                w = (c - start) * scale
                paths.append(f"M{x},{y}h{w}v{scale}h-{w}z")
            else:
                c += 1
    safe_lbl = html.escape(label, quote=True)
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {dim} {dim}" '
        f'width="{dim}" height="{dim}" role="img" aria-label="{safe_lbl}" shape-rendering="crispEdges">'
        f'<rect width="100%" height="100%" fill="#fff"/>'
        f'<path fill="#000" d="{"".join(paths)}"/></svg>'
    )


def make_svg_data_uri(text: str, *, scale: int = 5, quiet: int = 3, label: str = "QR") -> str:
    """Return data:image/svg+xml;base64,... URI safe for <img src> under strict CSP."""
    svg = make_svg(text, scale=scale, quiet=quiet, label=label).encode("utf-8")
    return "data:image/svg+xml;base64," + base64.b64encode(svg).decode("ascii")
