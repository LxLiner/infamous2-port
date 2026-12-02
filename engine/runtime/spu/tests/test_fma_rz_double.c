/* test_fma_rz_double.c -- (cpu-compat, 2026-11-30) the x86-64-v2 fused multiply-add (spu_helpers.h spu__xfma_rz,
 * native_jobs/cull_core.h NJ_FMA: in double, two lanes at a time) against vfmadd under the SPU/cull MXCSR
 * (round toward zero, FTZ, DAZ): result bits (NaN payloads aside) and the overflow/invalid flags. The double form
 * may flag invalid in addition (Inf*0 with a NaN addend); it must never miss one. 2026-11-30: 80 M lanes, 0 differ.
 *   clang-cl /O2 /arch:AVX2 /clang:-ffp-contract=off test_fma_rz_double.c && test_fma_rz_double.exe */
#include <immintrin.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
__attribute__((target("sse4.1"), noinline)) static __m128 dfma(__m128 a, __m128 b, __m128 c) {
    const __m128d lo = _mm_add_pd(_mm_mul_pd(_mm_cvtps_pd(a), _mm_cvtps_pd(b)), _mm_cvtps_pd(c));
    const __m128d hi = _mm_add_pd(_mm_mul_pd(_mm_cvtps_pd(_mm_movehl_ps(a, a)), _mm_cvtps_pd(_mm_movehl_ps(b, b))),
                                  _mm_cvtps_pd(_mm_movehl_ps(c, c)));
    return _mm_movelh_ps(_mm_cvtpd_ps(lo), _mm_cvtpd_ps(hi));
}
__attribute__((noinline)) static __m128 hfma(__m128 a, __m128 b, __m128 c) { return _mm_fmadd_ps(a, b, c); }
static uint64_t s = 88172645463325252ull;
static uint32_t rnd(void) { s ^= s << 13; s ^= s >> 7; s ^= s << 17; return (uint32_t)s; }
static uint32_t pick(void) {
    static const uint32_t edge[] = { 0, 0x80000000u, 0x00000001u, 0x007FFFFFu, 0x00800000u, 0x80800000u, 0x3F800000u,
                                     0x7F7FFFFFu, 0xFF7FFFFFu, 0x7F800000u, 0xFF800000u, 0x7FC00000u, 0x7F800001u,
                                     0x5F800000u, 0x1F800000u, 0x3F7FFFFFu, 0x00FFFFFFu };
    const uint32_t r = rnd();
    if ((r & 15) == 0) return edge[rnd() % (sizeof edge / 4)];
    if ((r & 15) == 1) return (rnd() & 0x80FFFFFFu) | ((uint32_t)(rnd() % 6) << 23);           /* tiny */
    if ((r & 15) == 2) return (rnd() & 0x80FFFFFFu) | ((uint32_t)(250 + rnd() % 5) << 23);     /* huge */
    if ((r & 15) == 3) return (rnd() & 0x80FFFFFFu) | ((uint32_t)(100 + rnd() % 56) << 23);    /* near cancel */
    return rnd();
}
int main(void) {
    const unsigned csr = (_mm_getcsr() & ~0x3Fu) | 0x6000u | 0x8000u | 0x0040u | 0x1F80u;
    long long n = 0, bad = 0, badf = 0, extra = 0;
    for (long long it = 0; it < 20000000; it++) {
        uint32_t a[4], b[4], c[4];
        for (int i = 0; i < 4; i++) { a[i] = pick(); b[i] = pick(); c[i] = pick(); }
        if ((it & 3) == 0) for (int i = 0; i < 4; i++) c[i] = (a[i] ^ b[i] ^ 0x80000000u) & 0x80000000u | (c[i] & 0x7FFFFFFFu);
        __m128 A, B, C; memcpy(&A, a, 16); memcpy(&B, b, 16); memcpy(&C, c, 16);
        _mm_setcsr(csr); __m128 r1 = hfma(A, B, C); const unsigned f1 = _mm_getcsr() & 0x9u;
        _mm_setcsr(csr); __m128 r2 = dfma(A, B, C); const unsigned f2 = _mm_getcsr() & 0x9u;
        _mm_setcsr(csr & ~0x3Fu);
        uint32_t x[4], y[4]; memcpy(x, &r1, 16); memcpy(y, &r2, 16);
        n += 4;
        for (int i = 0; i < 4; i++) {
            const int nan1 = (x[i] & 0x7F800000u) == 0x7F800000u && (x[i] & 0x7FFFFFu), nan2 = (y[i] & 0x7F800000u) == 0x7F800000u && (y[i] & 0x7FFFFFu);
            if (x[i] != y[i] && !(nan1 && nan2)) {   /* NaN payloads may differ: both paths treat any NaN lane as "redo exactly" */
                if (++bad <= 10) printf("DIFF a=%08X b=%08X c=%08X fma=%08X dbl=%08X\n", a[i], b[i], c[i], x[i], y[i]);
            }
        }
        if ((f1 & ~f2) && ++badf <= 10) printf("MISSED FLAG %X vs %X (a0=%08X b0=%08X c0=%08X)\n", f1, f2, a[0], b[0], c[0]);
        extra += (f2 & ~f1) != 0;
    }
    printf("test_fma_rz_double: %lld lanes, %lld differ, %lld flags missed, %lld extra invalid\n", n, bad, badf, extra);
    return bad || badf;
}
