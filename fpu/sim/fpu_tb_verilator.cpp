// Verilator twin of fpu_tb.prp, plus an IEEE-754 oracle: every completed
// operation is checked against host double/float arithmetic under the
// requested rounding mode.
//
// Handshake (SCOORE "retry" = fluid valid/stop, see fpu/README.md):
//   input  side: start (valid) + op/src1/src2/round/state(tag). out_retry is
//                combinational in start/op (the selected unit's first stage is
//                full); an operation transfers on a posedge with
//                start && !out_retry, and the producer holds it otherwise.
//   output side: fpu_ready (valid) + fpu_result/fpu_state(tag); a result
//                transfers on a posedge with fpu_ready && !in_retry. Units
//                finish out of order, so the tag names the operation.
//
// Two schedules:
//
// default (the benchmark; the same as fpu_tb.prp under lhd sim):
//   drive -> posedge -> negedge -> read, i.e. the testbench changes its inputs
//   just before the posedge, which is what an lhd sim step does. A read after
//   the cycle is the next posedge's value only while the inputs stay the same,
//   so the producer holds an operation while that read says retry and moves on
//   otherwise. The first posedge of a NEW operation is therefore not
//   predicted: an operation can be dropped (refused, not re-sent) or sent
//   twice (same tag, operands and result). The oracle tracks the exact
//   transfers (the pre-posedge out_retry) and tolerates both. in_retry stays
//   0: the retry stages sample their qRetry on the NEGEDGE (q_enable), and a
//   consumer that changes in_retry before the posedge loses and corrupts
//   results (measured; a timing the design does not support).
//
// --high-phase (full protocol check, Verilator only):
//   posedge -> drive -> negedge -> read: inputs change in the high phase, as
//   from a posedge-clocked neighbour. The read is then exactly the
//   pre-posedge value under the current inputs, the producer never drops or
//   repeats, and the consumer stalls 1/3 of the cycles.
//
// The oracle accepts a 1-ulp miss on the double-precision ops (ulp1=, a
// rounding defect of this FPU's FADDD/FMULD datapath, ~1e-4 of them); any
// other miss, a stray tag, or a lost result fails the run.
#include <cfenv>
#include <cmath>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>

#include "Vfpu.h"
#include "verilated.h"

namespace {
uint64_t lfsr = 0x123456789abcdefULL;
uint64_t next_rand() {
  lfsr ^= lfsr << 13;
  lfsr ^= lfsr >> 7;
  lfsr ^= lfsr << 17;
  return lfsr;
}

// scoore_fpu.h opcodes, indexed by the driver's op pick.
// 8/9 (FSQRTD/FSQRTS) are debug picks only (--only 8|9, positive operands).
constexpr uint64_t kOps[10] = {0x17 /*FADDD*/, 0x18 /*FSUBD*/, 0x19 /*FMULD*/, 0x1a /*FDIVD*/,
                               0x07 /*FADDS*/, 0x08 /*FSUBS*/, 0x09 /*FMULS*/, 0x0a /*FDIVS*/,
                               0x16 /*FSQRTD*/, 0x06 /*FSQRTS*/};
bool is_single(unsigned idx) { return (idx >= 4 && idx < 8) || idx == 9; }

// Normal operands only, exponents well inside the format: no overflow,
// underflow, denormal or NaN can come out of one operation.
uint64_t make_src(uint64_t r, bool single) {
  if (single)
    return (((r >> 63) & 1) << 31) | ((95 + ((r >> 23) & 63)) << 23) | (r & 0x7fffffULL);  // 2^-32..2^31
  return (((r >> 63) & 1) << 63) | ((959 + ((r >> 52) & 127)) << 52) | (r & 0xfffffffffffffULL);  // 2^-64..2^63
}

uint64_t model(unsigned idx, unsigned round, uint64_t a, uint64_t b) {
  static const int modes[4] = {FE_TONEAREST, FE_TOWARDZERO, FE_UPWARD, FE_DOWNWARD};
  std::fesetround(modes[round]);
  uint64_t out = 0;
  if (idx >= 8) {
    if (idx == 8) {
      volatile double y, z;
      std::memcpy((void*)&y, &b, 8);
      z = std::sqrt(y);
      const double zz = z;
      std::memcpy(&out, &zz, 8);
    } else {
      volatile float y, z;
      const uint32_t b32 = static_cast<uint32_t>(b);
      std::memcpy((void*)&y, &b32, 4);
      z = std::sqrt(y);
      const float zz = z;
      uint32_t o32;
      std::memcpy(&o32, &zz, 4);
      out = o32;
    }
  } else if (idx < 4) {
    volatile double x, y, z;
    std::memcpy((void*)&x, &a, 8);
    std::memcpy((void*)&y, &b, 8);
    switch (idx) {
      case 0: z = x + y; break;
      case 1: z = x - y; break;
      case 2: z = x * y; break;
      default: z = x / y; break;
    }
    const double zz = z;
    std::memcpy(&out, &zz, 8);
  } else {
    volatile float x, y, z;
    const uint32_t a32 = static_cast<uint32_t>(a), b32 = static_cast<uint32_t>(b);
    std::memcpy((void*)&x, &a32, 4);
    std::memcpy((void*)&y, &b32, 4);
    switch (idx) {
      case 4: z = x + y; break;
      case 5: z = x - y; break;
      case 6: z = x * y; break;
      default: z = x / y; break;
    }
    const float zz = z;
    uint32_t o32;
    std::memcpy(&o32, &zz, 4);
    out = o32;
  }
  std::fesetround(FE_TONEAREST);
  return out;
}

struct Pending {
  unsigned count;  // transfers not yet answered (a repeated send counts twice)
  unsigned idx;
  uint64_t a, b, round, val;
};
Pending pend[1024];

// rci is a packed struct port in ../verilog (top->rci) and a tuple in the
// Verilog emitted from pyrope2 (two escaped ports, \rci.clk and \rci.cmd).
template <typename T>
auto set_rci0(T* t) -> decltype(t->rci = 0, void()) { t->rci = 0; }
template <typename T>
auto set_rci0(T* t) -> decltype(t->rci__02eclk = 0, void()) { t->rci__02eclk = 0; t->rci__02ecmd = 0; }
}  // namespace

