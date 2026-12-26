#include "VPair.h"
#include <cstdint>
#include <iostream>

int main() {
  VPair dut;
  auto tick = [&]() {
    dut.clock = 0;
    dut.eval();
    dut.clock = 1;
    dut.eval();
  };
  dut.reset = 1;
  tick();
  dut.reset = 0;
  unsigned req, train, write, region, pointer, hit, c;
  uint64_t a, b, d;
  int errors = 0, count = 0;
  while (std::cin >> req >> train >> write >> region >> pointer >> hit >> a >>
         b >> c >> d) {
    dut.req = req;
    dut.train = train;
    dut.region = region;
    dut.writeIn = write;
    tick();
    if (dut.pointer != pointer || dut.hit != hit || dut.a != a || dut.b != b ||
        dut.c != c || dut.d != d) {
      if (++errors <= 4)
        std::cerr << count << " pointer " << (int)dut.pointer << " " << pointer
                  << " hit " << (int)dut.hit << " " << hit << " data " << dut.a
                  << " " << a << "\n";
    }
    ++count;
  }
  std::cout << "transactions,mismatches\n" << count << "," << errors << "\n";
  return errors || count != 32768;
}
