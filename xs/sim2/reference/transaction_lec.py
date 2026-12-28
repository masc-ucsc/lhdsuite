"""Check the integrated fetch, dependency and CHI cuts against stock FIRRTL output."""
import argparse
import re
from pathlib import Path
import subprocess
HERE = Path(__file__).resolve().parent
XS = HERE.parents[1]


def way(rtl):
    name = 'ICacheWayLookup'
    sv = (rtl / (name + '.sv')).read_text()
    pins = {n: "1'b0" for n in re.findall(r'\binput\s+(?:\[\d+:\d+\]\s+)?(\w+)', sv)}
    pins.update(clock='clock', reset='reset', io_flush='flush',
                io_flushFromBpu_s3_valid='redirect', io_flushFromBpu_s3_bits_flag='cut[6]',
                io_flushFromBpu_s3_bits_value='cut[5:0]', io_write_valid='offer',
                io_write_bits_blocks_1_valid='pair', io_write_bits_exceptionEntry_itlbException_value="{2'b0,fault}",
                io_toMainPipe_ready='take', io_fromMainPipe_realTwoFetchValid='both',
                io_write_ready='ready', io_toMainPipe_valid='valid',
                io_toMainPipe_bits_wayLookupInfo_1_valid='dual')
    for i, ptr in enumerate(('first', 'second')):
        pins[f'io_write_bits_blocks_{i}_bits_ftqIdx_flag'] = ptr+'[6]'
        pins[f'io_write_bits_blocks_{i}_bits_ftqIdx_value'] = ptr+'[5:0]'
        pins[f'io_toMainPipe_bits_wayLookupInfo_{i}_bits_exceptionEntry_itlbException_value'] = f'fault{i}'
    wrapper = """module Ref(input clock,reset,flush,redirect,input [6:0] cut,first,second,
 input offer,pair,fault,take,both,output ready,valid,dual,output [1:0] exception);
wire [2:0] fault0,fault1;
assign exception={fault1[0],fault0[0]};
"""
    wrapper += name+' dut('+',\n'.join(f'.{k}({v})' for k, v in pins.items())+');\nendmodule\n'
    return sv+wrapper, HERE/'WayControl.prp', 'WayControl.WayControl'


def way_state(sv):
    """Strengthen the output relation with all queue pointer flops.

    The stock saved exception payload has one unconstrained input bit
    in this cut. It must be set whenever an exception is outstanding.
    """
    def mod(name, body):
        return re.sub(rf'module {name}\((.*?)\);(.*?)endmodule',
                      lambda m: body(m[1], m[2]), sv, count=1, flags=re.S)
    def ref(ports, body):
        names = ('readPtr', 'writePtr', 'tailFtqIdx', 'exceptionPtr')
        parts = [f'\\dut.{n}_{s} ' for n in names for s in ('flag', 'value')]
        parts += ['\\dut.exceptionEntry_valid ',
                  '\\dut.exceptionEntry_valid & \\dut.exceptionEntry_bits_itlbException_value [0]']
        return (f'module Ref({ports},relation); output [26:0] relation;\n{body}\n'
                'assign relation={' + ','.join(parts) + '};\nendmodule')
    def ptr(ports, body):
        return (f'module {name}({ports},output [26:0] relation);\n{body}\n'
                'assign relation={head,tail,last,saved,blocked,blocked};\nendmodule')
    def impl(ports, body):
        needle = name+' p('
        assert needle in body
        body = body.replace(needle, needle+'.relation(relation),')
        return f'module Dut({ports},output [26:0] relation);\n{body}\nendmodule'
    name = re.search(r'module (Pointers__\w+)\(', sv)[1]
    sv = mod('Ref', ref)
    sv = mod(name, ptr)
    return mod('Dut', impl)


