//==============================================================================
//      File:           $URL$
//      Version:        $Revision$
//      Author:         Jose Renau  (http://masc.cse.ucsc.edu/)
//                      John Burr
//      Copyright:      Copyright 2005-2008 UC Santa Cruz
//==============================================================================

//==============================================================================
//      Section:        License
//==============================================================================
//      Copyright (c) 2005-2008, Regents of the University of California
//      All rights reserved.
//
//      Redistribution and use in source and binary forms, with or without modification,
//      are permitted provided that the following conditions are met:
//
//              - Redistributions of source code must retain the above copyright notice,
//                      this list of conditions and the following disclaimer.
//              - Redistributions in binary form must reproduce the above copyright
//                      notice, this list of conditions and the following disclaimer
//                      in the documentation and/or other materials provided with the
//                      distribution.
//              - Neither the name of the University of California, Santa Cruz nor the
//                      names of its contributors may be used to endorse or promote
//                      products derived from this software without specific prior
//                      written permission.
//
//      THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
//      ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
//      WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
//      DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT OWNER OR CONTRIBUTORS BE LIABLE FOR
//      ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
//      (INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
//      LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
//      ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
//      (INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
//      SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.
//==============================================================================

/****************************************************************************
    Description:

****************************************************************************/

`include "dfuncs.h"
//`include "scoore.h"