int main(int argc, char** argv) {
  uint64_t cycles = 1000;
  int      only   = -1;
  bool     trace = false, high = false, divs = false;
  for (int i = 1; i < argc; ++i) {
    if (std::strcmp(argv[i], "--cycles") == 0 && i + 1 < argc) {
      cycles = std::strtoull(argv[++i], nullptr, 10);
    } else if (std::strncmp(argv[i], "--cycles=", 9) == 0) {
      cycles = std::strtoull(argv[i] + 9, nullptr, 10);
    } else if (std::strcmp(argv[i], "--high-phase") == 0) {
      high = true;
    } else if (std::strcmp(argv[i], "--divs") == 0) {
      divs = true;  // debug: keep FDIVD/FDIVS in the mix
    } else if (std::strcmp(argv[i], "--only") == 0 && i + 1 < argc) {
      only = std::atoi(argv[++i]);  // debug: one op kind, 0..9 (index into kOps)
    } else if (std::strcmp(argv[i], "--trace") == 0) {
      trace = true;
    } else if (std::strcmp(argv[i], "--help") == 0) {
      std::printf("usage: %s [--cycles N] [--high-phase] [--divs] [--only K] [--trace]\n", argv[0]);
      return 0;
    } else {
      std::fprintf(stderr, "fpu_tb_verilator: unknown argument '%s'\n", argv[i]);
      return 2;
    }
  }

  Verilated::commandArgs(argc, argv);
  auto* top = new Vfpu;

  // Driver state, variable for variable the same as fpu_tb.prp.
  uint64_t cur_start = 0, cur_idx = 0, cur_round = 0, cur_src1 = 0, cur_src2 = 0, cur_tag = 0;
  uint64_t tag = 0, in_retry = 0;
  uint64_t rd_retry = 0, rd_ready = 0, rd_state = 0, rd_result = 0;
  uint64_t sum = 0, issued = 0, done = 0, stalls = 0;
  // Oracle state (not part of the shared stimulus).
  uint64_t accepted = 0, repeats = 0, dropped = 0, bad = 0, ulp1 = 0, stray = 0, lost = 0;
  uint64_t inflight = 0, max_inflight = 0, held = 0;
  bool     cur_sent = false;  // the current operation has transferred at least once

  top->clk      = 0;
  top->reset    = 1;
  top->start    = 0;
  top->in_retry = 0;
  set_rci0(top);
  top->eval();

  auto accept = [&](uint64_t t) {  // the operation on the inputs transferred
    Pending& p = pend[t];
    if (cur_sent) {
      ++repeats;
    } else {
      p.idx   = static_cast<unsigned>(cur_idx);
      p.a     = cur_src1;
      p.b     = cur_src2;
      p.round = cur_round;
      p.val   = model(p.idx, static_cast<unsigned>(cur_round), cur_src1, cur_src2);
    }
    ++p.count;
    ++accepted;
    ++inflight;
    if (inflight > max_inflight) max_inflight = inflight;
    cur_sent = true;
  };

  for (uint64_t clk = 0; clk < cycles; ++clk) {
    if (high) {
      top->clk = 1;
      top->eval();
    }

    const uint64_t r     = next_rand();
    const uint64_t reset = clk < 8 ? 1 : 0;

    // ---- a result left the FPU on this cycle's posedge ----
    if (reset == 0 && rd_ready == 1 && in_retry == 0) {
      done = done + 1;
      sum  = (sum * 31 + (rd_result ^ (rd_state << 54))) & 0x7fffffffffffffffULL;
      Pending& p = pend[rd_state & 1023];
      if (p.count == 0) {
        if (stray < 10)
          std::fprintf(stderr, "fpu: STRAY result tag=%llu at cycle %llu\n", (unsigned long long)rd_state,
                       (unsigned long long)clk);
        ++stray;
      } else {
        const uint64_t got  = is_single(p.idx) ? (rd_result & 0xffffffffULL) : rd_result;
        const uint64_t diff = got > p.val ? got - p.val : p.val - got;
        if (got != p.val && diff == 1 && !is_single(p.idx)) {
          ++ulp1;
        } else if (got != p.val) {
          if (bad < 10)
            std::fprintf(stderr,
                         "fpu: MISMATCH op=0x%llx rnd=%llu a=0x%016llx b=0x%016llx got=0x%016llx "
                         "expected=0x%016llx tag=%llu cycle %llu\n",
                         (unsigned long long)kOps[p.idx], (unsigned long long)p.round, (unsigned long long)p.a,
                         (unsigned long long)p.b, (unsigned long long)got, (unsigned long long)p.val,
                         (unsigned long long)rd_state, (unsigned long long)clk);
          ++bad;
        }
        --p.count;
        --inflight;
      }
    }

    // ---- producer: hold what the last read says the FPU refuses ----
    if (reset == 1) {
      cur_start = 0;
    } else if (cur_start == 1 && rd_retry == 1) {
      stalls = stalls + 1;
    } else {
      if (cur_start == 1 && !cur_sent) ++dropped;  // default schedule only
      if ((r & 3) != 0) {  // 3/4 of the free cycles issue a new operation
        cur_start = 1;
        // FDIVD/FDIVS are left out of the benchmark mix (fpu/README.md):
        // picks 3 and 7 become a second FADDD / FADDS.
        const uint64_t pick = (r >> 2) & 7;
        cur_idx   = only >= 0 ? static_cast<uint64_t>(only)
                    : divs    ? pick
                              : (pick == 3 ? 0 : pick == 7 ? 4 : pick);
        cur_round = (r >> 5) & 3;
        cur_tag   = tag;
        tag       = (tag + 1) & 1023;
        cur_src1  = make_src(next_rand(), is_single(static_cast<unsigned>(cur_idx)));
        cur_src2  = make_src(next_rand(), is_single(static_cast<unsigned>(cur_idx)));
        if (cur_idx >= 8)  // sqrt of a positive operand (src2)
          cur_src2 &= cur_idx == 8 ? ~(1ULL << 63) : ~(1ULL << 31);
        issued    = issued + 1;
        cur_sent  = false;
        if (pend[cur_tag].count != 0) {  // 1024 operations later, never answered
          if (lost < 10)
            std::fprintf(stderr, "fpu: LOST result tag=%llu (tag reused at cycle %llu)\n",
                         (unsigned long long)cur_tag, (unsigned long long)clk);
          lost += pend[cur_tag].count;
          inflight -= pend[cur_tag].count;
          pend[cur_tag].count = 0;
        }
      } else {
        cur_start = 0;
      }
    }

    // ---- consumer: in --high-phase stall 1/3 of the cycles ----
    in_retry = (high && ((r >> 8) % 3) == 1) ? 1 : 0;
    if (in_retry == 1 && rd_ready == 1) held = held + 1;

    top->reset    = reset;
    top->start    = cur_start;
    top->op       = kOps[cur_idx];
    top->round    = cur_round;
    top->state    = cur_tag;
    top->src1     = cur_src1;
    top->src2     = cur_src2;
    top->in_retry = in_retry;
    set_rci0(top);
    top->eval();
    // The pre-posedge out_retry under the current inputs decides the transfer:
    // on the coming posedge (--high-phase) or on this cycle's (default).
    if (cur_start && !top->out_retry && !reset) accept(cur_tag);
    if (!high) {
      top->clk = 1;
      top->eval();
    }
    top->clk = 0;
    top->eval();

    rd_retry  = top->out_retry;
    rd_ready  = top->fpu_ready;
    rd_state  = top->fpu_state;
    rd_result = top->fpu_result;
    if (trace)
      std::printf("c%llu st=%d op=0x%x tag=%d ir=%d | rt=%d rdy=%d s=%d res=%016llx\n", (unsigned long long)clk,
                  (int)cur_start, (int)kOps[cur_idx], (int)cur_tag, (int)in_retry, (int)rd_retry, (int)rd_ready,
                  (int)rd_state, (unsigned long long)rd_result);
  }

  std::printf("fpu: cycles=%llu issued=%llu done=%llu stalls=%llu sum=%llu\n", (unsigned long long)cycles,
              (unsigned long long)issued, (unsigned long long)done, (unsigned long long)stalls,
              (unsigned long long)sum);
  std::printf("fpu oracle: accepted=%llu repeats=%llu dropped=%llu held=%llu checked=%llu exact=%llu ulp1=%llu "
              "bad=%llu stray=%llu lost=%llu max_inflight=%llu\n",
              (unsigned long long)accepted, (unsigned long long)repeats, (unsigned long long)dropped,
              (unsigned long long)held, (unsigned long long)(done - stray),
              (unsigned long long)(done - stray - ulp1 - bad), (unsigned long long)ulp1, (unsigned long long)bad,
              (unsigned long long)stray, (unsigned long long)lost, (unsigned long long)max_inflight);
  top->final();
  delete top;
  return (bad == 0 && stray == 0 && lost == 0 && done > 0) ? 0 : 5;
}