def sat(args, out, ref, impl, top):
    """Check a sequential cut through the generated Verilog, with one reset edge."""
    impl_dir = out/'v'
    with (out/'compile.log').open('w') as f:
        subprocess.run([args.lhd, 'compile', impl, '--top', top, '--workdir', out/'build',
                        '--emit-dir', f'verilog:{impl_dir}/'], stdout=f, stderr=subprocess.STDOUT,
                       check=True)
    name = top.split('.')[-1]
    main = impl_dir/(top+'.v')
    files = [p for p in impl_dir.glob('*.v') if p != main and not p.name.startswith('cgen_')]
    body = main.read_text().replace(f'module {name}(', 'module Dut(')
    sv = '\n'.join([ref.read_text(), *(p.read_text() for p in files), body])
    (out/'dut.sv').write_text(way_state(sv) if args.induction else sv)
    # Elaborate parameterized memories before flattening. The default
    # cgen_memory_1rd_1wr parameters do not represent a 78 x 15 RAM.
    script = (f'read_verilog -DSYNTHESIS -sv -I{args.yosys.resolve()} dut.sv; '
              'hierarchy -check; proc; miter -equiv -make_outputs -flatten Ref Dut compare; '
              'hierarchy -top compare; opt; memory; opt; async2sync; opt; '
             )
    if args.induction:
        # Base from reset, then an arbitrary pair of related states
        # with unconstrained inputs and reset held inactive.
        step = 'sat -seq 2 -set in_reset 0 -prove-skip 1 -prove trigger 0 -verify '
        script += step+'-set-at 1 in_reset 1; '+step+'-set-at 1 trigger 0'
    else:
        script += (f'sat -seq {args.bound+1} -set in_reset 0 -set-at 1 in_reset 1 '
              '-show-inputs -show-outputs -prove-skip 1 -prove trigger 0 -verify -timeout 600')
    with (out/'log').open('w') as f:
        result = subprocess.run(['yosys', '-p', script], cwd=out, stdout=f, stderr=subprocess.STDOUT)
    return result.returncode


def run(args, name, prepare):
    sv, impl, top = prepare(args.rtl)
    out = args.work / name
    out.mkdir(parents=True, exist_ok=True)
    ref = out/'ref.sv'
    ref.write_text('`define SYNTHESIS\n'+sv)
    if name == 'way_trim':
        # Eliminate unobserved tag/data RAMs after tying off the refill.
        # The controller and stock I/O logic stay in the comparison.
        subprocess.run(['yosys', '-q', '-p', 'read_verilog -sv ref.sv; hierarchy -top Ref; proc; flatten; opt; clean -purge; write_verilog -noattr pruned.v'],
                       cwd=out, check=True)
        ref = out/'pruned.v'
    if args.yosys:
        result = sat(args, out, ref, impl, top)
        print(name, result, flush=True)
        return result
    cmd = ['timeout','600',args.lhd,'lec','--ref',ref,'--ref-top','Ref','--impl',impl,
           '--impl-top',top,'--workdir',out/'build','--result-json',out/'result.json',
           '--set','formal.engine=bmc','--set',f'formal.bound={args.bound}',
           '--set','formal.solver=cvc5','--set','formal.effort=proof']
    with (out/'log').open('w') as f:
        result = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT)
    print(name, result.returncode, flush=True)
    return result.returncode



def response_grant(rtl):
    """Exercise the full OpenLLC TxDat selector including stalled grants."""
    unit = (rtl / 'ResponseUnit.sv').read_text()
    name = re.search(r'(FastArbiter_\d+)\s+txdatArb\s*\(', unit)[1]
    sv = (rtl / (name + '.sv')).read_text()
    pins = {n: "1'b0" for n in re.findall(r'\binput\s+(?:\[\d+:\d+\]\s+)?(\w+)', sv)}
    assert sum(n.endswith('_valid') for n in pins) == 16
    for i in range(16):
        pins[f'io_in_{i}_valid'] = f'valid[{i}]'
    pins.update(clock='clock', reset='reset', io_out_ready='advance', io_out_valid='present', io_chosen='chosen')
    args = ',\n'.join(f'.{k}({v})' for k, v in pins.items())
    return sv + f"""
module Ref(input advance,clock,reset,input [15:0] valid,output [15:0] grant);
wire present;
wire [3:0] chosen;
{name} dut({args});
assign grant = present ? 16'b1 << chosen : 16'b0;
endmodule
""", HERE/'ChiControl.prp', 'ChiControl.ResponseGrant'