`include "scoore_fpu.h"

import scoore_fpu::*;
import retry_common::*;

module fp_ex
  (input                               clk,
   input                               reset,

   // inputs
   input                               enable_add,
   input                               sub_rnd_flag,
   input                               enable_mult,
   input                               enable_div,
   input                               enable_misc,
   input                               enable_sqrt,
   
   input [`FP_PREDEC_BITS-1:0]         op_predec_add,
   input RoundType                     round_add,
   input [`FP_STATE_BITS-1:0]          state_add,
   input [`FP_EXP_BITS-1:0]            exp_add,
   input                               sign1_add,
   input [`FP_MAN_BITS-1:0]            man1_add,
   input                               sign2_add,
   input [`FP_MAN_BITS-1:0]            man2_add,
   
   input [`FP_PREDEC_BITS-1:0]         op_predec_mult,
   input RoundType                     round_mult,
   input [`FP_STATE_BITS-1:0]          state_mult,
   input [`FP_EXP_BITS-1:0]            exp_mult,
   input [`FP_EXP_BITS-1:0]            exp1_mult,
   input                               sign1_mult,
   input [`FP_MAN_BITS-1:0]            man1_mult,
   input [`FP_EXP_BITS-1:0]            exp2_mult,
   input                               sign2_mult,
   input [`FP_MAN_BITS-1:0]            man2_mult,
 
   input [`FP_PREDEC_BITS-1:0]         op_predec_div,
   input RoundType                     round_div,
   input [`FP_STATE_BITS-1:0]          state_div,
   input [`FP_EXP_BITS-1:0]            exp_div,
   input [`FP_EXP_BITS-1:0]            exp1_div,
   input                               sign1_div,
   input [`FP_MAN_BITS-1:0]            man1_div,
   input [`FP_EXP_BITS-1:0]            exp2_div,
   input                               sign2_div,
   input [`FP_MAN_BITS-1:0]            man2_div,

   input [`FP_PREDEC_BITS-1:0]         op_predec_sqrt,
   input RoundType                     round_sqrt,
   input                               sign2_sqrt,
   input [`FP_MAN_BITS-1:0]            man2_sqrt,
   input [`FP_EXP_BITS-1:0]            exp_sqrt,
   input [`FP_STATE_BITS-1:0]          state_sqrt,
   input                               sqrt_shift,

   input [`FP_PREDEC_BITS-1:0]         op_predec_misc,
   input RoundType                     round_misc,
   input [`FP_STATE_BITS-1:0]          state_misc,
   input [`FP_EXP_BITS-1:0]            exp_misc,
   input [`FP_EXP_BITS-1:0]            exp1_misc,
   input                               sign1_misc,
   input [`FP_MAN_BITS-1:0]            man1_misc,
   input [`FP_EXP_BITS-1:0]            exp2_misc,
   input                               sign2_misc,
   input [`FP_MAN_BITS-1:0]            man2_misc,

   input                               overflow_mult,
   input                               rshift_man_mult,      
   input                               overflow_div,
   input                               rshift_man_div,      
   input [6-1:0]                       denorm_exp1_m_exp2,

   input                               ex_retry,

   
   // outputs
   output [`FP_PREDEC_BITS-1:0]        ex_op_predec,
   output RoundType                    ex_round,
   output                              ex_sub_rnd_flag, 
   output                              ex_sign,
   output [`FP_EXP_BITS-1:0]           ex_exp,
   output [`FP_MAN_BITS-1:0]           ex_man,
   
   output [`FP_STATE_BITS-1:0]         ex_state,
   output                              ex_start,
   output                              ex_man_zero, 

   output                              retry_add,
   output                              retry_mult,
   output                              retry_div,
   output                              retry_sqrt,
   output                              retry_misc,

   //Retry Re-clocking IO signals
   input  ReclkIOType                  rci,
   output  ReclkIOType                 rco
  );
  ReclkIOType                  rco1;
  ReclkIOType                  rco2;
  ReclkIOType                  rco3;
  ReclkIOType                  rco4;
  ReclkIOType                  rco5;

  // compsl default clock = (posedge clk);

  // compsl assert always enable_add  -> (                !enable_mult && !enable_misc);
  // compsl assert always enable_mult -> (!enable_add                  && !enable_misc);
  // compsl assert always enable_misc -> (!enable_add  && !enable_mult);
  
  wire                                  addp_ready;
  wire [`FP_PREDEC_BITS-1:0]            addp_op_predec;
  wire [`FP_STATE_BITS-1:0]             addp_state;
  wire                                  sub_rnd_flag_ready;   
  RoundType                             addp_round;
  
  wire                                  addp_sign;
  wire [`FP_EXP_BITS-1:0]               addp_exp;
  wire [`FP_MAN_BITS-1:0]               addp_man;
  
  wire                                  add_ready;
  wire [`FP_PREDEC_BITS-1:0]            add_op_predec;
  wire [`FP_STATE_BITS-1:0]             add_state;
  RoundType                             add_round;
  
  wire                                  add_sign;
  wire [`FP_EXP_BITS-1:0]               add_exp;
  wire [`FP_MAN_BITS-1:0]               add_man;

  wire [`FP_PREDEC_BITS-1:0]            multp_op_predec;
  wire [`FP_STATE_BITS-1:0]             multp_state;
  RoundType                             multp_round;
  
  wire                                  multp_nan_ready;
  wire                                  multp_nan_fault; // FIXME: notify faults
  wire                                  multp_nan_sign;
  wire [`FP_EXP_BITS-1:0]               multp_nan_exp;
  wire [`FP_MAN_BITS-1:0]               multp_nan_man;
  
  wire                                  multp_op_ready;
  wire                                  multp_op_fault; // FIXME: notify faults
  wire                                  multp_op_sign;
  wire [`FP_EXP_BITS-1:0]               multp_op_exp;
  wire [`FP_MAN_BITS+1-1:0]             multp_op_man;
  
  wire                                  multp_rshift_man;
  
  wire                                  mult_ready;
  wire                                  mult_fault; // FIXME: notify faults
  wire [`FP_PREDEC_BITS-1:0]            mult_op_predec;
  wire [`FP_STATE_BITS-1:0]             mult_state;
  RoundType                             mult_round;

  wire                                  mult_sign;
  wire [`FP_EXP_BITS-1:0]               mult_exp;
  wire [`FP_MAN_BITS-1:0]               mult_man;
 
  wire [`FP_PREDEC_BITS-1:0]            divp_op_predec;
  wire [`FP_STATE_BITS-1:0]             divp_state;
  RoundType                             divp_round;
  
  wire [`FP_PREDEC_BITS-1:0]            divp_nan_op_predec;
  wire [`FP_STATE_BITS-1:0]             divp_nan_state;
  RoundType                             divp_nan_round;
  
  wire                                  divp_nan_ready;
  wire                                  divp_nan_fault;
  wire                                  divp_nan_sign;
  wire [`FP_EXP_BITS-1:0]               divp_nan_exp;
  wire [`FP_MAN_BITS-1:0]               divp_nan_man;
  
  wire                                  divp_op_ready;
  wire                                  divp_op_fault;
  wire                                  divp_op_sign;
  wire [`FP_EXP_BITS-1:0]               divp_op_exp;
  wire [`FP_MAN_BITS+1-1:0]             divp_op_man;
  
  wire                                  divp_rshift_man;

  wire                                  div_ready;
  wire                                  div_fault; // FIXME: notify faults
  wire [`FP_PREDEC_BITS-1:0]            div_op_predec;
  wire [`FP_STATE_BITS-1:0]             div_state;
  RoundType                             div_round;

  wire                                  div_sign;
  wire [`FP_EXP_BITS-1:0]               div_exp;
  wire [`FP_MAN_BITS-1:0]               div_man;      
  
  
 
  wire                                  sqrtp_sign;
  wire [`FP_EXP_BITS-1:0]               sqrtp_exp;
  wire [`FP_MAN_BITS-1:0]               sqrtp_man;
  wire                                  sqrtp_ready;
  wire [`FP_PREDEC_BITS-1:0]            sqrtp_op_predec;
  wire [`FP_STATE_BITS-1:0]             sqrtp_state;
  RoundType                             sqrtp_round;
  
  wire                                  sqrt_ready;
  wire [`FP_PREDEC_BITS-1:0]            sqrt_op_predec;
  wire [`FP_STATE_BITS-1:0]             sqrt_state;
  RoundType                             sqrt_round;
  
  wire                                  sqrt_sign;
  wire [`FP_EXP_BITS-1:0]               sqrt_exp;
  wire [`FP_MAN_BITS-1:0]               sqrt_man;
  
  //retries from res queue to units
  wire                                  res_retry_add; 
  wire                                  res_retry_mult; 
  wire                                  res_retry_sqrt; 
  wire                                  res_retry_div; 

`ifndef DELTA_ERROR_13
  fp_add64 addp (.rci(rci),.rco(rco1),.*);
`else
  fp_add64 addp (.rci(rci),.rco(rco1),.enable_add(~enable_add),.*);
`endif
  fp_add64_post_comb add (.*);

`ifndef DELTA_ERROR_15
  fp_mult64 multp (.rci(rco1),.rco(rco2),.*);
`else
  fp_mult64 multp (.rci(rco1),.rco(rco2),.res_retry_mult(~res_retry_mult),.*);
`endif
  fp_mult64_post_comb mult (.*);

  fp_div64 divp(.rci(rco2),.rco(rco3),.*);
  fp_div64_post_comb div(.*);
   
  fp_sqrt64 sqrtp(.rci(rco3),.rco(rco4),.*);
  fp_sqrt64_post_comb sqrt(.*);
   
  fp_result_queue queue(.rci(rco4),.rco(rco),.*);
   
endmodule
