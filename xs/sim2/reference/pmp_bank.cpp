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
  uint64_t data, cfg, expected;
  unsigned index, enable, count = 0, errors = 0;
  while (std::cin >> data >> index >> enable >> cfg >> expected) {
    dut.data = data;
    dut.idx = index;
    dut.enable = enable;
    dut.fields = cfg;
    tick();
    if (dut.word != expected && ++errors <= 8)
      std::cerr << count << " PMP " << index << " stock " << dut.word
                << " port " << expected << "\n";
    ++count;
  }
  std::cout << "transactions,mismatches\n" << count << "," << errors << "\n";
  return errors || count != 32768;
}