def home_decode(rtl):
    """OpenLLC MainPipe S3, with an ordinary request at the refill mux."""
    src = (rtl/'MainPipe_5.sv').read_text()
    body = ['module Ref(input [6:0] op,input peers,output [4:0] classes);',
            'wire [6:0] task_s3_bits_chiOpcode=op;',
            'wire peerRNs_hit_s3=peers, task_s3_bits_refillTask=0;']
    kinds = ['cleanReq', 'invalidReq', 'releaseReq', 'sharedReq', 'exclusiveReq']
    inputs = ['readNotSharedDirty', 'readUnique', 'makeUnique', 'writeBackFull',
              'evict', 'writeEvictOrEvict', 'makeInvalid', 'cleanInvalid', 'cleanShared']
    for name in inputs + kinds:
        body.append(re.search(rf'wire\s+{name}_s3\s*=[^;]+;', src)[0])
    body.append('assign classes={' + ','.join(k+'_s3' for k in kinds) + '};')
    return '\n'.join(body+['endmodule']), HERE/'HomeDecode.prp', 'HomeDecode.HomeDecode'


def stage4_classes(rtl):
    for line in home_decode(rtl)[0].splitlines()[1:]:
        if line.startswith('assign classes'):
            break
        yield line.replace('_s3', '_s4')


def home_flow(rtl):
    """MainPipe S4 slave reads, self installation, CompAck and response."""
    src = (rtl/'MainPipe_5.sv').read_text()
    body = ['module Ref(input [6:0] op,input peers,client,selfHit,selfDirty,replace,output [5:0] result);',
            'wire selfDirResp_s4_hit=selfHit, selfDirResp_s4_meta_dirty=selfDirty;',
            'wire clientsDirResp_s4_hit=client, snp_task_s4_replSnp=replace;',
            'wire task_s4_valid=1, io_refillReq_s4_valid, io_toMemUnit_alloc_s4_valid;',
            'wire io_toResponseUnit_alloc_s4_bits_state_w_compack;',
            # Select the read leg of the shared MemUnit port.
            'wire memWrite_s4=0;']
    body.extend(stage4_classes(rtl))
    for name in ['_stashOnceSharedRefill_s3_T_1', 'stashOnceShared_s3', 'stashMissRead_s4',
                 '_dataUnready_s4_T', 'comp_task_s4_resp', 'io_refillReq_s4_valid',
                 'io_toMemUnit_alloc_s4_valid', 'io_toResponseUnit_alloc_s4_bits_state_w_compack']:
        wire = re.search(rf'(?:wire|assign)\s+(?:\[2:0\]\s+)?{name}\s*=[^;]+;', src)[0]
        body.append(wire.replace('_s3', '_s4'))
    body.append('assign result={io_toMemUnit_alloc_s4_valid,io_refillReq_s4_valid,'
                '~io_toResponseUnit_alloc_s4_bits_state_w_compack,comp_task_s4_resp};')
    return '\n'.join(body+['endmodule']), HERE/'HomeFlow.prp', 'HomeFlow.HomeFlow'


def home_snoop(rtl):
    """MainPipe S4 with S3 classifications propagated through the pipeline."""
    src = (rtl/'MainPipe_5.sv').read_text()
    body = ['module Ref(input [6:0] op,input peers,single,selfHit,replace,output [6:0] result);',
            'wire clientsDirResp_s4_meta_0_valid=single, selfDirResp_s4_hit=selfHit;',
            'wire task_s4_valid=1, snp_task_s4_replSnp=replace;',
            'wire io_snoopTask_s4_valid, io_snoopTask_s4_bits_retToSrc;',
            'wire [6:0] io_snoopTask_s4_bits_chiOpcode;']
    body.extend(stage4_classes(rtl))
    for name in ['_memWrite_s4_T', 'request_snoop_s4', '_snp_task_s4_retToSrc_T_1',
                 '_snp_task_s4_chiOpcode_T_1', 'io_snoopTask_s4_valid',
                 'io_snoopTask_s4_bits_chiOpcode', 'io_snoopTask_s4_bits_retToSrc']:
        body.append(re.search(rf'(?:wire|assign)\s+(?:\[4:0\]\s+)?{name}\s*=[^;]+;', src)[0])
    body.append('assign result={io_snoopTask_s4_valid,io_snoopTask_s4_bits_retToSrc,io_snoopTask_s4_bits_chiOpcode[4:0]};')
    return '\n'.join(body+['endmodule']), HERE/'HomeSnoop.prp', 'HomeSnoop.HomeSnoop'


