// Random operands against native IEEE binary32/64, with RISC-V NaNs.
#include "Vfloating.h"
#include <cfenv>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <limits>
#include <random>

template <typename T>
uint64_t encode(T value) {
  uint64_t bits = ~uint64_t{0};
  std::memcpy(&bits, &value, sizeof(T));
  return bits;
}

template <typename T>
T operand(std::mt19937_64 &rng) {
  uint64_t bits = rng();
  T value;
  std::memcpy(&value, &bits, sizeof(T));
  switch (rng() % 32) {
    case 0: return 0;
    case 1: return -T(0);
    case 2: return std::numeric_limits<T>::denorm_min();
    case 3: return std::numeric_limits<T>::infinity();
    case 4: return std::numeric_limits<T>::min();
    case 5: return std::numeric_limits<T>::max();
    default: return value;
  }
}

template <typename T>
bool compare(Vfloating &dut, std::mt19937_64 &rng, unsigned rm) {
  for (uint32_t op : {0x53u, 0x08000053u, 0x10000053u, 0x18000053u, 0x58000053u, 0x43u, 0x47u, 0x4bu, 0x4fu}) {
    dut.inst = op | (7u << 12) | (sizeof(T) == 8 ? 0x02000000 : 0);
    dut.frm = rm;
    for (unsigned i = 0; i < 4096; ++i) {
      volatile T a = operand<T>(rng), b = operand<T>(rng), c = operand<T>(rng);
      dut.a = encode<T>(a);
      dut.b = encode<T>(b);
      dut.c = encode<T>(c);
      dut.eval();
      std::feclearexcept(FE_ALL_EXCEPT);
      volatile T result;
      switch (op) {
        case 0x53: result = a + b; break;
        case 0x08000053: result = a - b; break;
        case 0x10000053: result = a * b; break;
        case 0x18000053: result = a / b; break;
        case 0x58000053: result = std::sqrt(T(a)); break;
        default: result = std::fma(T(op & 8 ? -a : a), T(b), T(op & 4 ? -c : c)); break;
      }
      const int status = std::fetestexcept(FE_ALL_EXCEPT);
      const unsigned flags = ((status & FE_INVALID) ? 16 : 0) | ((status & FE_DIVBYZERO) ? 8 : 0)
          | ((status & FE_OVERFLOW) ? 4 : 0) | ((status & FE_UNDERFLOW) ? 2 : 0) | ((status & FE_INEXACT) ? 1 : 0);
      const auto expected = encode<T>(std::isnan(result) ? std::numeric_limits<T>::quiet_NaN() : T(result));
      if (!dut.valid || dut.data != expected || dut.flags != flags) {
        std::fprintf(stderr, "op=%08x a=%016lx b=%016lx c=%016lx expected=%016lx/%x observed=%016lx/%x\n",
                     dut.inst, dut.a, dut.b, dut.c, expected, flags, dut.data, dut.flags);
        return false;
      }
    }
  }
  return true;
}

int main() {
  Vfloating dut;
  std::mt19937_64 rng(123456);
  const int modes[] = {FE_TONEAREST, FE_TOWARDZERO, FE_DOWNWARD, FE_UPWARD};
  for (unsigned rm = 0; rm < 4; ++rm) {
    if (std::fesetround(modes[rm]) || !compare<float>(dut, rng, rm) || !compare<double>(dut, rng, rm)) return 1;
  }
  std::puts("PASS 294912 binary32/64 operations including exception flags");
}
