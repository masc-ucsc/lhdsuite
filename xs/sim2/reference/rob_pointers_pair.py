"""Wire all eight enqueue, dequeue and next-dequeue pointers to the stock wrappers."""


def bindings(destination="target", lanes=8, bits=8):
    py = [r".\priority (cond)", r".\exceptionPtr.value (exc)", r".\exceptionPtr.flag (excFlag)",
          r".\exceptionPtr.former (1'b1)", r".\redirect.valid (redirect)", r".\redirect.selfFlush (selfFlush)",
          r".\redirect.at.value (target)", r".\redirect.at.flag (flag)", r".\redirect.at.former (former)", ".*"]
    enq = [".clock", ".reset", ".in_allowEnqueue(allow)", ".in_hasBlockBackward(blocked)",
           ".in_redirect_valid(redirect)", ".in_redirect_bits_level(selfFlush)",
           f".in_redirect_bits_robIdx_value({destination})", ".in_redirect_bits_robIdx_flag(flag)",
           ".in_redirect_bits_robIdx_isFormer(former)"]
    deq = [".clock", ".reset", ".in_state({1'b0,!idle})", ".in_allowOnlyOneCommit(onlyOne)",
           ".in_hasNoSpecExec(noSpecExec)", ".in_blockCommit(blockCommit)", ".in_excp_state_valid(exception)",
           ".in_excp_state_bits_robIdx_value(exc)", ".in_excp_state_bits_robIdx_flag(excFlag)",
           ".in_excp_state_bits_replayInst(notCommit)", ".in_intrBitSetReg(interrupt)",
           ".in_interruptSafe(interruptSafe)"]
    for i in range(lanes):
        enq.append(f".in_enq_{i}(enqueue[{i}])")
        deq.extend([f".in_deq_v_{i}(valid[{i}])", f".in_deq_w_{i}(ready[{i}])",
                    f".in_hasCommitted_{i}(committed[{i}])"])
        for index, (pins, pp, stock) in enumerate([(enq, "enq", "ptrVec"), (deq, "deq", "ptrVec"),
                                                   (deq, "nextDeq", "nextPtrVec")]):
            for field, name, off, width in [("value", "value", 0, bits), ("flag", "flag", bits, 1),
                                            ("former", "isFormer", bits + 1, 1)]:
                part = f"[{(lanes*index + i)*(bits + 2) + off}+:{width}]"
                py.append(f".\\{pp}.{i}.{field} (ptr{part})")
                pins.append(f".out_{stock}_{i}_{name}(refPtr{part})")
    deq.extend(f".out_canCommitPriorityCond_{i}(refCond[{i}])" for i in range(lanes+1))
    return py, enq, deq


if __name__ == "__main__":
    py, enq, deq = bindings()
    print("""module RobPointersPair;
      bit clock, reset, allow, blocked, blockCommit, exception, idle, interrupt;
      bit interruptSafe, noSpecExec, notCommit, onlyOne;
      bit [7:0] committed, enqueue, ready, valid, exc, target;
      bit excFlag, redirect, selfFlush, flag, former;
      wire [8:0] cond, refCond;
      wire [239:0] ptr, refPtr;
      wire trap;
      int redirects, stalls, wraps;
    """)
    for name, pins in [("RobPointers port", py), ("RobEnqPtrWrapper producer", enq), ("RobDeqPtrWrapper consumer", deq)]:
        print(name + "(\n  " + ",\n  ".join(pins) + ");")
    print("""
      initial begin
        reset=1;
        repeat(3) begin #2;clock=1;#2;clock=0;end
        reset=0;
        for(int n=0;n<32768;n++) begin
          committed=(1<<refPtr[80+:3])-1;
          valid=$urandom | committed;
          ready=$urandom;
          if(n%4==0) begin valid=255; ready=255; end
          enqueue=$urandom; allow=$urandom; blocked=$urandom;
          onlyOne=$urandom_range(3)==0; idle=$urandom_range(7)!=0;
          blockCommit=$urandom_range(15)==0;
          interrupt=$urandom_range(15)==0; interruptSafe=$urandom; noSpecExec=$urandom;
          exception=$urandom_range(7)==0; notCommit=$urandom;
          exc=refPtr[80+:8]; excFlag=refPtr[88];
          redirect=$urandom_range(7)==0; selfFlush=$urandom;
          target=$urandom_range(159); flag=$urandom; former=$urandom;
          #1;
          if(ptr!==refPtr || cond!==refCond)
            $fatal(1,"pointer mismatch cycle %d: %h %h, priority %b vs %b",n,ptr,refPtr,cond,refCond);
          redirects+=redirect;
          stalls+=refPtr[80+:8]==refPtr[160+:8];
          wraps+=refPtr[88]!=refPtr[168];
          #1;clock=1;#2;clock=0;
        end
        $display("PASS RobPointersPair 32768 cycles, %d redirects, %d stalls, %d wraps",redirects,stalls,wraps);
        $finish;
      end
    endmodule
    """)