def dependency(rtl):
    """Extract a complete physical row of the stock integer busy table."""
    src = (rtl/'BusyTable.sv').read_text()
    body = ['module Ref(input [2:0] direct,input [5:0] prior,hit,input [35:0] sources,output [5:0] ages);']
    for i in range(6):
        body.append(f'wire tmp_{i}_1=hit[{i}];')
        for j in range(3):
            body.append(f'wire [1:0] io_wakeUpInt_{i}_bits_loadDependency_{j}=sources[{6*i+2*j}+:2];')
            body.append(re.search(rf'wire\s+\[1:0\]\s+shiftLoadDependency_{i}_{j}\s*=[^;]+;',src)[0])
    for j in range(3):
        body.append(f'wire _wakeupOHVec_1_WIRE_{j+6}=direct[{j}];')
        body.append(f'wire [1:0] loadDependency_1_{j}=prior[{2*j}+:2];')
    body.append(re.search(r'wire\s+_table_T_8\s*=[^;]+;',src)[0])
    section = src.split('if (_table_T_8) begin',1)[1].split('if (_table_T_14)',1)[0]
    for j in range(3):
        new, old = re.findall(rf'loadDependency_1_{j}\s*<=\s*([^;]+);',section)
        body.append(f'assign ages[{2*j}+:2]=_table_T_8 ? ({new}) : ({old});')
    return '\n'.join(body+['endmodule']), HERE/'Dependency.prp', 'Dependency.Dependency'



def capacity(rtl):
    src = (rtl/'TXREQ.sv').read_text()
    total = re.search(r'wire\s+\[4:0\]\s+_inflightCnt_T_27\s*=[^;]+;',src)[0]
    ports = ['module Ref(input [4:0] count,input [3:0] valid,requests,input pipeTask,output blocked,ready);',
             'wire [4:0] _queue_io_count=count; wire io_pipeReq_valid=pipeTask;']
    for i in range(4):
        p = f'io_pipeStatusVec_{i+1}_'
        ports += [f'wire {p}valid=valid[{i}]; wire {p}bits_mshrTask=requests[{i}]; wire [2:0] {p}bits_txChannel=1;']
    ports += [total, re.search(r'assign io_mshrReq_ready[^;]+;',src)[0].replace('io_mshrReq_ready','ready'),
              re.search(r'assign io_toReqArb_blockMSHRReqEntrance[^;]+;',src)[0].replace('io_toReqArb_blockMSHRReqEntrance','blocked'), 'endmodule']
    return '\n'.join(ports), HERE/'ChiControl.prp','ChiControl.Capacity'


def conflict(rtl):
    src = (rtl/'RXSNP.sv').read_text()
    equation = re.search(r'io_msInfo_0_valid & _replaceNestSnpMask_T & io_msInfo_0_bits_reqTag == task_tag[^,]+,',src)[0][:-1]
    ports = ['valid','sameSet','sameTag','first','aliasIn','probeAck','refill','releaseAck','freeing']
    for old,new in zip(['io_msInfo_0_valid','_replaceNestSnpMask_T','io_msInfo_0_bits_reqTag == task_tag',
                        *('io_msInfo_0_bits_'+k for k in ('w_grantfirst','aliasTask','w_rprobeacklast',
                                                         'blockRefill','w_releaseack','willFree'))],ports):
        assert old in equation
        equation = equation.replace(old,new)
    sv='module Ref(input '+','.join(ports)+',output hold); assign hold='+equation+'; endmodule'
    return sv,HERE/'ChiControl.prp','ChiControl.Conflict'


