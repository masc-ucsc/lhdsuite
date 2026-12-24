// Replay one input record per cycle and sample outputs before the active edge.
#include "VReplay.h"
#include <cstdio>

int main(int argc, char **argv) {
  Verilated::commandArgs(argc, argv);
  VReplay model;
  while (auto n = std::fread(model.stim.data(), 1, sizeof model.stim, stdin)) {
    if (n != sizeof model.stim) return 2;
    model.clock = 0;
    model.eval();
    if (std::fwrite(model.result.data(), sizeof model.result, 1, stdout) != 1) return 3;
    if (std::fflush(stdout)) return 4;
    model.clock = 1;
    model.eval();
  }
  model.final();
  return std::ferror(stdin) || std::fflush(stdout);
}
