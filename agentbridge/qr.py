"""QR codes with no dependencies: byte mode, error-correction level M, versions 1 to 10
(up to 213 bytes). Used to show the two-step sign-in key so a phone can scan it; the key
never leaves this server to be drawn somewhere else."""

_ECC = [None, 10, 16, 26, 18, 24, 16, 18, 22, 22, 26]  # error-correction codewords per block (level M)
_BLOCKS = [None, 1, 1, 1, 2, 2, 4, 4, 4, 5, 5]          # blocks per version (level M)
MAX_VERSION = 10


def _raw_modules(ver):
    n = (16 * ver + 128) * ver + 64
    if ver >= 2:
        a = ver // 7 + 2
        n -= (25 * a - 10) * a - 55
        if ver >= 7:
            n -= 36
    return n


def _data_codewords(ver):
    return _raw_modules(ver) // 8 - _ECC[ver] * _BLOCKS[ver]


def _mul(x, y):
    z = 0
    for i in range(7, -1, -1):
        z = (z << 1) ^ ((z >> 7) * 0x11D)
        z ^= ((y >> i) & 1) * x
    return z


def _divisor(degree):
    out = [0] * (degree - 1) + [1]
    root = 1
    for _ in range(degree):
        for j in range(degree):
            out[j] = _mul(out[j], root)
            if j + 1 < degree:
                out[j] ^= out[j + 1]
        root = _mul(root, 2)
    return out


def _remainder(data, divisor):
    out = [0] * len(divisor)
    for b in data:
        factor = b ^ out.pop(0)
        out.append(0)
        for i, c in enumerate(divisor):
            out[i] ^= _mul(c, factor)
    return out


def _codewords(data, ver):
    """Data bytes -> the final interleaved data + error-correction codewords for this version."""
    bits = [0, 1, 0, 0]  # byte mode
    count = 8 if ver <= 9 else 16
    bits += [(len(data) >> i) & 1 for i in range(count - 1, -1, -1)]
    for b in data:
        bits += [(b >> i) & 1 for i in range(7, -1, -1)]
    cap = _data_codewords(ver) * 8
    bits += [0] * min(4, cap - len(bits))
    bits += [0] * (-len(bits) % 8)
    words = [int("".join(map(str, bits[i:i + 8])), 2) for i in range(0, len(bits), 8)]
    pad = 0xEC
    while len(words) < cap // 8:
        words.append(pad)
        pad ^= 0xEC ^ 0x11

    blocks_n, ecc_len = _BLOCKS[ver], _ECC[ver]
    raw = _raw_modules(ver) // 8
    short_n, short_len = blocks_n - raw % blocks_n, raw // blocks_n
    divisor, blocks, k = _divisor(ecc_len), [], 0
    for i in range(blocks_n):
        dat = words[k:k + short_len - ecc_len + (0 if i < short_n else 1)]
        k += len(dat)
        ecc = _remainder(dat, divisor)
        if i < short_n:
            dat = dat + [0]  # placeholder so every block has the same length
        blocks.append(dat + ecc)
    out = []
    for i in range(len(blocks[0])):
        for j, blk in enumerate(blocks):
            if i != short_len - ecc_len or j >= short_n:
                out.append(blk[i])
    return out


