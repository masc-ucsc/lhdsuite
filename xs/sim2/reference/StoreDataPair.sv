// Sweep register and memory offsets independently. The patched store
// unit also exposes an unmasked, register-aligned vector byte enable.
module StoreDataPair;
  bit [63:0] addr;
  bit [127:0] data, mask;
  bit [7:0] index, limit;
  bit [1:0] size;
  bit vm;
  wire [127:0] bits;
  wire [15:0] lanes;
  wire [7:0] next;
  wire valid;
  PyStoreData translated(.*);
  `ifdef VECTOR_PATCH
    wire [2:0] uop=(index<<size)>>4;
    wire [15:0] active;
    wire [127:0] source;
    VStdWrapper referenceUnit(
      .in_ex_0_valid(1'b1), .in_ex_0_bits_ctrl_opcode({9'h41,size,1'b0}),
      .in_ex_0_bits_ctrl_uopIdx(uop), .in_ex_0_bits_data_src_0(data),
      .in_ex_0_bits_data_vl(limit), .out_ex_0_bits_data_vstd_data(source),
      .out_ex_0_bits_data_vstd_activeBytes(active));
  `endif

  int count, aligned;
  initial begin
    for (int k=0; k<4; k++) begin
      size=k;
      for (int i=0; i<(128>>k); i++) begin
        index=i;
        for (int j=0; j<16; j+=(1<<k)) begin
          addr=64'h80000430+j;
          for (int n=0; n<=(128>>k); n++) begin
            int off, stop;
            bit [15:0] expected;
            limit=n;
            vm=j==0 || $urandom_range(1);
            data={$urandom,$urandom,$urandom,$urandom};
            mask={$urandom,$urandom,$urandom,$urandom};
            #1;
            off=(i<<k)%16;
            stop=i;
            expected=0;
            while (stop<n && ((stop-i)<<k)+off<16 && ((stop-i)<<k)+j<16) begin
              if (vm || mask[stop])
                for (int b=0; b<(1<<k); b++) expected[((stop-i)<<k)+b]=1;
              stop++;
            end
            if (valid!==expected[0] || lanes!==expected || next!==(i>=n ? n : stop) ||
                bits!==(data>>(8*off)))
              $fatal(1,"size %d index %d addr %h vl %d mask %h/%h next %d",k,i,addr,n,expected,lanes,next);
            count++;
            `ifdef VECTOR_PATCH
              if (j==0 && off==0) begin
                if (active!==lanes || source!==bits)
                  $fatal(1,"VSTD index %d vl %d sew %d mask %h/%h",i,n,k,active,lanes);
                aligned++;
              end
            `endif
          end
        end
      end
    end
    $display("PASS %0d store fragments and %0d patched VSTD comparisons",count,aligned);
    $finish;
  end
endmodule
