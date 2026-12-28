// Read the native uncompressed, single-hart DiffTest stream. Build with
// the same generated header and ABI as the emulator producing the trace.
#include "difftest-state.h"
#include <fstream>
#include <iostream>
#include <string_view>

int main(int argc, char **argv) {
  static_assert(NUM_CORES == 1);
  if (argc < 2) return 2;
  const bool arch = std::string_view(argv[1]) == "--arch";
  if (arch && argc == 2) return 2;
  DiffTestState s{};
  for (int i = arch ? 2 : 1; i < argc; ++i) {
    std::ifstream in(argv[i], std::ios::binary);
    if (!in) return 2;
    while (in.read(reinterpret_cast<char *>(&s), sizeof s)) {
      auto t = s.trap.cycleCnt;
      bool retired = false;
      for (auto &c : s.commit) {
        if (c.valid && arch) {
          retired = true;
          std::cout << "WRITE " << t << ' ' << (c.rfwen ? +c.wdest : 0) << '\n';
        }
        if (c.valid)
          std::cout << "PC " << t << ' ' << c.pc << ' ' << c.instr << ' ' << +c.nFused
                    << ' ' << +c.isRVC << ' ' << +c.skip << '\n';
      }
      if (retired && arch) {
        std::cout << "GPR " << t;
        for (auto value : s.regs.xrf.value) std::cout << ' ' << value;
        std::cout << '\n';
      }
      for (auto &r : s.refill)
        if (r.valid) std::cout << "REFILL " << t << ' ' << r.addr << '\n';
      for (auto &w : s.store)
        if (w.valid)
          std::cout << "STORE " << t << ' ' << w.addr << ' ' << w.mask << ' '
                    << w.data << ' ' << w.highData << '\n';
      if (arch && (retired || s.event.valid)) {
        std::cout << "STATE " << t;
        for (auto value : s.regs.frf.value) std::cout << ' ' << value;
        for (auto value : s.regs.vrf.value) std::cout << ' ' << value;
        std::cout << '\n';
      }
      if (s.event.valid)
        std::cout << "TRAP " << t << ' ' << s.event.exceptionPC << ' ' << s.event.exception
                  << ' ' << s.event.interrupt << '\n';
    }
    if (!in.eof() || in.gcount()) return 3;
  }
  std::cout << "END " << s.trap.cycleCnt << ' ' << s.trap.instrCnt << '\n';
}