def link(module, top, ports, mapping):
    def cut(rtl):
        stock = (rtl/(module+'.sv')).read_text()
        body = ','.join(f'.io_{k}({v})' for k, v in mapping.items())
        return stock+f'\nmodule Ref(input clock,reset,{ports}); {module} dut(.clock(clock),.reset(reset),{body}); endmodule\n', XS/'cache/pyrope2/ChiLink.prp','ChiLink.'+top
    return cut


states = {'linkState_'+n:f'state[{i}]' for i,n in enumerate(('stop','activate','run','deactivate'))}
active = dict(states,linkactiveReq='request',linkactiveAck='ack')
credit = dict(linkCreditConsume='consume',linkCreditReturn='giveBack',lcrdv='lcrdv',linkCreditAvailable='available')
receive = dict(linkState_run='run',linkState_deactivate='deactivate',linkCreditProvide='provide',
               monitorCreditConsume='consume',monitorCreditReturn='giveBack',linkCreditReady='ready',monitorCreditFull='full',lcrdv='lcrdv')

def data(rtl):
    sv = (rtl/'RXDAT.sv').read_text()
    inputs = 'clock reset valid txn home opcode err resp dbid dataId trace data checkBits poison'
    outputs = 'notify slot last corrupt op node tag response errorPin traced write index bits mask'
    names = (inputs + ' ' + outputs).split()
    pins = re.findall(r'^  (input|output)\s+(\[\d+:0\])?\s*(\w+)',sv,re.M)
    # Follow the generated port list, verifying its order and widths.
    expected = ['clock','reset','io_out_valid'] + ['io_out_bits_'+s for s in
                'txnID homeNID opcode respErr resp dbID dataID traceTag data dataCheck poison'.split()]
    expected += ['io_in_valid','io_in_mshrId'] + ['io_in_respInfo_'+s for s in
                'last corrupt chiOpcode homeNID dbID resp respErr traceTag'.split()]
    expected += ['io_refillBufWrite_valid','io_refillBufWrite_bits_id','io_refillBufWrite_bits_data_data',
                 'io_refillBufWrite_bits_beatMask']
    assert [p[2] for p in pins] == expected and len(pins) == len(names)
    ports = ','.join(f'{kind} {width} {n}' for (kind,width,_),n in zip(pins,names))
    body = ','.join(f'.{pin}({n})' for pin,n in zip(expected,names))
    return sv+f'\nmodule Ref({ports}); RXDAT dut({body}); endmodule\n', XS/'cache/pyrope2/ChiReceive.prp','ChiReceive.Receive'


def retry(rtl):
    """Use the emitted MSHR flops with decoded RetryAck and TXREQ fire."""
    src = (rtl/'MSHR.sv').read_text()
    block = re.search(r'gotRetryAck\s*<=\s*_GEN_17[^;]+;\s+gotPCrdGrant\s*<=[^;]+;',src)[0]
    resp = re.search(r'assign io_pCrd_query_valid\s*=[^;]+;',src)[0].replace('io_pCrd_query_valid','query')
    clear = re.search(r'wire\s+_GEN_46\s*=[^;]+;',src)[0]
    ok = re.search(r'gotRetryAck & gotPCrdGrant',src)[0]
    body = f"""module Ref(input clock,reset,allocate,fire,original,ack,grant,output query,reissue);
wire io_alloc_valid=allocate, _weFire_T=fire, state_s_reissue=original, _GEN_17=ack, io_pCrd_grant=grant;
reg gotRetryAck, gotPCrdGrant;
{clear}
always @(posedge clock) begin
  if (reset) begin gotRetryAck <= 0; gotPCrdGrant <= 0; end
  else begin {block} end
end
{resp}
assign reissue={ok};
endmodule"""
    return body, XS/'cache/pyrope2/ChiRetry.prp','ChiRetry.Entry'

def response(rtl):
    stock = (rtl/'RXRSP.sv').read_text()
    return stock+"""
module Ref(input valid,input [10:0] src,input [11:0] txn,input [4:0] opcode,
 input [1:0] err,input [2:0] resp,input [11:0] dbid,input [3:0] kind,input trace,
 output notify,output [7:0] slot,output [6:0] op,output [10:0] node,output [11:0] tag,
 output [2:0] response,output [3:0] creditType,output [1:0] errorPin,output traced);
 RXRSP dut(valid,src,txn,opcode,err,resp,dbid,kind,trace,notify,slot,op,node,tag,response,creditType,errorPin,traced);
endmodule
""", XS/'cache/pyrope2/ChiCredit.prp', 'ChiCredit.RXRSP'


