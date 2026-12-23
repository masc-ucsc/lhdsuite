"""Append deterministic ALU checks to a disposable copy of Alu.prp."""
import random


def signed(x, n):
    return (x % (1 << n) ^ (1 << (n - 1))) - (1 << (n - 1))


def rotate(x, amount, width):
    mask = (1 << width) - 1
    n = amount % width
    return ((x << n) | ((x & mask) >> (width - n))) & mask


def results(a, b):
    x = a & 0xffffffff
    n = b % 64
    sa, sb = signed(a, 64), signed(b, 64)
    lui = b - (b % 4096) + signed(b, 12)
    yield from enumerate([x << n, a << n, a & ~(1 << n), a | (1 << n), a ^ (1 << n),
                          a >> n, a >> n & 1, sa >> n])
    yield 9, rotate(a, n, 64)
    yield 11, rotate(a, -n, 64)
    total = a + b
    for op, value in enumerate([total, (a & 1) + b, a - b, lui, total & 1, total & 255,
                                total & 65535, signed(total, 16), x << (n % 32), x >> (n % 32),
                                signed(x, 32) >> (n % 32)], 16):
        yield op, signed(value, 32)
    yield 28, signed(rotate(a, n, 32), 32)
    yield 29, signed(rotate(a, -n, 32), 32)
    yield from enumerate([x + b, (a & 1) + b, total, lui], 32)
    for i in range(4):
        yield 36 + i, (a >> (29 + i)) + b
        if i < 3:
            yield 40 + i * 2, (x << (i + 1)) + b
        yield 41 + i * 2, (a << (i + 1)) + b
    yield 48, a - b
    yield 49, a < b
    yield 50, sa < sb
    yield from enumerate([max(a, b), min(a, b), max(sa, sb), min(sa, sb)], 52)
    octets = a.to_bytes(8, "little")
    orcb = int.from_bytes(bytes(255 if c else 0 for c in octets), "little")
    yield from enumerate([a & b, a & ~b, a | b, a | ~b, a ^ b, ~(a ^ b), orcb], 64)
    yield from enumerate([signed(a, 8), ((b & 255) << 8) + (a & 255), signed(a, 16),
                          signed((b << 16) | (a & 65535), 32)], 72)
    yield 80, int.from_bytes(bytes(int(f"{c:08b}"[::-1], 2) for c in octets), "little")
    yield 81, int.from_bytes(octets, "big")
    yield 82, (b << 32) | x
    yield 83, (a & ~255) | b
    yield from enumerate([x * 2, x * 4, x * 8, octets[1]], 88)
    for i, value in enumerate((a & b, a | b, a ^ b, orcb)):
        yield 96 + 2 * i, value & 1
        yield 97 + 2 * i, value & 65535
    yield 116, a if b else 0
    yield 118, 0 if b else a


def main():
    rng = random.Random(42)
    pairs = [(0, 0), (2**64 - 1, 1), (0x8000000080000000, 63), (0x0180ff0034567801, 32)]
    pairs.extend((rng.getrandbits(64), rng.getrandbits(64)) for _ in range(4))
    for idx, (a, b) in enumerate(pairs):
        print(f"test Alu.pair{idx} {{\n  mut d=Alu\n  d.a={a:#x}\n  d.b={b:#x}")
        for op, result in results(a, b):
            print(f"  d.op={op}\n  step\n  assert(d.result=={result % (1 << 64):#x})")
        print("}")


if __name__ == "__main__":
    main()
