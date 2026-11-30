//==============================================================================
//      File:           $URL$
//      Version:        $Revision$
//      Author:         Jose Renau  (http://masc.cse.ucsc.edu/)
//                      Elnaz Ebrahimi
//      Copyright:      Copyright 2011 UC Santa Cruz
//==============================================================================

//==============================================================================
//      Section:        License
//==============================================================================
//      Copyright (c) 2011, Regents of the University of California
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
      This is the top level retry stage.

    lhdsuite fpu fix (2026-11-30): every stage is the fluid flop fflop.v
    (livehd ware/fluid/fflop.v, USE_SELF_W2R1, flop based, posedge q). The
    mascrtl original selected stage_flop_retry.v (negedge q and q_enable),
    which only behaves as a fluid flop when qRetry is stable from the posedge
    through the negedge; fp_div64's retry_div reads the denorm stage's own
    payload, so it was not. The re-clocking chain (rci/rco) is unused: rco is 0.

****************************************************************************/

import retry_common::*;

module stage
  #(parameter Size=1)
    (input   BoolType          clk
     ,input  BoolType          reset
     // Retry pipeline signals
     ,input  logic [Size-1:0]  din
     ,input  BoolType          dinValid
     ,output BoolType          dinRetry

     ,output logic [Size-1:0]  q
     ,input  BoolType          qRetry
     ,output BoolType          qValid
     //Re-clocking signals
     ,input  ReclkIOType    rci
     ,output ReclkIOType   rco
     );

  fflop #(.Size(Size)) stg
    (.clk      (clk)
    ,.reset    (reset)
    ,.clear    (1'b0)

    ,.din      (din)
    ,.dinValid (dinValid)
    ,.dinRetry (dinRetry)

    ,.q        (q)
    ,.qRetry   (qRetry)
    ,.qValid   (qValid)
    );

  assign rco = '0;

endmodule