def credit_stage(depth):
    def cut(rtl):
        stock = (rtl/f'Queue{depth}_PCrdGranted.sv').read_text() + (rtl/f'ram_{depth}x15.sv').read_text()
        if depth == 78:
            # S1 assumes guaranteed space, so CIRCT makes ready internal.
            # Expose the actual wire without changing its driver.
            stock = re.sub(r'wire\s+io_enq_ready;', '', stock, count=1)
            stock = stock.replace('module Queue78_PCrdGranted(', 'module Queue78_PCrdGranted(output io_enq_ready,')
        sv = stock + f"""
module Ref(input clock,reset,valid,input [14:0] payload,input take,output ready,present,output [14:0] value);
wire [14:0] head;
Queue{depth}_PCrdGranted dut(.clock(clock),.reset(reset),.io_enq_ready(ready),.io_enq_valid(valid),
 .io_enq_bits_pCrdType(payload[14:11]),.io_enq_bits_srcID(payload[10:0]),.io_deq_ready(take),
 .io_deq_valid(present),.io_deq_bits_pCrdType(head[14:11]),.io_deq_bits_srcID(head[10:0]));
assign value=present ? head : 15'b0;
endmodule
"""
        if depth == 2:
            return sv, XS/'cache/pyrope2/ChiCredit.prp', 'ChiCredit.Queue'
        return sv, HERE/'ChiControl.prp', 'ChiControl.Stage2'
    return cut


def channel(rtl):
    """Stock active and credit controllers driving an independent 3-entry FIFO.

    There is no stock NoC in the one-hart elaboration. Model the external
    two-cycle data route with a shift queue and an immature tail bit.
    """
    controllers = []
    for name in ('tx', 'rx', 'credit', 'receive'):
        sv, _, _ = CASES[name](rtl)
        if name in ('credit', 'receive'):
            # Drive the monitors' state inputs from the same active
            # manager as each endpoint, including STOP and ACTIVATE.
            fields = ['stop', 'activate', 'run', 'deactivate'] if name == 'credit' else ['stop', 'activate']
            pins = ''.join(f'.io_linkState_{field}(state[{i}]),' for i, field in enumerate(fields))
            sv = sv.replace('module Ref(', 'module Ref(input [3:0] state,')
            sv = sv.replace('dut(.clock', 'dut(' + pins + '.clock')
        controllers.append(sv.replace('module Ref(', f'module Ref_{name}('))
    return '\n'.join(controllers) + """
module Ref(input clock,reset,offer,input [3:0] payload,input take,output present,ready,output [3:0] value);
wire request,ack,available,lcrdv,accept,full;
wire [3:0] ts,rs;
reg [1:0] freeSlots,used;
reg recent;
reg [3:0] first,second,third;
wire send=offer && ready, pop=present && take;
wire provide=(freeSlots!=0)||pop;
Ref_tx tx(clock,reset,ack,request,ts);
Ref_rx rx(clock,reset,request,ack,rs);
Ref_credit credit(ts,clock,reset,send,1'b0,lcrdv,available);
Ref_receive give(rs,clock,reset,rs[2],rs[3],provide,pop,1'b0,accept,full,lcrdv);
assign ready=ts[2] && available;
assign present=used>{1'b0,recent};
assign value=present?first:4'b0;
always @(posedge clock) begin
  if (reset) begin
    freeSlots<=3;
    used<=0;
    recent<=0;
    first<=0;
    second<=0;
    third<=0;
  end else begin
    freeSlots<=freeSlots+pop-(provide && accept);
    used<=used+send-pop;
    recent<=send;
    if (pop) begin first<=second; second<=third; end
    if (send) case (used-pop)
      0: first<=payload;
      1: second<=payload;
      2: third<=payload;
      default: ;
    endcase
  end
end
endmodule
""", HERE/'ChiControl.prp', 'ChiControl.Channel'


