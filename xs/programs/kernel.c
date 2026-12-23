// Exercise LLVM's strip-mined loop and scalar tail on an odd trip count.
void kernel(unsigned *restrict y, const unsigned *restrict x, unsigned n, unsigned scale) {
    for (unsigned i = 0; i != n; ++i)
        y[i] += scale * x[i];
}
