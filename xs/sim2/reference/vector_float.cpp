#include "VPair.h"
#include <cstdint>
#include <iostream>
#include <map>
#include <tuple>

int main() {
  VPair dut;
  auto tick = [&]() {
    dut.clock = 0;
    dut.eval();
    dut.clock = 1;
    dut.eval();
  };
  uint64_t a, b, d, data;
  unsigned fn, sub, sew, rm, flags;
  std::map<std::tuple<unsigned, unsigned, unsigned>, std::pair<int, int>>
      counts;
  int failed = 0;
  while (std::cin >> a >> b >> d >> fn >> sub >> sew >> rm >> data >> flags) {
    const bool convert = fn == 18;
    const bool estimate = fn == 19 && sub;
    const bool divide = fn == 32 || fn == 33 || (fn == 19 && !sub);
    const unsigned src = sew + (convert && sub >= 16);
    const unsigned dst = sew + (convert && sub >= 8 && sub < 16);
    const unsigned operation =
        estimate ? ((sub == 4 ? 5 : 8) << 3) | 7
                 : (src << 5) |
                       (((sub & 7) == 4 || (sub & 7) == 5)
                            ? 1
                            : ((sub & 6) == 2 ? 5 : 3) | ((sub & 1) ? 0 : 8));
    dut.code = (dst << 7) | operation;
    dut.src = 1 << src;
    dut.dst = 1 << dst;
    dut.sew = sew;
    dut.fn = fn;
    dut.a = a;
    dut.b = b;
    dut.d = d;
    dut.rm = convert && sub == 21 ? 6 : convert && (sub & 6) == 6 ? 1 : rm;
    dut.reset = 1;
    dut.start = 0;
    tick();
    dut.reset = 0;
    dut.start = divide;
    tick();
    dut.start = 0;
    uint64_t ref;
    unsigned status;
    if (divide) {
      for (int i = 0; i < 64 && !dut.done; ++i)
        tick();
      if (!dut.done)
        return 2;
      ref = dut.quotient;
      status = dut.qf & 31;
    } else {
      for (int i = 0; i < 7; ++i)
        tick();
      if (convert || estimate) {
        ref = dut.converted;
        status = dut.cf;
      } else if (fn == 36) {
        ref = dut.product;
        status = dut.pf;
      } else {
        ref = dut.sum;
        status = dut.sf;
      }
    }
    const uint64_t mask = UINT64_MAX >> (64 - (8 << dst));
    auto &stat = counts[{fn, sub, sew}];
    ++stat.first;
    if (((ref ^ data) & mask) || flags != status) {
      if (++stat.second <= 3) {
        std::cerr << "fn " << fn << " sub " << sub << " sew " << sew << " rm "
                  << rm << " " << std::hex << a << " " << b << " " << d
                  << " XS " << (ref & mask) << " " << status << " PRP " << data
                  << " " << flags << std::dec << "\n";
      }
      ++failed;
    }
  }
  std::cout << "fn,sub,sew,cases,mismatches\n";
  for (const auto &[key, stat] : counts) {
    const auto &[op, s, w] = key;
    std::cout << op << "," << s << "," << (8 << w) << "," << stat.first << ","
              << stat.second << "\n";
  }
  return failed || counts.empty();
}