def slave(rtl):
    """Independent interface model for the external slave, absent from the stock core."""
    return """
module Ref(input clock,reset,input [1:0] req,input row,boot,write,dst,
           input [7:0] word,input bad,output [1:0] complete,output [7:0] data,output poison);
reg [2:0] s1,s2,s3;
reg [8:0] a,b;
assign complete=s3[2:1];
assign {poison,data}=|complete ? (s3[0]?b:a) : 9'h0;
always @(posedge clock) begin
  if(reset) begin
    s1<=0; s2<=0; s3<=0;
    a<=0; b<=0;
  end else begin
    s1<={req,row}; s2<=s1; s3<=s2;
    if(boot || write) begin
      if(dst) b<={bad && !boot,word};
      else a<={bad && !boot,word};
    end
  end
end
endmodule
""", HERE/'SlavePort.prp', 'SlavePort.SlavePort'


def acquire_perm(rtl):
    """Compare the S2 store predicate and port-zero acquire opcode across the pipe register."""
    source = (rtl / 'MainPipe.sv').read_text()
    queue = (rtl / 'MissQueue.sv').read_text()
    store = re.search(r'wire\s+_io_store_block_req_valid_T\s*=[^;]+;', source)[0]
    full = re.search(r'assign io_miss_req_bits_full_overwrite\s*=[^;]+;', source)[0]
    opcode = re.search(r'wire\s+\[3:0\]\s+demuxedPipeAcquires_0_0_bits_opcode\s*=[^;]+;', queue)[0]
    return f"""
module Ref(input [3:0] source,input [63:0] lanes,output [3:0] opcode);
wire [3:0] s2_req_source=source;
wire [63:0] s2_req_store_mask=lanes;
wire io_miss_req_bits_full_overwrite;
{store}
{full}
wire parallel_pipe_regs_0_req_full_overwrite=io_miss_req_bits_full_overwrite;
{opcode}
assign opcode=demuxedPipeAcquires_0_0_bits_opcode;
endmodule
""", HERE/'AcquirePerm.prp', 'AcquirePerm.AcquirePerm'


CASES = {
    'acquire_perm': acquire_perm,
    'slave': slave,
    'channel': channel,
    "response_grant": response_grant,
    'response': response, 'stage2': credit_stage(78), 'stage3': credit_stage(2),
    "home_decode": home_decode,
    "home_snoop": home_snoop,
    "home_flow": home_flow,
    "retry": retry,
    "data": data,
    'way': way, 'way_trim': way, 'dependency': dependency, 'capacity': capacity, 'conflict': conflict,
    'tx':link('CHILinkActiveManagerTX','Transmitter','input ack, output request,output [3:0] state',active),
    'rx':link('CHILinkActiveManagerRX','Receiver','input request,output ack,output [3:0] state',active),
    'credit':link('CHILinkCreditManagerTX','TxCredit','input consume,giveBack,lcrdv,output available',credit),
    'receive':link('CHILinkCreditManagerRX','RxCredit','input run,deactivate,provide,consume,giveBack,output ready,full,lcrdv',receive),
}
if __name__ == '__main__':
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('rtl', type=Path)
    p.add_argument('work', type=Path)
    p.add_argument('--lhd', default='lhd')
    p.add_argument('--bound', type=int, default=10)
    p.add_argument('--case', choices=CASES)
    p.add_argument('--yosys', type=Path, metavar='TECH_RTL',
                   help='run Yosys SAT on the emitted control or credit queue RTL')
    p.add_argument('--induction', action='store_true',
                   help='prove the WayLookup control relation by induction')
    args = p.parse_args()
    if args.induction and (args.case != 'way_trim' or not args.yosys):
        p.error('--induction requires --case way_trim and --yosys')
    if args.yosys and args.case not in ('channel', 'way_trim', 'stage2', 'stage3', 'slave'):
        p.error('--yosys requires --case channel, way_trim, stage2, stage3 or slave')
    raise SystemExit(int(any([run(args, n, fn) for n,fn in CASES.items() if args.case in (None,n)])))
