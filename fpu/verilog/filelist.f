// mascrtl fluid FPU (SCOORE fpu) + the retry-stage library it instantiates,
// leaves first. Paths are relative to this file (slang -F). Copies of
// mascrtl code/fpu/rtl and code/retry/rtl (BSD-3-Clause headers kept), fixed so
// every pipeline stage is a real fluid flop: fflop.v is livehd ware/fluid/fflop.v
// (the LGraph Fflop cell), stage.v instantiates it (no stage_flop_retry.v), and
// register.v takes its flop branch; dfuncs.h and scoore_fpu.h are `include'd, never compiled directly.
// Only --top fpu's cone is listed: fp_lead0_p0/p1, fp_shift0/1,
// fp_normalize_fix and fp_busy_generator_comb are not instantiated.
retry_common.v
scoore_fpu.v
fflop.v
stage.v
register.v
fp_op_predec.v
fp_propagate_nan_comb.v
fp_denorm.v
fp_lead0.v
fp_add64.v
fp_add64_post_comb.v
fp_mult64.v
fp_mult64_post_comb.v
fp_divider_selector_comb.v
fp_propagate_div.v
fp_div64_to_64.v
fp_divide_result_selector_comb.v
fp_div64.v
fp_div64_post_comb.v
fp_sqrt64.v
fp_sqrt64_post_comb.v
fp_result_queue.v
fp_ex.v
fp_normalize_fp.v
fp_normalize.v
fpu.v