_MASKS = [lambda x, y: (x + y) % 2 == 0, lambda x, y: y % 2 == 0, lambda x, y: x % 3 == 0,
          lambda x, y: (x + y) % 3 == 0, lambda x, y: (x // 3 + y // 2) % 2 == 0,
          lambda x, y: x * y % 2 + x * y % 3 == 0, lambda x, y: (x * y % 2 + x * y % 3) % 2 == 0,
          lambda x, y: ((x + y) % 2 + x * y % 3) % 2 == 0]


def _draw(ver, words, mask):
    size = ver * 4 + 17
    m = [[False] * size for _ in range(size)]      # dark modules
    fn = [[False] * size for _ in range(size)]     # modules that are not data

    def put(x, y, dark):
        m[y][x] = bool(dark)
        fn[y][x] = True

    for i in range(size):                           # timing lines
        put(6, i, i % 2 == 0)
        put(i, 6, i % 2 == 0)
    for cx, cy in ((3, 3), (size - 4, 3), (3, size - 4)):   # finder squares with their border
        for dy in range(-4, 5):
            for dx in range(-4, 5):
                x, y = cx + dx, cy + dy
                if 0 <= x < size and 0 <= y < size:
                    put(x, y, max(abs(dx), abs(dy)) not in (2, 4))
    if ver >= 2:                                    # alignment squares
        n = ver // 7 + 2
        step = (ver * 8 + n * 3 + 5) // (n * 4 - 4) * 2
        pos = [6] + [size - 7 - i * step for i in range(n - 2, -1, -1)]
        for i in range(n):
            for j in range(n):
                if (i, j) in ((0, 0), (0, n - 1), (n - 1, 0)):
                    continue
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        put(pos[i] + dx, pos[j] + dy, max(abs(dx), abs(dy)) != 1)

    fmt = mask                                      # level M is 00, then the 3 mask bits
    rem = fmt
    for _ in range(10):
        rem = (rem << 1) ^ ((rem >> 9) * 0x537)
    fbits = ((fmt << 10) | rem) ^ 0x5412
    bit = lambda v, i: (v >> i) & 1
    for i in range(6):
        put(8, i, bit(fbits, i))
    put(8, 7, bit(fbits, 6))
    put(8, 8, bit(fbits, 7))
    put(7, 8, bit(fbits, 8))
    for i in range(9, 15):
        put(14 - i, 8, bit(fbits, i))
    for i in range(8):
        put(size - 1 - i, 8, bit(fbits, i))
    for i in range(8, 15):
        put(8, size - 15 + i, bit(fbits, i))
    put(8, size - 8, True)
    if ver >= 7:                                    # version number blocks
        rem = ver
        for _ in range(12):
            rem = (rem << 1) ^ ((rem >> 11) * 0x1F25)
        vbits = (ver << 12) | rem
        for i in range(18):
            a, b = size - 11 + i % 3, i // 3
            put(a, b, bit(vbits, i))
            put(b, a, bit(vbits, i))

    i, total = 0, len(words) * 8                    # data in a zigzag from the bottom right
    for right in range(size - 1, 0, -2):
        if right <= 6:
            right -= 1
        for vert in range(size):
            for j in range(2):
                x = right - j
                y = size - 1 - vert if (right + 1) & 2 == 0 else vert
                if not fn[y][x] and i < total:
                    m[y][x] = bool(bit(words[i >> 3], 7 - (i & 7)))
                    i += 1
    for y in range(size):
        for x in range(size):
            if not fn[y][x] and _MASKS[mask](x, y):
                m[y][x] = not m[y][x]
    return ["".join("1" if c else "0" for c in row) for row in m]


def _penalty(rows):
    """How hard a pattern is for a scanner (lower is better): long runs, 2x2 blocks,
    finder look-alikes and an uneven dark/light balance."""
    size, score = len(rows), 0
    lines = rows + ["".join(r[x] for r in rows) for x in range(size)]
    for line in lines:
        run = 1
        for a, b in zip(line, line[1:] + "x"):
            if a == b:
                run += 1
            else:
                score += run - 2 if run >= 5 else 0
                run = 1
        score += 40 * (line.count("10111010000") + line.count("00001011101"))
    for y in range(size - 1):
        for x in range(size - 1):
            if rows[y][x] == rows[y][x + 1] == rows[y + 1][x] == rows[y + 1][x + 1]:
                score += 3
    dark = sum(r.count("1") for r in rows)
    return score + 10 * (abs(dark * 20 - size * size * 10) // (size * size))


def matrix(text, mask=None):
    """The QR code for `text` as a list of rows of '1' (dark) and '0' (light).
    Leave `mask` out to get the easiest pattern to scan."""
    data = text.encode() if isinstance(text, str) else bytes(text)
    for ver in range(1, MAX_VERSION + 1):
        if 4 + (8 if ver <= 9 else 16) + 8 * len(data) <= _data_codewords(ver) * 8:
            break
    else:
        raise ValueError("Too much text for a QR code")
    words = _codewords(list(data), ver)
    if mask is not None:
        return _draw(ver, words, mask)
    return min((_draw(ver, words, k) for k in range(8)), key=_penalty)
