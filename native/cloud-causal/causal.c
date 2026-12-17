/* Bounded native backend for the existing coordinate-authoritative causal job.
 * Numerical rule is the existing RelationCloudCausalLanguage.js scalar order.
 * Packed coordinates use RelationCloudPagedGeometry.js's canonical codec.
 * Build through the existing platform builder with /fp:strict; no FMA or
 * reassociation. Tests compile only in owned ArtifactBudget scratch.
 * Host source/pose admission, cancellation and parent ACK are separate duties.
 */
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <math.h>
#include <stddef.h>
#define API __declspec(dllexport)
#ifndef GG_NATIVE_MAX_WORKERS
#define GG_NATIVE_MAX_WORKERS 9
#endif
#define GG_NATIVE_MAX_LAYERS 5
#if GG_NATIVE_MAX_WORKERS < 1 || GG_NATIVE_MAX_WORKERS > 9
#error Native row workers must remain bounded from one through nine
#endif
#ifndef GG_NATIVE_PROJECTED_ROWS
#define GG_NATIVE_PROJECTED_ROWS 1
#endif
static int shape(int ni, int no, int rank, int rows) {
  return ni > 0 && ni <= 4096 && no > 0 && no <= 4096 && rank >= 0 &&
         rank <= 1024 && rows > 0 && rows <= 256;
}
static int ggp_linear(const double *x, const double *w, double *y, int ni,
                      int no, int rank, int offset, int left, int right,
                      int rows, int wn) {
  if (!shape(ni, no, rank, rows) || offset < 0 || left < 0 || right < 0)
    return -1;
  if (rank) {
    if (left + no * rank > wn || right + ni * rank > wn)
      return -2;
    double z[1024];
    for (int t = 0; t < rows; t++) {
      for (int k = 0; k < rank; k++)
        z[k] = 0;
      // Only independent rank channels move inside. Each individual sum
      // retains its +0 start and the exact original ascending input order.
      for (int i = 0; i < ni; i++)
        for (int k = 0; k < rank; k++)
          z[k] += x[t * ni + i] * w[right + i * rank + k];
      for (int o = 0; o < no; o++) {
        double sum = 0;
        for (int k = 0; k < rank; k++)
          sum += z[k] * w[left + o * rank + k];
        y[t * no + o] = sum;
      }
    }
  } else {
    if (offset + ni * no > wn)
      return -2;
    for (int t = 0; t < rows; t++)
      for (int o = 0; o < no; o++) {
        double sum = 0;
        for (int i = 0; i < ni; i++)
          sum += x[t * ni + i] * w[offset + o * ni + i];
        y[t * no + o] = sum;
      }
  }
  return 0;
}
static int ggp_backward(const double *x, const double *dy, const double *w,
                        double *gradient, double *dx, int ni, int no, int rank,
                        int offset, int left, int right, int rows, int wn) {
  if (!shape(ni, no, rank, rows) || offset < 0 || left < 0 || right < 0)
    return -1;
  for (int i = 0; i < rows * ni; i++)
    dx[i] = 0;
  if (rank) {
    if (left + no * rank > wn || right + ni * rank > wn)
      return -2;
    double z[1024], dz[1024];
    for (int t = 0; t < rows; t++) {
      for (int k = 0; k < rank; k++)
        dz[k] = 0;
      for (int k = 0; k < rank; k++)
        z[k] = 0;
      for (int i = 0; i < ni; i++)
        for (int k = 0; k < rank; k++)
          z[k] += x[t * ni + i] * w[right + i * rank + k];
      for (int o = 0; o < no; o++) {
        double d = dy[t * no + o];
        int base = left + o * rank;
        for (int k = 0; k < rank; k++) {
          gradient[base + k] += d * z[k];
          dz[k] += d * w[base + k];
        }
      }
      for (int i = 0; i < ni; i++) {
        int base = right + i * rank;
        double sum = 0;
        for (int k = 0; k < rank; k++) {
          gradient[base + k] += x[t * ni + i] * dz[k];
          sum += dz[k] * w[base + k];
        }
        dx[t * ni + i] = sum;
      }
    }
  } else {
    if (offset + ni * no > wn)
      return -2;
    for (int t = 0; t < rows; t++)
      for (int o = 0; o < no; o++) {
        double d = dy[t * no + o];
        int base = offset + o * ni;
        for (int i = 0; i < ni; i++) {
          dx[t * ni + i] += d * w[base + i];
          gradient[base + i] += d * x[t * ni + i];
        }
      }
  }
  return 0;
}
static int ggp_rms(const double *x, const double *w, double *y, double *inverse,
                   int width, int offset, int rows) {
  if (width < 1 || width > 1024 || offset < 0 || rows < 1 || rows > 256)
    return -1;
  for (int t = 0; t < rows; t++) {
    double sum = 0;
    for (int i = 0; i < width; i++)
      sum += x[t * width + i] * x[t * width + i];
    double r = 1 / sqrt(sum / width + 1e-5);
    inverse[t] = r;
    for (int i = 0; i < width; i++)
      y[t * width + i] = x[t * width + i] * r * w[offset + i];
  }
  return 0;
}
static int ggp_attention_backward(const double *q, const double *k,
                                  const double *v, const double *p,
                                  const double *dy, const double *co,
                                  const double *si, double *dq, double *dk,
                                  double *dv, int width, int heads, int rows,
                                  int queryStart, int queryRows) {
  if (width < 1 || width > 1024 || heads < 1 || width % heads || rows < 1 ||
      rows > 256 || queryStart < 0 || queryRows < 1 ||
      queryStart + queryRows > rows)
    return -1;
  int head = width / heads;
  if (head % 2)
    return -1;
  for (int i = 0; i < queryRows * width; i++)
    dq[i] = 0;
  for (int i = 0; i < rows * width; i++)
    dk[i] = dv[i] = 0;
  double scale = 1 / sqrt((double)head), dp[256];
  for (int h = 0; h < heads; h++)
    for (int t = 0; t < queryRows; t++) {
      int pt = (h * queryRows + t) * rows, last = queryStart + t;
      double mean = 0;
      for (int s = 0; s <= last; s++) {
        double dot = 0;
        for (int i = 0; i < head; i++) {
          int out = t * width + h * head + i, key = s * width + h * head + i;
          dot += dy[out] * v[key];
          dv[key] += p[pt + s] * dy[out];
        }
        dp[s] = dot;
        mean += p[pt + s] * dot;
      }
      for (int s = 0; s <= last; s++) {
        double ds = p[pt + s] * (dp[s] - mean) * scale;
        for (int i = 0; i < head; i++) {
          int out = t * width + h * head + i, key = s * width + h * head + i;
          dq[out] += ds * k[key];
          dk[key] += ds * q[out];
        }
      }
    }
  for (int t = 0; t < queryRows; t++)
    for (int h = 0; h < heads; h++) {
      int base = t * width + h * head;
      for (int i = 0; i < head; i += 2) {
        int at = (queryStart + t) * (head / 2) + i / 2;
        double a = dq[base + i], b = dq[base + i + 1], c = co[at], s = si[at];
        dq[base + i] = a * c - b * s;
        dq[base + i + 1] = a * s + b * c;
      }
    }
  for (int t = 0; t < rows; t++)
    for (int h = 0; h < heads; h++) {
      int base = t * width + h * head;
      for (int i = 0; i < head; i += 2) {
        int at = t * (head / 2) + i / 2;
        double a = dk[base + i], b = dk[base + i + 1], c = co[at], s = si[at];
        dk[base + i] = a * c - b * s;
        dk[base + i + 1] = a * s + b * c;
      }
    }
  return 0;
}

#include <process.h>
#include <setjmp.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdlib.h>
#ifndef GG_NATIVE_SIMD_CODEC
#define GG_NATIVE_SIMD_CODEC 1
#endif
#ifndef GG_NATIVE_REUSE_REGISTERS
#define GG_NATIVE_REUSE_REGISTERS 1
#endif
// Doubles per register span, shared with nativeBatchCapacity in NativeClient.
#define GG_GRADIENT_TILE 8192
#if GG_NATIVE_SIMD_CODEC
#include <immintrin.h>
#include <intrin.h>
#endif
static bool simdCodecEnabled;
#ifndef GG_NATIVE_PROFILE
#define GG_NATIVE_PROFILE 0
#endif
#if GG_NATIVE_PROFILE
// Eight aggregate counters per bounded host job. Worker elapsed intervals can
// overlap; these sums must never be presented as additive whole-job latency.
static volatile LONG64 profileTicks[8];
#define PROFILE_ROW_LIMIT 256
#define PROFILE_ROW_FIELDS 12
typedef struct {
  uint64_t queued, start, done, consume;
  int group, slot, index, stage, scoring, tokens, answers, pending;
} ProfileRow;
static ProfileRow profileRows[PROFILE_ROW_LIMIT];
static int profileRowCount, profileRowDrops, profileGroupCount;
static uint64_t profileOrigin, profileDuration;
static uint64_t profileStart(void) {
  LARGE_INTEGER t;
  QueryPerformanceCounter(&t);
  return (uint64_t)t.QuadPart;
}
static void profileAdd(int kind, uint64_t start) {
  InterlockedAdd64(profileTicks + kind, (LONG64)(profileStart() - start));
}
#else
#define profileStart() 0
#define profileAdd(kind, start) ((void)0)
#endif
#include <string.h>
// Classification uses the same binary64 representation as the coordinate
// codec. Integer bits preserve every finite value and reject every NaN/Inf
// payload without a CRT call or a floating-point operation.
static __forceinline bool finiteD(double value) {
  uint64_t bits;
  memcpy(&bits, &value, sizeof(bits));
  return (bits & UINT64_C(0x7ff0000000000000)) != UINT64_C(0x7ff0000000000000);
}
typedef void *NE;
typedef void *NV;
typedef void *NI;
typedef NV (*ROW_CALLBACK_FN)(NE, NI);
typedef int (*NGET)(NE, NI, size_t *, NV *, NV *, void **);
typedef int (*NARR)(NE, NV, int *, size_t *, void **, NV *, size_t *);
typedef int (*NCREATE)(NE, const char *, size_t, ROW_CALLBACK_FN, void *, NV *);
typedef int (*NSET)(NE, NV, const char *, NV);
typedef int (*NGLOBAL)(NE, NV *);
typedef int (*NCALL)(NE, NV, NV, size_t, const NV *, NV *);
typedef int (*NTYPED)(NE, int, size_t, NV, size_t, NV *);
typedef int (*NNUMBER)(NE, double, NV *);
typedef int (*NISBUFFER)(NE, NV, bool *);
typedef int (*NBUFFER)(NE, NV, void **, size_t *);
typedef int (*NNEWBUFFER)(NE, size_t, void **, NV *);
typedef int (*NEQUAL)(NE, NV, NV, bool *);
typedef int (*NTYPE)(NE, NV, int *);
typedef int (*NTHROW)(NE, const char *, const char *);
typedef int (*NPENDING)(NE, bool *);
typedef int (*NCLEANUP)(NE, void (*)(void *), void *);
typedef int (*NINT32)(NE, NV, int32_t *);
typedef double (*V8MATH)(double);
static NGET ng;
static NARR na;
static NCREATE nc;
static NSET ns;
static NGLOBAL nGlobal;
static NCALL nCall;
static NTYPED nTyped;
static NNUMBER nNumber;
static NISBUFFER nIsBuffer;
static NBUFFER nBuffer;
static NNEWBUFFER nNewBuffer;
static NEQUAL nEqual;
static NTYPE nType;
static NTHROW nThrow;
static NPENDING nPending;
static NCLEANUP nCleanup;
static NINT32 nInt32;
static V8MATH v8Exp, v8Log;
typedef struct {
  int ni, no, rank, offset, left, right, gradient;
} Part;
typedef struct {
  double *x, *y, *inv;
  int rows;
} Norm;
typedef struct {
  Norm n1, n2;
  double *q, *k, *v, *p, *att, *h1, *gate, *up, *product, *sigmoid;
  int queryStart, queryRows;
} Block;
typedef struct RowPoolSlot RowPoolSlot;
typedef struct RowGroup RowGroup;
typedef struct {
  NE env;
  NV callback, global, workspace, workspaceValue;
  size_t workOffset, workCount, workBytes;
  double *work;
  void *allocs[256];
  void *batchAllocs[12];
  int batchAllocations;
  jmp_buf escape;
  int allocations, error;
  uint32_t *cells;
  uint32_t cellBaseWord;
  size_t cellLimit, cellCursor;
  size_t cellHighWater, rowBytes, peakRowBytes;
  size_t arenaCursor;
  size_t lastCellCount;
  uint64_t writes, reads, spanPasses, mathCalls, mathValues;
  uint64_t hostMathCallbacks;
  uint64_t stageWeightObservations;
  int width, heads, rows, wn, scoring;
  int groupCount, configBase, strategy, maskKind, headerSize;
  double learningRate, clipNorm;
  const unsigned char *gradientMask;
  uint32_t *packedOutput;
  uint32_t *sampleOutput;
  uint32_t *sampleCells;
  uint32_t sampleBaseWord, gradientWord;
  RowPoolSlot *poolSlot;
  RowGroup *rowGroup;
  int workerCount, trainWorkerCount, scoreWorkerCount;
  int parallelDomainGroups;
  int changedCoefficients, trainAfterRows;
  int gradientN, validationRows;
  int *gradientIndices;
  int partGradient[GG_NATIVE_MAX_LAYERS][7];
  size_t stageTransposeBytes, batchOperandBytes;
  bool directMath, intermediateTrain, tileGradients;
  int phase, lastPhase, stage, lastStage;
  double *co, *si, *ico, *isi;
  const double *stageWeights;
  double *stageTranspose;
} Run;
static int deferredMath(Run *r, double *values, size_t count, int operation);
static bool poolAborted(Run *r);
static void poolAllocation(Run *r, LONG64 bytes);
static double *arenaBuffer(Run *r, size_t count);
static void failRun(Run *r, int error) {
  r->error = error;
  longjmp(r->escape, 1);
}
static double *buf(Run *r, size_t n) {
  if (poolAborted(r))
    failRun(r, 50);
  if (r->allocations >= 256 || n > 1000000) {
    failRun(r, 1);
  }
  uint64_t began = profileStart();
  double *a = r->poolSlot ? arenaBuffer(r, n ? n : 1)
                          : (double *)calloc(n ? n : 1, sizeof(double));
  profileAdd(1, began);
  if (!a) {
    failRun(r, 2);
  }
  r->allocs[r->allocations++] = r->poolSlot ? 0 : a;
  r->rowBytes += (n ? n : 1) * sizeof(double);
  if (r->rowBytes > r->peakRowBytes)
    r->peakRowBytes = r->rowBytes;
  if (!r->poolSlot)
    poolAllocation(r, (LONG64)((n ? n : 1) * sizeof(double)));
  return a;
}
static uint32_t rsalt(uint32_t w, int axis) {
  uint32_t x = w + (uint32_t)(axis + 1) * 0x9e3779b1u;
  x ^= x >> 16;
  x *= 0x7feb352du;
  x ^= x >> 15;
  x *= 0x846ca68bu;
  x ^= x >> 16;
  return x & (axis == 2 ? 1023u : 2047u);
}
static uint32_t cell(uint32_t v, uint32_t w) {
  return (((v & 2047u) + rsalt(w, 0)) & 2047u) |
         (((((v >> 11) & 2047u) + rsalt(w, 1)) & 2047u) << 11) |
         ((((v >> 22) + rsalt(w, 2)) & 1023u) << 22);
}
static uint32_t uncell(uint32_t c, uint32_t w) {
  return ((c - rsalt(w, 0)) & 2047u) |
         (((((c >> 11) & 2047u) - rsalt(w, 1)) & 2047u) << 11) |
         ((((c >> 22) - rsalt(w, 2)) & 1023u) << 22);
}
#if GG_NATIVE_SIMD_CODEC
static bool detectAvx2Codec(void) {
  int info[4];
  __cpuid(info, 0);
  if (info[0] < 7)
    return false;
  __cpuidex(info, 1, 0);
  const int osxsave = 1 << 27, avx = 1 << 28;
  if ((info[2] & (osxsave | avx)) != (osxsave | avx) || (_xgetbv(0) & 6) != 6)
    return false;
  __cpuidex(info, 7, 0);
  return (info[1] & (1 << 5)) != 0;
}
// Every AVX2 instruction lives inside a guarded, non-inlined helper (and its
// inlined integer-only subexpressions). The translation unit keeps its normal
// x64 architecture flags; no unguarded AVX2 auto-vectorization is permitted.
static __forceinline __m256i salt8(__m256i words, int axis) {
  __m256i x = _mm256_add_epi32(
      words, _mm256_set1_epi32((int)((uint32_t)(axis + 1) * 0x9e3779b1u)));
  x = _mm256_xor_si256(x, _mm256_srli_epi32(x, 16));
  x = _mm256_mullo_epi32(x, _mm256_set1_epi32((int)0x7feb352du));
  x = _mm256_xor_si256(x, _mm256_srli_epi32(x, 15));
  x = _mm256_mullo_epi32(x, _mm256_set1_epi32((int)0x846ca68bu));
  x = _mm256_xor_si256(x, _mm256_srli_epi32(x, 16));
  return _mm256_and_si256(x, _mm256_set1_epi32(axis == 2 ? 1023 : 2047));
}
static __forceinline __m256i encode8(__m256i value, __m256i words) {
  const __m256i mask = _mm256_set1_epi32(2047), zmask = _mm256_set1_epi32(1023);
  __m256i x = _mm256_and_si256(
              _mm256_add_epi32(_mm256_and_si256(value, mask), salt8(words, 0)),
              mask),
          y = _mm256_and_si256(
              _mm256_add_epi32(
                  _mm256_and_si256(_mm256_srli_epi32(value, 11), mask),
                  salt8(words, 1)),
              mask),
          z = _mm256_and_si256(
              _mm256_add_epi32(_mm256_srli_epi32(value, 22), salt8(words, 2)),
              zmask);
  return _mm256_or_si256(
      x, _mm256_or_si256(_mm256_slli_epi32(y, 11), _mm256_slli_epi32(z, 22)));
}
static __forceinline __m256i decode8(__m256i value, __m256i words) {
  const __m256i mask = _mm256_set1_epi32(2047), zmask = _mm256_set1_epi32(1023);
  __m256i x = _mm256_and_si256(_mm256_sub_epi32(value, salt8(words, 0)), mask),
          y = _mm256_and_si256(
              _mm256_sub_epi32(
                  _mm256_and_si256(_mm256_srli_epi32(value, 11), mask),
                  salt8(words, 1)),
              mask),
          z = _mm256_and_si256(
              _mm256_sub_epi32(_mm256_srli_epi32(value, 22), salt8(words, 2)),
              zmask);
  return _mm256_or_si256(
      x, _mm256_or_si256(_mm256_slli_epi32(y, 11), _mm256_slli_epi32(z, 22)));
}
static __declspec(noinline) bool
encodeVerifyCells8(const void *source, uint32_t *cells, uint32_t word) {
  __m256i raw, observed;
  memcpy(&raw, source, sizeof(raw));
  const __m256i words = _mm256_add_epi32(
      _mm256_set1_epi32((int)word), _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7));
  __m256i encoded = encode8(raw, words);
  memcpy(cells, &encoded, sizeof(encoded));
  _ReadWriteBarrier();
  memcpy(&observed, cells, sizeof(observed));
  __m256i recovered = decode8(observed, words);
  bool equal = _mm256_movemask_epi8(_mm256_cmpeq_epi32(raw, recovered)) == -1;
  _mm256_zeroupper();
  return equal;
}
static __declspec(noinline) void encodeCells8(const void *source,
                                              uint32_t *cells, uint32_t word) {
  __m256i raw;
  memcpy(&raw, source, sizeof(raw));
  const __m256i words = _mm256_add_epi32(
      _mm256_set1_epi32((int)word), _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7));
  __m256i encoded = encode8(raw, words);
  memcpy(cells, &encoded, sizeof(encoded));
  _mm256_zeroupper();
}
static __declspec(noinline) void decodeCells8(const uint32_t *cells,
                                              void *target, uint32_t word) {
  __m256i observed;
  _ReadWriteBarrier();
  memcpy(&observed, cells, sizeof(observed));
  const __m256i words = _mm256_add_epi32(
      _mm256_set1_epi32((int)word), _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7));
  __m256i recovered = decode8(observed, words);
  memcpy(target, &recovered, sizeof(recovered));
  _mm256_zeroupper();
}
// Whole spans amortize calls/AVX transitions. Salts are pure address constants;
// each verification and operand observation still loads the physical cells.
static __forceinline __m256i encodeSalted(__m256i raw, __m256i sx,
                                         __m256i sy, __m256i sz) {
  __m256i mask = _mm256_set1_epi32(2047), zmask = _mm256_set1_epi32(1023);
  return _mm256_or_si256(
      _mm256_and_si256(_mm256_add_epi32(raw, sx), mask),
      _mm256_or_si256(
          _mm256_slli_epi32(_mm256_and_si256(
              _mm256_add_epi32(_mm256_srli_epi32(raw, 11), sy), mask), 11),
          _mm256_slli_epi32(_mm256_and_si256(
              _mm256_add_epi32(_mm256_srli_epi32(raw, 22), sz), zmask), 22)));
}
static __forceinline __m256i decodeSalted(__m256i raw, __m256i sx,
                                         __m256i sy, __m256i sz) {
  __m256i mask = _mm256_set1_epi32(2047), zmask = _mm256_set1_epi32(1023);
  return _mm256_or_si256(
      _mm256_and_si256(_mm256_sub_epi32(raw, sx), mask),
      _mm256_or_si256(
          _mm256_slli_epi32(_mm256_and_si256(
              _mm256_sub_epi32(_mm256_srli_epi32(raw, 11), sy), mask), 11),
          _mm256_slli_epi32(_mm256_and_si256(
              _mm256_sub_epi32(_mm256_srli_epi32(raw, 22), sz), zmask), 22)));
}
static __declspec(noinline) int geometrySpan(double *values, uint32_t *cells,
                                            uint32_t word, size_t count) {
  const __m256i offsets = _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7),
                exponent = _mm256_set1_epi64x(0x7ff0000000000000LL);
  int error = 0;
  for (size_t i = 0; i + 4 <= count; i += 4) {
    __m256i raw, observed;
    memcpy(&raw, values + i, sizeof(raw));
    if (_mm256_movemask_epi8(_mm256_cmpeq_epi64(
            _mm256_and_si256(raw, exponent), exponent))) {
      error = 4;
      break;
    }
    __m256i words = _mm256_add_epi32(
        _mm256_set1_epi32((int)(word + i * 2)), offsets),
            sx = salt8(words, 0), sy = salt8(words, 1), sz = salt8(words, 2),
            encoded = encodeSalted(raw, sx, sy, sz);
    memcpy(cells + i * 2, &encoded, sizeof(encoded));
    _ReadWriteBarrier();
    memcpy(&observed, cells + i * 2, sizeof(observed));
    __m256i verified = decodeSalted(observed, sx, sy, sz);
    if (_mm256_movemask_epi8(_mm256_cmpeq_epi32(raw, verified)) != -1) {
      error = 5;
      break;
    }
    _ReadWriteBarrier();
    memcpy(&observed, cells + i * 2, sizeof(observed));
    __m256i recovered = decodeSalted(observed, sx, sy, sz);
    memcpy(values + i, &recovered, sizeof(recovered));
  }
  _mm256_zeroupper();
  return error;
}
static __declspec(noinline) void persistSpan(const double *values,
                                             uint32_t *cells, uint32_t word,
                                             int count) {
  for (int i = 0; i + 4 <= count; i += 4) {
    __m256i raw;
    memcpy(&raw, values + i, sizeof(raw));
    __m256i words = _mm256_add_epi32(_mm256_set1_epi32((int)(word + i * 2)),
        _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7)), encoded = encode8(raw, words);
    memcpy(cells + i * 2, &encoded, sizeof(encoded));
  }
  _mm256_zeroupper();
}
static __declspec(noinline) void observeSpan(const uint32_t *cells,
                                             double *values, uint32_t word,
                                             int count) {
  for (int i = 0; i + 4 <= count; i += 4) {
    __m256i raw;
    _ReadWriteBarrier();
    memcpy(&raw, cells + i * 2, sizeof(raw));
    __m256i words = _mm256_add_epi32(_mm256_set1_epi32((int)(word + i * 2)),
        _mm256_setr_epi32(0, 1, 2, 3, 4, 5, 6, 7)), decoded = decode8(raw, words);
    memcpy(values + i, &decoded, sizeof(decoded));
  }
  _mm256_zeroupper();
}
static __declspec(noinline) bool finiteSpanAvx2(const double *values,
                                               size_t count) {
  const __m256i exponent = _mm256_set1_epi64x(0x7ff0000000000000LL);
  bool finite = true;
  size_t i = 0;
  for (; i + 4 <= count; i += 4) {
    __m256i bits;
    memcpy(&bits, values + i, sizeof(bits));
    if (_mm256_movemask_epi8(_mm256_cmpeq_epi64(
            _mm256_and_si256(bits, exponent), exponent))) {
      finite = false;
      break;
    }
  }
  _mm256_zeroupper();
  for (; finite && i < count; i++)
    finite = finiteD(values[i]);
  return finite;
}
#endif
static bool finiteSpan(const double *values, size_t count) {
#if GG_NATIVE_SIMD_CODEC
  if (simdCodecEnabled && count >= 4)
    return finiteSpanAvx2(values, count);
#endif
  for (size_t i = 0; i < count; i++)
    if (!finiteD(values[i]))
      return false;
  return true;
}
static void geo(Run *r, double *a, size_t n) {
  uint64_t began = profileStart();
  if (poolAborted(r))
    failRun(r, 50);
  if (r->error)
    return;
  if (!n)
    return;
  // Every geo operand has completed its fresh observation before returning.
  // The final row gradient is the only delayed operand and is consumed before
  // the owning physical slot can run another row. Domain means live outside
  // this reduced register range. The append-only control remains selectable
  // for exact numerical and bounded performance comparisons in test builds.
  size_t first = GG_NATIVE_REUSE_REGISTERS ? 0 : r->cellCursor;
  if (n * 2 > r->cellLimit - first) {
    failRun(r, 3);
  }
  r->cellCursor = first + n * 2;
  if (r->cellCursor > r->cellHighWater)
    r->cellHighWater = r->cellCursor;
  r->spanPasses++;
  r->lastPhase = r->phase;
  r->lastStage = r->stage;
  r->sampleCells = r->cells;
  r->sampleBaseWord = r->cellBaseWord;
  size_t encoded = 0;
#if GG_NATIVE_SIMD_CODEC
  if (simdCodecEnabled) {
    int error = geometrySpan(a, r->cells + first,
                             r->cellBaseWord + (uint32_t)first, n);
    if (error)
      failRun(r, error);
    encoded = n / 4 * 4;
  }
#endif
  for (size_t i = encoded; i < n; i++) {
    if (!finiteD(a[i])) {
      failRun(r, 4);
    }
    uint32_t u[2];
    memcpy(u, a + i, 8);
    for (int j = 0; j < 2; j++) {
      uint32_t local = (uint32_t)(first + 2 * i + j),
               w = r->cellBaseWord + local;
      r->cells[local] = cell(u[j], w);
      if (uncell(r->cells[local], w) != u[j]) {
        failRun(r, 5);
      }
    }
  }
  r->writes += n * 2;
  size_t decoded = encoded;
  for (size_t i = decoded; i < n; i++) {
    uint32_t u[2];
    for (int j = 0; j < 2; j++) {
      uint32_t local = (uint32_t)(first + 2 * i + j),
               w = r->cellBaseWord + local;
      u[j] = uncell(r->cells[local], w);
    }
    memcpy(a + i, u, 8);
  }
  r->reads += n * 2;
  profileAdd(r->poolSlot ? 0 : 7, began);
}
static void observeD(const uint32_t *cells, int base, double *x, int n,
                     uint32_t cellBaseWord, bool worker);
static void gradientSpan(Run *r, double *values, int count) {
  if (!r->tileGradients) {
    geo(r, values, count);
    return;
  }
  // Keep the domain accumulators resident. A domain worker consumes its
  // own row, so it can observe each part before reusing its private cells.
  // No summation, clipping or update happens until all parts are observed.
  for (int first = 0; first < count; first += GG_GRADIENT_TILE) {
    int n = count - first;
    if (n > GG_GRADIENT_TILE)
      n = GG_GRADIENT_TILE;
    geo(r, values + first, n);
    if (r->poolSlot) {
      observeD(r->cells, 0, values + first, n, r->cellBaseWord, true);
      r->reads += (uint64_t)n * 2;
    }
  }
}
static int hostMathSpan(Run *r, double *a, size_t n, int op) {
  uint64_t began = profileStart();
  if (r->error)
    return 0;
  if (n > r->workCount) {
    r->error = 6;
    return 0;
  }
  if (a != r->work)
    memcpy(r->work, a, n * 8);
  NV args[2], ret;
  if (nNumber(r->env, (double)op, &args[0]) ||
      nTyped(r->env, 8, n, r->workspace, r->workOffset, &args[1]) ||
      nCall(r->env, r->global, r->callback, 2, args, &ret)) {
    r->error = 7;
    return 0;
  }
  r->hostMathCallbacks++;
  // The host callback may throw, transfer, detach or resize its own buffers.
  // Reacquire the intrinsic view before reading any borrowed address again.
  int type;
  size_t length, offset, bytes;
  void *data, *bufferData;
  NV buffer;
  bool same;
  if (na(r->env, r->workspaceValue, &type, &length, &data, &buffer, &offset) ||
      type != 8 || length != r->workCount || data != r->work ||
      offset != r->workOffset || nEqual(r->env, buffer, r->workspace, &same) ||
      !same || nBuffer(r->env, buffer, &bufferData, &bytes) ||
      bytes != r->workBytes) {
    r->error = 46;
    return 0;
  }
  if (a != r->work)
    memcpy(a, r->work, n * 8);
  if (n) {
    r->mathCalls++;
    r->mathValues += n;
  }
  if (!finiteSpan(a, n)) {
    r->error = 47;
    return 0;
  }
  profileAdd(5, began);
  return 1;
}
static int mathspan(Run *r, double *a, size_t n, int op) {
  if (r->directMath) {
    V8MATH operation = op == 0 ? v8Exp : v8Log;
    if (!operation || poolAborted(r))
      failRun(r, 50);
    for (size_t i = 0; i < n; i++) {
      a[i] = operation(a[i]);
      if (!finiteD(a[i]))
        failRun(r, 47);
    }
    r->mathCalls++;
    r->mathValues += n;
    return 1;
  }
  if (r->poolSlot)
    return deferredMath(r, a, n, op);
  if (!hostMathSpan(r, a, n, op))
    failRun(r, r->error);
  return 1;
}
static Part dense(int ni, int no, int *off) {
  Part p = {ni, no, 0, *off, 0, 0, 1};
  *off += ni * no;
  return p;
}
static Part factor(int ni, int no, int rank, int *off) {
  if (!rank)
    return dense(ni, no, off);
  if (rank > ni)
    rank = ni;
  if (rank > no)
    rank = no;
  Part p = {ni, no, rank, *off, *off, *off + no * rank, 1};
  *off += (ni + no) * rank;
  return p;
}
static void transposePart(const double *w, double *target, Part p) {
  if (!p.rank) {
    for (int i = 0; i < p.ni; i++)
      for (int o = 0; o < p.no; o++)
        target[p.offset + i * p.no + o] = w[p.offset + o * p.ni + i];
  } else {
    for (int k = 0; k < p.rank; k++) {
      for (int o = 0; o < p.no; o++)
        target[p.left + k * p.no + o] = w[p.left + o * p.rank + k];
      for (int i = 0; i < p.ni; i++)
        target[p.right + k * p.ni + i] = w[p.right + i * p.rank + k];
    }
  }
}
// Transposes are derived, bounded operands of this immutable packed stage.
// They expire with the job; no decoded parameter observation survives it.
static void transposeStage(Run *r, const int32_t *c) {
  if (!r->stageTranspose)
    return;
  int off = 0, D = c[0], F = c[3], rank = c[4];
  transposePart(r->stageWeights, r->stageTranspose, dense(D, 258, &off));
  for (int b = 0; b < c[1]; b++) {
    off += D;
    for (int j = 0; j < 4; j++)
      transposePart(r->stageWeights, r->stageTranspose,
                    factor(D, D, rank, &off));
    off += D;
    transposePart(r->stageWeights, r->stageTranspose, factor(D, F, rank, &off));
    transposePart(r->stageWeights, r->stageTranspose, factor(D, F, rank, &off));
    transposePart(r->stageWeights, r->stageTranspose, factor(F, D, rank, &off));
  }
}
#if GG_NATIVE_SIMD_CODEC
// Each SIMD lane is one independent scalar accumulator. Neither reductions
// nor multiply/add operations are reassociated or contracted into FMA.
static __forceinline void orderedProjection(const double *values,
    const double *weights, double *out, int width, int count) {
  int o = 0;
  for (; o + 32 <= count; o += 32) {
    __m256d a = _mm256_setzero_pd(), b = _mm256_setzero_pd(),
            c = _mm256_setzero_pd(), d = _mm256_setzero_pd(),
            e = _mm256_setzero_pd(), f = _mm256_setzero_pd(),
            g = _mm256_setzero_pd(), h = _mm256_setzero_pd();
    for (int k = 0; k < width; k++) {
      const double *w = weights + k * count + o;
      __m256d x = _mm256_set1_pd(values[k]);
      a = _mm256_add_pd(a, _mm256_mul_pd(x, _mm256_loadu_pd(w)));
      b = _mm256_add_pd(b, _mm256_mul_pd(x, _mm256_loadu_pd(w + 4)));
      c = _mm256_add_pd(c, _mm256_mul_pd(x, _mm256_loadu_pd(w + 8)));
      d = _mm256_add_pd(d, _mm256_mul_pd(x, _mm256_loadu_pd(w + 12)));
      e = _mm256_add_pd(e, _mm256_mul_pd(x, _mm256_loadu_pd(w + 16)));
      f = _mm256_add_pd(f, _mm256_mul_pd(x, _mm256_loadu_pd(w + 20)));
      g = _mm256_add_pd(g, _mm256_mul_pd(x, _mm256_loadu_pd(w + 24)));
      h = _mm256_add_pd(h, _mm256_mul_pd(x, _mm256_loadu_pd(w + 28)));
    }
    _mm256_storeu_pd(out + o, a); _mm256_storeu_pd(out + o + 4, b);
    _mm256_storeu_pd(out + o + 8, c); _mm256_storeu_pd(out + o + 12, d);
    _mm256_storeu_pd(out + o + 16, e); _mm256_storeu_pd(out + o + 20, f);
    _mm256_storeu_pd(out + o + 24, g); _mm256_storeu_pd(out + o + 28, h);
  }
  for (; o + 16 <= count; o += 16) {
    __m256d a = _mm256_setzero_pd(), b = _mm256_setzero_pd(),
            c = _mm256_setzero_pd(), d = _mm256_setzero_pd();
    for (int k = 0; k < width; k++) {
      const double *w = weights + k * count + o;
      __m256d x = _mm256_set1_pd(values[k]);
      a = _mm256_add_pd(a, _mm256_mul_pd(x, _mm256_loadu_pd(w)));
      b = _mm256_add_pd(b, _mm256_mul_pd(x, _mm256_loadu_pd(w + 4)));
      c = _mm256_add_pd(c, _mm256_mul_pd(x, _mm256_loadu_pd(w + 8)));
      d = _mm256_add_pd(d, _mm256_mul_pd(x, _mm256_loadu_pd(w + 12)));
    }
    _mm256_storeu_pd(out + o, a); _mm256_storeu_pd(out + o + 4, b);
    _mm256_storeu_pd(out + o + 8, c); _mm256_storeu_pd(out + o + 12, d);
  }
  for (; o + 8 <= count; o += 8) {
    __m256d a = _mm256_setzero_pd(), b = _mm256_setzero_pd();
    for (int k = 0; k < width; k++) {
      const double *w = weights + k * count + o;
      __m256d x = _mm256_set1_pd(values[k]);
      a = _mm256_add_pd(a, _mm256_mul_pd(x, _mm256_loadu_pd(w)));
      b = _mm256_add_pd(b, _mm256_mul_pd(x, _mm256_loadu_pd(w + 4)));
    }
    _mm256_storeu_pd(out + o, a); _mm256_storeu_pd(out + o + 4, b);
  }
  for (; o + 4 <= count; o += 4) {
    __m256d sum = _mm256_setzero_pd();
    for (int k = 0; k < width; k++)
      sum = _mm256_add_pd(sum, _mm256_mul_pd(_mm256_set1_pd(values[k]),
                              _mm256_loadu_pd(weights + k * count + o)));
    _mm256_storeu_pd(out + o, sum);
  }
  for (; o < count; o++) {
    double sum = 0;
    for (int k = 0; k < width; k++)
      sum += values[k] * weights[k * count + o];
    out[o] = sum;
  }
}
static __declspec(noinline) int linearSpan(const double *x, const double *w,
    const double *wt, double *y, Part p, int rows, int wn) {
  if (!shape(p.ni, p.no, p.rank, rows) || p.rank > 64 || p.offset < 0 || p.left < 0 ||
      p.right < 0 || (p.rank ? p.left + p.no * p.rank > wn ||
      p.right + p.ni * p.rank > wn : p.offset + p.ni * p.no > wn))
    return -1;
  double z[64];
  for (int t = 0; t < rows; t++) {
    if (p.rank)
      orderedProjection(x + t * p.ni, w + p.right, z, p.ni, p.rank);
    int width = p.rank ? p.rank : p.ni,
        base = p.rank ? p.left : p.offset;
    const double *values = p.rank ? z : x + t * p.ni;
    orderedProjection(values, wt + base, y + t * p.no, width, p.no);
  }
  _mm256_zeroupper();
  return 0;
}
static __declspec(noinline) int backwardSpan(const double *x, const double *dy,
    const double *w, const double *wt, double *gradient, double *dx, Part p,
    int rows, int wn, bool inputOnly) {
  if (!shape(p.ni, p.no, p.rank, rows) || p.rank > 64 || p.offset < 0 || p.left < 0 ||
      p.right < 0 || (p.rank ? p.left + p.no * p.rank > wn ||
      p.right + p.ni * p.rank > wn : p.offset + p.ni * p.no > wn))
    return -1;
  memset(dx, 0, (size_t)rows * p.ni * sizeof(double));
  double z[64], dz[64];
  for (int t = 0; t < rows; t++) {
    if (p.rank) {
      if (!inputOnly)
        orderedProjection(x + t * p.ni, w + p.right, z, p.ni, p.rank);
      orderedProjection(dy + t * p.no, w + p.left, dz, p.no, p.rank);
      if (!inputOnly) for (int o = 0; o < p.no; o++) {
        double d = dy[t * p.no + o];
        __m256d value = _mm256_set1_pd(d);
        int k = 0, base = p.left + o * p.rank;
        for (; k + 4 <= p.rank; k += 4) {
          _mm256_storeu_pd(gradient + base + k, _mm256_add_pd(
                _mm256_loadu_pd(gradient + base + k),
                _mm256_mul_pd(value, _mm256_loadu_pd(z + k))));
        }
        for (; k < p.rank; k++) {
          gradient[base + k] += d * z[k];
        }
      }
      if (!inputOnly)
        for (int i = 0; i < p.ni; i++) {
          int k = 0, base = p.right + i * p.rank;
          __m256d value = _mm256_set1_pd(x[t * p.ni + i]);
          for (; k + 4 <= p.rank; k += 4)
            _mm256_storeu_pd(gradient + base + k, _mm256_add_pd(
                _mm256_loadu_pd(gradient + base + k),
                _mm256_mul_pd(value, _mm256_loadu_pd(dz + k))));
          for (; k < p.rank; k++)
            gradient[base + k] += x[t * p.ni + i] * dz[k];
        }
      orderedProjection(dz, wt + p.right, dx + t * p.ni, p.rank, p.ni);
    } else {
      orderedProjection(dy + t * p.no, w + p.offset, dx + t * p.ni,
                        p.no, p.ni);
      if (!inputOnly) for (int o = 0; o < p.no; o++) {
        double d = dy[t * p.no + o];
        int i = 0, base = p.offset + o * p.ni;
        __m256d value = _mm256_set1_pd(d);
        for (; i + 4 <= p.ni; i += 4) {
          _mm256_storeu_pd(gradient + base + i, _mm256_add_pd(
                _mm256_loadu_pd(gradient + base + i), _mm256_mul_pd(value,
                    _mm256_loadu_pd(x + t * p.ni + i))));
        }
        for (; i < p.ni; i++) {
          gradient[base + i] += d * x[t * p.ni + i];
        }
      }
    }
  }
  _mm256_zeroupper();
  return 0;
}
#endif
static double *lin(Run *r, const double *x, const double *w, Part p, int rows) {
  double *y = buf(r, rows * p.no);
  uint64_t began = profileStart();
  int error;
#if GG_NATIVE_SIMD_CODEC
  if (simdCodecEnabled && r->stageTranspose)
    error = linearSpan(x, w, r->stageTranspose, y, p, rows, r->wn);
  else
#endif
    error = ggp_linear(x, w, y, p.ni, p.no, p.rank, p.offset, p.left, p.right,
                       rows, r->wn);
  if (!y || error) {
    r->error = 8;
    return y;
  }
  profileAdd(2, began);
  geo(r, y, rows * p.no);
  return y;
}
static double *back(Run *r, const double *x, const double *dy, const double *w,
                    Part p, int rows, double *g) {
  double *dx = buf(r, rows * p.ni);
  uint64_t began = profileStart();
  bool inputOnly = !p.gradient;
  // With native Int16/1024 weights and the admitted dimensions these bounds
  // put every omitted product/sum below 1e212. Outside this conservative
  // range use the full derivative so excluded nonfinite values still reject.
  if (inputOnly) {
    for (int i = 0; i < rows * p.ni && inputOnly; i++)
      inputOnly = finiteD(x[i]) && fabs(x[i]) <= 1e100;
    for (int i = 0; i < rows * p.no && inputOnly; i++)
      inputOnly = finiteD(dy[i]) && fabs(dy[i]) <= 1e100;
  }
  int error;
#if GG_NATIVE_SIMD_CODEC
  if (simdCodecEnabled && r->stageTranspose)
    error = backwardSpan(x, dy, w, r->stageTranspose, g, dx, p, rows,
                         r->wn, inputOnly);
  else
#endif
    error = ggp_backward(x, dy, w, g, dx, p.ni, p.no, p.rank, p.offset, p.left,
                          p.right, rows, r->wn);
  if (!dx || error) {
    r->error = 9;
    return dx;
  }
  profileAdd(2, began);
  geo(r, dx, rows * p.ni);
  return dx;
}
static Norm norm(Run *r, double *x, const double *w, int off, int rows) {
  Norm n = {x, buf(r, rows * r->width), buf(r, rows), rows};
  if (!n.y || !n.inv || ggp_rms(x, w, n.y, n.inv, r->width, off, rows))
    r->error = 10;
  geo(r, n.y, rows * r->width);
  geo(r, n.inv, rows);
  return n;
}
static double *normback(Run *r, Norm n, const double *dy, const double *w,
                        int off, double *g) {
  int d = r->width, tokens = n.rows;
  double *dx = buf(r, tokens * d);
  for (int t = 0; t < tokens; t++) {
    int b = t * d;
    double z = n.inv[t], dot = 0;
    for (int i = 0; i < d; i++)
      dot += dy[b + i] * w[off + i] * n.x[b + i];
    for (int i = 0; i < d; i++) {
      g[off + i] += dy[b + i] * n.x[b + i] * z;
      dx[b + i] = z * dy[b + i] * w[off + i] - n.x[b + i] * z * z * z * dot / d;
    }
  }
  geo(r, dx, tokens * d);
  return dx;
}
static void rope(Run *r, double *x, int inverse, int rows, int rowStart) {
  int d = r->width, head = d / r->heads;
  double *co = inverse ? r->ico : r->co, *si = inverse ? r->isi : r->si;
  for (int t = 0; t < rows; t++)
    for (int h = 0; h < r->heads; h++) {
      int base = t * d + h * head;
      for (int i = 0; i < head; i += 2) {
        int at = (rowStart + t) * (head / 2) + i / 2;
        double a = x[base + i], b = x[base + i + 1], c = co[at], s = si[at];
        x[base + i] = a * c - b * s;
        x[base + i + 1] = a * s + b * c;
      }
    }
  geo(r, x, rows * d);
}
static void attention(Run *r, Block *b) {
  int d = r->width, head = d / r->heads, T = r->rows, H = r->heads;
  int Q = b->queryRows, first = b->queryStart;
  double scale = 1 / sqrt((double)head);
  b->p = buf(r, H * Q * T);
  b->att = buf(r, Q * d);
  double *values = buf(r, H * Q * T);
  size_t at = 0;
  for (int h = 0; h < H; h++)
    for (int t = 0; t < Q; t++) {
      int pt = (h * Q + t) * T, last = first + t;
      double max = -INFINITY;
      for (int s = 0; s <= last; s++) {
        double dot = 0;
        for (int i = 0; i < head; i++)
          dot += b->q[t * d + h * head + i] * b->k[s * d + h * head + i];
        b->p[pt + s] = dot * scale;
        if (b->p[pt + s] > max)
          max = b->p[pt + s];
      }
      for (int s = 0; s <= last; s++)
        values[at++] = b->p[pt + s] - max;
    }
  if (!mathspan(r, values, at, 0))
    return;
  at = 0;
  for (int h = 0; h < H; h++)
    for (int t = 0; t < Q; t++) {
      int pt = (h * Q + t) * T, last = first + t;
      double sum = 0;
      for (int s = 0; s <= last; s++) {
        b->p[pt + s] = values[at++];
        sum += b->p[pt + s];
      }
      for (int s = 0; s <= last; s++) {
        b->p[pt + s] /= sum;
        for (int i = 0; i < head; i++)
          b->att[t * d + h * head + i] +=
              b->p[pt + s] * b->v[s * d + h * head + i];
      }
    }
  geo(r, b->p, H * Q * T);
  geo(r, b->att, Q * d);
}
static double *sigmoid(Run *r, const double *x, int n) {
  double *s = buf(r, n);
  for (int i = 0; i < n; i++)
    s[i] = x[i] >= 0 ? -x[i] : x[i];
  if (!mathspan(r, s, n, 0))
    return s;
  for (int i = 0; i < n; i++)
    s[i] = x[i] >= 0 ? 1 / (1 + s[i]) : s[i] / (1 + s[i]);
  return s;
}
static int row(Run *r, const uint32_t *packed, int packedN, int weightHalf,
               const uint16_t *tokens, int layers, int ffn, int rank, int start,
               int count, double *out) {
  int D = r->width, T = r->rows, N = r->wn, off = 0;
  Part emb = dense(D, 258, &off), parts[GG_NATIVE_MAX_LAYERS][7];
  int an[GG_NATIVE_MAX_LAYERS], fn[GG_NATIVE_MAX_LAYERS];
  Block blocks[GG_NATIVE_MAX_LAYERS];
  memset(blocks, 0, sizeof(blocks));
  if (layers < 1 || layers > GG_NATIVE_MAX_LAYERS || D < 2 || D > 64 || T < 1 || T > 32 ||
      ffn < 8 || ffn > 256 || rank < 0 || rank > 64 || start < 0 || count < 1 ||
      start + count > T)
    return 20;
  // This read-only observation belongs only to the current bounded job and
  // immutable private packed stage. Workers cannot mutate or retain it.
  const double *w = r->stageWeights;
  if (!w)
    return 21;
  for (int b = 0; b < layers; b++) {
    an[b] = off;
    off += D;
    parts[b][0] = factor(D, D, rank, &off);
    parts[b][1] = factor(D, D, rank, &off);
    parts[b][2] = factor(D, D, rank, &off);
    parts[b][3] = factor(D, D, rank, &off);
    fn[b] = off;
    off += D;
    parts[b][4] = factor(D, ffn, rank, &off);
    parts[b][5] = factor(D, ffn, rank, &off);
    parts[b][6] = factor(ffn, D, rank, &off);
  }
  int final = off;
  off += D;
  if (off != N)
    return 22;
  if (!r->scoring) {
    emb.gradient = 0;
    for (int i = 0; i < 258 * D; i++)
      if (!r->gradientMask || r->gradientMask[i]) {
        emb.gradient = 1;
        break;
      }
    for (int b = 0; b < layers; b++)
      for (int j = 0; j < 7; j++)
        parts[b][j].gradient = r->partGradient[b][j];
  }
  double *x = buf(r, T * D), *g = r->scoring ? 0 : buf(r, N);
  for (int t = 0; t < T; t++) {
    if (tokens[t] >= 258)
      return 23;
    for (int i = 0; i < D; i++)
      x[t * D + i] = w[tokens[t] * D + i];
  }
  r->phase = 1;
  geo(r, x, T * D);
  for (int b = 0; b < layers; b++) {
    Block *z = &blocks[b];
    int Q = b == layers - 1 ? count : T;
    z->queryStart = b == layers - 1 ? start : 0;
    z->queryRows = Q;
    r->phase = 2;
    z->n1 = norm(r, x, w, an[b], T);
    z->q = lin(r, z->n1.y + z->queryStart * D, w, parts[b][0], Q);
    z->k = lin(r, z->n1.y, w, parts[b][1], T);
    z->v = lin(r, z->n1.y, w, parts[b][2], T);
    rope(r, z->q, 0, Q, z->queryStart);
    rope(r, z->k, 0, T, 0);
    attention(r, z);
    double *proj = lin(r, z->att, w, parts[b][3], Q);
    z->h1 = buf(r, Q * D);
    for (int i = 0; i < Q * D; i++)
      z->h1[i] = x[z->queryStart * D + i] + proj[i];
    geo(r, z->h1, Q * D);
    r->phase = 3;
    z->n2 = norm(r, z->h1, w, fn[b], Q);
    z->gate = lin(r, z->n2.y, w, parts[b][4], Q);
    z->up = lin(r, z->n2.y, w, parts[b][5], Q);
    double *s = sigmoid(r, z->gate, Q * ffn);
    z->sigmoid = s;
    z->product = buf(r, Q * ffn);
    for (int i = 0; i < Q * ffn; i++)
      z->product[i] = z->gate[i] * s[i] * z->up[i];
    geo(r, z->product, Q * ffn);
    double *down = lin(r, z->product, w, parts[b][6], Q);
    x = buf(r, Q * D);
    for (int i = 0; i < Q * D; i++)
      x[i] = z->h1[i] + down[i];
    geo(r, x, Q * D);
  }
  r->phase = 4;
  Norm last = norm(r, x, w, final, count);
  double *logits = lin(r, last.y, w, emb, count), *dy = buf(r, count * 258),
         loss = 0, answer = 0;
  int correct = 1;
  double *ex = buf(r, 258), *lv = buf(r, 1);
  for (int t = 0; t < count; t++) {
    int at = t * 258, target = tokens[start + t + 1], best = 0;
    double max = -INFINITY, sum = 0;
    if (target >= 258)
      return 24;
    for (int id = 0; id < 258; id++) {
      if (logits[at + id] > max)
        best = id;
      if (logits[at + id] > max)
        max = logits[at + id];
    }
    for (int id = 0; id < 258; id++)
      ex[id] = logits[at + id] - max;
    if (!mathspan(r, ex, 258, 0))
      return r->error;
    for (int id = 0; id < 258; id++) {
      dy[at + id] = ex[id];
      sum += ex[id];
    }
    lv[0] = sum;
    if (!mathspan(r, lv, 1, 1))
      return r->error;
    double value = lv[0] + max - logits[at + target];
    loss += value / count;
    answer += value;
    correct = correct && (best == target);
    for (int id = 0; id < 258; id++)
      dy[at + id] = (dy[at + id] / sum - (id == target ? 1 : 0)) / count;
  }
  r->phase = 5;
  geo(r, dy, count * 258);
  if (r->scoring) {
    out[N] = loss;
    out[N + 2] = answer / count;
    out[N + 3] = (double)correct;
    out[N + 4] = (double)r->writes;
    out[N + 5] = (double)r->reads;
    return r->error;
  }
  r->phase = 6;
  double *hdx = back(r, last.y, dy, w, emb, count, g);
  double *dx = normback(r, last, hdx, w, final, g);
  for (int b = layers - 1; b >= 0; b--) {
    Block *z = &blocks[b];
    int Q = z->queryRows;
    double *dh = buf(r, Q * D);
    memcpy(dh, dx, Q * D * 8);
    double *dp = back(r, z->product, dx, w, parts[b][6], Q, g), *s = z->sigmoid,
           *dg = buf(r, Q * ffn), *du = buf(r, Q * ffn);
    for (int i = 0; i < Q * ffn; i++) {
      dg[i] = dp[i] * z->up[i] * s[i] * (1 + z->gate[i] * (1 - s[i]));
      du[i] = dp[i] * z->gate[i] * s[i];
    }
    double *dn = back(r, z->n2.y, dg, w, parts[b][4], Q, g),
           *dnu = back(r, z->n2.y, du, w, parts[b][5], Q, g);
    for (int i = 0; i < Q * D; i++)
      dn[i] += dnu[i];
    double *add = normback(r, z->n2, dn, w, fn[b], g);
    for (int i = 0; i < Q * D; i++)
      dh[i] += add[i];
    double *da = back(r, z->att, dh, w, parts[b][3], Q, g), *dq = buf(r, Q * D),
           *dk = buf(r, T * D), *dv = buf(r, T * D);
    if (ggp_attention_backward(z->q, z->k, z->v, z->p, da, r->ico, r->isi, dq,
                               dk, dv, D, r->heads, T, z->queryStart, Q))
      return 25;
    geo(r, dq, Q * D);
    geo(r, dk, T * D);
    geo(r, dv, T * D);
    double *query =
               back(r, z->n1.y + z->queryStart * D, dq, w, parts[b][0], Q, g),
           *nk = back(r, z->n1.y, dk, w, parts[b][1], T, g),
           *nv = back(r, z->n1.y, dv, w, parts[b][2], T, g);
    double *nq = buf(r, T * D);
    memcpy(nq + z->queryStart * D, query, Q * D * sizeof(double));
    for (int i = 0; i < T * D; i++)
      nq[i] += nk[i] + nv[i];
    add = normback(r, z->n1, nq, w, an[b], g);
    dx = buf(r, T * D);
    memcpy(dx + z->queryStart * D, dh, Q * D * sizeof(double));
    for (int i = 0; i < T * D; i++)
      dx[i] += add[i];
  }
  for (int t = 0; t < T; t++)
    for (int i = 0; i < D; i++)
      g[tokens[t] * D + i] += dx[t * D + i];
  // Validate every materialized derivative, including excluded coefficients.
  // Only the allowed coordinates are operands of the projected direction.
  // Ascending selected indices preserve each reduction's scalar order.
  if (!finiteSpan(g, N))
    return 44;
  const int K = r->gradientN;
  if (r->gradientIndices)
    for (int i = 0; i < K; i++)
      g[i] = g[r->gradientIndices[i]];
  r->gradientWord = GG_NATIVE_REUSE_REGISTERS ? 0 : (uint32_t)r->cellCursor;
  gradientSpan(r, g, K);
  double squared = 0;
  for (int i = 0; i < K; i++)
    squared += g[i] * g[i];
  memcpy(out, g, K * 8);
  out[N] = loss;
  out[N + 1] = sqrt(squared);
  out[N + 2] = answer / count;
  out[N + 3] = (double)correct;
  out[N + 4] = (double)r->writes;
  out[N + 5] = (double)r->reads;
  return r->error;
}

static void freeRow(Run *r) {
  uint64_t began = profileStart();
  if (!r->poolSlot)
    for (int i = 0; i < r->allocations; i++)
      free(r->allocs[i]);
  r->allocations = 0;
  if (!r->poolSlot)
    poolAllocation(r, -(LONG64)r->rowBytes);
  r->rowBytes = 0;
  r->arenaCursor = 0;
  if (r->cellCursor)
    r->lastCellCount = r->cellCursor;
  r->cellCursor = 0;
  profileAdd(4, began);
}
enum { RS_IDLE, RS_RUNNING, RS_MATH, RS_MATH_BUSY, RS_DONE };
typedef struct RowPool RowPool;
struct RowPoolSlot {
  RowPool *pool;
  RowGroup *group;
  HANDLE taskEvent, mathEvent, thread;
  Run run;
  double *output, *mathData;
  double *arena;
  size_t arenaCapacity;
  size_t mathCount;
  int mathOp, state, index, code;
#if GG_NATIVE_PROFILE
  int profileRecord;
#endif
};
struct RowGroup {
  Run *parent;
  RowPool *pool;
  const uint32_t *packed;
  const uint16_t *tokens;
  const int32_t *rows;
  int packedN, first, count, next, scoring, stage, workers, layers, ffn, rank,
      weightHalf, trainRows;
  size_t slotWords;
  volatile LONG abort;
  volatile LONG64 activeBytes, peakBytes;
  bool domains;
  int domainIds[7], domainCounts[7];
  uint32_t *domainCells;
  uint32_t domainBaseWord;
  double *domainOperands, (*receipts)[3];
#if GG_NATIVE_PROFILE
  int profileGroup, profilePending;
#endif
};
struct RowPool {
  CRITICAL_SECTION lock;
  HANDLE hostEvent;
  RowPoolSlot slots[GG_NATIVE_MAX_WORKERS];
  int threads;
  volatile LONG stopped;
  RowGroup *active;
};
static INIT_ONCE poolOnce = INIT_ONCE_STATIC_INIT;
static RowPool *globalRowPool;
static volatile LONG nativeBusy;
static uint64_t lastHostMathCallbacks;
static int lastParallelDomainGroups;
static int lastChangedCoefficients, lastTrainAfterRows;
static uint64_t lastStageWeightObservations;
static size_t lastStageTransposeBytes, lastBatchOperandBytes;
static int lastGradientN;
static int lastTrainWorkerCount, lastScoreWorkerCount;
static double *arenaBuffer(Run *r, size_t count) {
  RowPoolSlot *s = r->poolSlot;
  if (!s || !s->arena || r->arenaCursor > s->arenaCapacity ||
      count > s->arenaCapacity - r->arenaCursor)
    failRun(r, 54);
  double *value = s->arena + r->arenaCursor;
  r->arenaCursor += count;
  // Every operand starts freshly zeroed, just as each prior calloc did.
  // The arena is freed when this bounded row group joins, never retained.
  memset(value, 0, count * sizeof(double));
  return value;
}
static bool poolAborted(Run *r) {
  return r->poolSlot && r->poolSlot->group &&
         InterlockedCompareExchange(&r->poolSlot->group->abort, 0, 0) != 0;
}
static void poolAllocation(Run *r, LONG64 bytes) {
  if (!r->poolSlot || !r->poolSlot->group || !bytes)
    return;
  RowGroup *g = r->poolSlot->group;
  LONG64 now = InterlockedAdd64(&g->activeBytes, bytes), old;
  if (bytes > 0)
    do {
      old = InterlockedCompareExchange64(&g->peakBytes, 0, 0);
      if (now <= old)
        break;
    } while (InterlockedCompareExchange64(&g->peakBytes, now, old) != old);
}
static int deferredMath(Run *r, double *values, size_t count, int operation) {
  RowPoolSlot *s = r->poolSlot;
  RowPool *p = s->pool;
  EnterCriticalSection(&p->lock);
  if (!s->group || s->group->abort) {
    LeaveCriticalSection(&p->lock);
    failRun(r, 50);
  }
  s->mathData = values;
  s->mathCount = count;
  s->mathOp = operation;
  s->state = RS_MATH;
  LeaveCriticalSection(&p->lock);
  SetEvent(p->hostEvent);
  uint64_t began = profileStart();
  WaitForSingleObject(s->mathEvent, INFINITE);
  profileAdd(3, began);
  if (poolAborted(r) || r->error)
    failRun(r, r->error ? r->error : 50);
  return 1;
}
static int domainRows(RowPoolSlot *slot);
static unsigned __stdcall rowWorker(void *data) {
  RowPoolSlot *s = (RowPoolSlot *)data;
  RowPool *p = s->pool;
  for (;;) {
    WaitForSingleObject(s->taskEvent, INFINITE);
    if (InterlockedCompareExchange(&p->stopped, 0, 0))
      break;
    RowGroup *g = s->group;
    Run *r = &s->run;
    const int32_t *m = g->rows + s->index * 5;
#if GG_NATIVE_PROFILE
    if (s->profileRecord >= 0)
      profileRows[s->profileRecord].start = profileStart() - profileOrigin;
#endif
    int code;
    if (setjmp(r->escape) == 0) {
      if (g->domains)
        code = domainRows(s);
      else
        code = row(r, g->packed, g->packedN, g->weightHalf, g->tokens + m[0],
                   g->layers, g->ffn, g->rank, m[2], m[3], s->output);
    } else
      code = r->error;
    freeRow(r);
    EnterCriticalSection(&p->lock);
    s->code = code;
#if GG_NATIVE_PROFILE
    if (s->profileRecord >= 0) {
      ProfileRow *record = profileRows + s->profileRecord;
      record->done = profileStart() - profileOrigin;
      record->pending = g->profilePending;
    }
#endif
    s->state = RS_DONE;
    LeaveCriticalSection(&p->lock);
    SetEvent(p->hostEvent);
  }
  return 0;
}
static void closeRowPool(void *unused) {
  (void)unused;
  RowPool *p = globalRowPool;
  if (!p) {
    return;
  }
  InterlockedExchange(&p->stopped, 1);
  if (p->active)
    InterlockedExchange(&p->active->abort, 1);
  for (int i = 0; i < p->threads; i++) {
    SetEvent(p->slots[i].mathEvent);
    SetEvent(p->slots[i].taskEvent);
  }
  for (int i = 0; i < p->threads; i++)
    if (p->slots[i].thread)
      WaitForSingleObject(p->slots[i].thread, INFINITE);
  for (int i = 0; i < GG_NATIVE_MAX_WORKERS; i++) {
    if (p->slots[i].thread)
      CloseHandle(p->slots[i].thread);
    if (p->slots[i].taskEvent)
      CloseHandle(p->slots[i].taskEvent);
    if (p->slots[i].mathEvent)
      CloseHandle(p->slots[i].mathEvent);
  }
  if (p->hostEvent)
    CloseHandle(p->hostEvent);
  DeleteCriticalSection(&p->lock);
  free(p);
  globalRowPool = 0;
}
static int countAffinityCores(DWORD_PTR affinity,
    const SYSTEM_LOGICAL_PROCESSOR_INFORMATION *records, size_t count) {
  if (!affinity || !records || !count)
    return 0;
  DWORD_PTR covered = 0;
  int cores = 0;
  for (size_t i = 0; i < count; i++) {
    if (records[i].Relationship != RelationProcessorCore)
      continue;
    const DWORD_PTR mask = records[i].ProcessorMask;
    if (!mask || (covered & mask))
      return 0;
    covered |= mask;
    if (mask & affinity)
      cores++;
  }
  return (covered & affinity) == affinity ? cores : 0;
}
static int availablePhysicalCores(DWORD_PTR affinity) {
  typedef BOOL(WINAPI * TOPOLOGY)(PSYSTEM_LOGICAL_PROCESSOR_INFORMATION,
                                  PDWORD);
  typedef WORD(WINAPI * GROUPCOUNT)(void);
  HMODULE kernel = GetModuleHandleW(L"kernel32.dll");
  GROUPCOUNT groups = kernel ? (GROUPCOUNT)GetProcAddress(
                                  kernel, "GetActiveProcessorGroupCount") : 0;
  TOPOLOGY query = kernel ? (TOPOLOGY)GetProcAddress(
                                kernel, "GetLogicalProcessorInformation") : 0;
  // The legacy masks are group-relative. Equal bit positions cannot prove
  // coverage across groups, so unknown/multiple groups keep the fallback.
  if (!query || !affinity || !groups || groups() != 1)
    return 0;
  DWORD bytes = 0;
  if (!query(0, &bytes) && GetLastError() != ERROR_INSUFFICIENT_BUFFER)
    return 0;
  // Topology/affinity can change. Retry one size race, then retain the
  // conservative logical fallback; no unbounded query/allocation loop.
  for (int attempt = 0; attempt < 2; attempt++) {
    if (bytes < sizeof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION) ||
        bytes > 1024 * 1024 || bytes % sizeof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION))
      return 0;
    SYSTEM_LOGICAL_PROCESSOR_INFORMATION *records =
        (SYSTEM_LOGICAL_PROCESSOR_INFORMATION *)malloc(bytes);
    if (!records)
      return 0;
    DWORD returned = bytes;
    BOOL okay = query(records, &returned);
    DWORD error = okay ? ERROR_SUCCESS : GetLastError();
    int cores = okay && returned <= bytes &&
                        returned % sizeof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION) == 0
                    ? countAffinityCores(affinity, records,
                        returned / sizeof(SYSTEM_LOGICAL_PROCESSOR_INFORMATION)) : 0;
    free(records);
    if (okay) {
      DWORD_PTR current = 0, system = 0;
      return GetProcessAffinityMask(GetCurrentProcess(), &current, &system) &&
                     current == affinity && groups() == 1 ? cores : 0;
    }
    if (error != ERROR_INSUFFICIENT_BUFFER)
      return 0;
    bytes = returned;
  }
  return 0;
}
static int topologyWorkerBudget(int logical, int physical) {
  const int available = physical > 0 ? physical : logical,
            limit = physical > 0 || GG_NATIVE_MAX_WORKERS < 6
                        ? GG_NATIVE_MAX_WORKERS : 6;
  int wanted = available > 2 ? available - 2 : 1;
  return wanted > limit ? limit : wanted;
}
static BOOL CALLBACK initializeRowPool(PINIT_ONCE once, PVOID parameter,
                                       PVOID *context) {
  (void)once;
  (void)parameter;
  (void)context;
  RowPool *p = (RowPool *)calloc(1, sizeof(RowPool));
  if (!p)
    return FALSE;
  InitializeCriticalSection(&p->lock);
  p->hostEvent = CreateEventW(0, FALSE, FALSE, 0);
  DWORD_PTR affinity = 0, system = 0;
  int cpus = 0;
  if (GetProcessAffinityMask(GetCurrentProcess(), &affinity, &system))
    for (DWORD_PTR x = affinity; x; x >>= 1)
      cpus += (int)(x & 1);
  if (!cpus) {
    SYSTEM_INFO info;
    GetSystemInfo(&info);
    cpus = (int)info.dwNumberOfProcessors;
  }
  const int wanted = topologyWorkerBudget(cpus, availablePhysicalCores(affinity));
  bool okay = p->hostEvent != 0;
  for (int i = 0; i < wanted && okay; i++) {
    RowPoolSlot *s = &p->slots[i];
    s->pool = p;
    s->taskEvent = CreateEventW(0, FALSE, FALSE, 0);
    s->mathEvent = CreateEventW(0, FALSE, FALSE, 0);
    if (!s->taskEvent || !s->mathEvent) {
      okay = false;
      break;
    }
    s->thread = (HANDLE)_beginthreadex(0, 0, rowWorker, s, 0, 0);
    if (!s->thread) {
      okay = false;
      break;
    }
    p->threads++;
  }
  if (!okay) {
    globalRowPool = p;
    closeRowPool(0);
    return FALSE;
  }
  globalRowPool = p;
  return TRUE;
}
static size_t rowWordBound(int T, int D, int F, int H, int layers, int N,
                           int answers, bool scoring) {
#if GG_NATIVE_REUSE_REGISTERS
  // Inclusive maximum of every geo span in row(): input/normalization and
  // backward vectors <= T*D; output logits/dy = 258*answers; FFN vectors
  // <= Q*F; attention probabilities <= H*Q*T; final compact gradient = N.
  // Nonfinal layers have Q=T; the final layer uses Q=answers.
  const size_t Q = layers > 1 ? T : answers;
  size_t maximum = (size_t)T * D, span = (size_t)258 * answers;
  if (span > maximum)
    maximum = span;
  span = Q * F;
  if (span > maximum)
    maximum = span;
  span = (size_t)H * Q * T;
  if (span > maximum)
    maximum = span;
  if (!scoring && (size_t)N > maximum)
    maximum = N;
  return maximum * 2;
#else
  size_t forward = (size_t)(T + answers) * D + answers + (size_t)516 * answers,
         backward = scoring ? 0 : (size_t)2 * answers * D + N;
  for (int b = 0; b < layers; b++) {
    const int Q = b == layers - 1 ? answers : T;
    forward += (size_t)(4 * T + 8 * Q) * D + T + Q +
               (size_t)H * Q * T + (size_t)3 * Q * F;
    if (!scoring)
      backward += (size_t)(5 * T + 6 * Q) * D + (size_t)Q * F;
  }
  return (forward + backward) * 2;
#endif
}
static size_t rowOperandBound(int T, int D, int F, int H, int layers, int N,
                              int answers, bool scoring) {
  size_t count = (size_t)T * D + (scoring ? 0 : N) +
                 (size_t)answers * D + answers + (size_t)516 * answers + 259;
  if (!scoring)
    count += (size_t)2 * answers * D;
  for (int b = 0; b < layers; b++) {
    const int Q = b == layers - 1 ? answers : T;
    count += (size_t)(3 * T + 7 * Q) * D + T + Q +
             (size_t)2 * H * Q * T + (size_t)4 * Q * F;
    if (!scoring)
      count += (size_t)(7 * T + 7 * Q) * D + (size_t)3 * Q * F;
  }
  return count;
}
static void assignRow(RowGroup *g, int slotIndex, int index) {
  RowPoolSlot *s = &g->pool->slots[slotIndex];
  Run *r = &s->run;
  *r = *g->parent;
  memset(r->allocs, 0, sizeof(r->allocs));
  r->allocations = 0;
  r->batchAllocations = 0;
  r->error = 0;
  r->writes = r->reads = r->spanPasses = r->mathCalls = r->mathValues = 0;
  r->rowBytes = r->peakRowBytes = 0;
  r->arenaCursor = 0;
  r->cellCursor = r->cellHighWater = r->lastCellCount = 0;
  r->cells = g->parent->cells + (size_t)slotIndex * g->slotWords;
  r->cellBaseWord =
      g->parent->cellBaseWord + (uint32_t)((size_t)slotIndex * g->slotWords);
  r->cellLimit = g->slotWords;
  r->rows = g->domains ? 1 : g->rows[index * 5 + 1] - 1;
  r->scoring = g->scoring;
  r->stage = g->stage ? g->stage : (index < g->trainRows ? 3 : 4);
  r->poolSlot = s;
  r->rowGroup = 0;
  r->sampleOutput = 0;
  r->packedOutput = 0;
  EnterCriticalSection(&g->pool->lock);
  s->group = g;
  s->index = index;
  s->code = 0;
  s->mathData = 0;
  s->mathCount = 0;
#if GG_NATIVE_PROFILE
  s->profileRecord = -1;
  g->profilePending--;
  if (profileRowCount < PROFILE_ROW_LIMIT) {
    const int32_t *m = g->rows + index * 5;
    s->profileRecord = profileRowCount++;
    ProfileRow *record = profileRows + s->profileRecord;
    record->queued = profileStart() - profileOrigin;
    record->group = g->profileGroup;
    record->slot = slotIndex;
    // Negative indices denote whole serial domain tasks, not individual rows.
    record->index = g->domains ? -index - 1 : index;
    record->stage = r->stage;
    record->scoring = g->scoring;
    record->tokens = g->domains ? 0 : m[1] - 1;
    record->answers = g->domains ? g->domainCounts[g->domainIds[index]] : m[3];
  } else
    profileRowDrops++;
#endif
  s->state = RS_RUNNING;
  LeaveCriticalSection(&g->pool->lock);
  SetEvent(s->taskEvent);
}
static RowGroup *openRowGroup(Run *r, const uint32_t *packed, int packedN,
                              const uint16_t *tokens, const int32_t *c,
                              int first, int count, bool scoring, int stage,
                              const int *domainIds, uint32_t *domainCells,
                              uint32_t domainBaseWord, double *domainOperands,
                              double (*receipts)[3]) {
  if (count > 0) {
    if (scoring && r->scoreWorkerCount < 1)
      r->scoreWorkerCount = 1;
    if (!scoring && r->trainWorkerCount < 1)
      r->trainWorkerCount = 1;
  }
  if (count < 2 || !InitOnceExecuteOnce(&poolOnce, initializeRowPool, 0, 0) ||
      !globalRowPool || globalRowPool->stopped)
    return 0;
  RowPool *p = globalRowPool;
  if (p->active)
    return 0;
  // Standalone row slots need an intact gradient for the delayed parent
  // read. Use the serial path if domain workers are unavailable.
  if (r->tileGradients && !scoring && !domainIds)
    return 0;
  const int spanK = r->tileGradients ? GG_GRADIENT_TILE : r->gradientN;
  size_t maximum = 0, maximumOperands = 0;
  const int32_t *rows = c + r->configBase;
  int scanFirst = domainIds ? 0 : first, scanCount = domainIds ? c[5] : count;
  for (int index = scanFirst; index < scanFirst + scanCount; index++) {
    const int32_t *m = rows + index * 5;
    size_t words =
        rowWordBound(m[1] - 1, c[0], c[3], c[2], c[1], spanK, m[3], scoring);
    if (words > maximum)
      maximum = words;
    size_t operands = rowOperandBound(m[1] - 1, c[0], c[3], c[2], c[1],
                                     r->wn, m[3], scoring);
    if (operands > maximumOperands)
      maximumOperands = operands;
  }
  size_t slotWords = (maximum + 1023) / 1024 * 1024;
  if (!slotWords)
    return 0;
  int workers = (int)(r->cellLimit / slotWords);
  if (workers > p->threads)
    workers = p->threads;
  if (workers > count)
    workers = count;
  if (workers < 2)
    return 0;
  RowGroup *g = (RowGroup *)calloc(1, sizeof(RowGroup));
  if (!g)
    return 0;
  g->parent = r;
  g->pool = p;
  g->packed = packed;
  g->packedN = packedN;
  g->tokens = tokens;
  g->rows = rows;
  g->first = first;
  g->count = count;
  g->next = first + workers;
  g->scoring = scoring;
  g->stage = stage;
  g->workers = workers;
  g->slotWords = slotWords;
  g->layers = c[1];
  g->ffn = c[3];
  g->rank = c[4];
#if GG_NATIVE_PROFILE
  g->profileGroup = ++profileGroupCount;
  g->profilePending = count;
#endif
  g->weightHalf = c[8];
  g->trainRows = c[5];
  g->domains = domainIds != 0;
  g->domainCells = domainCells;
  g->domainBaseWord = domainBaseWord;
  g->domainOperands = domainOperands;
  g->receipts = receipts;
  if (g->domains) {
    for (int i = 0; i < count; i++)
      g->domainIds[i] = domainIds[i];
    for (int i = 0; i < c[5]; i++)
      g->domainCounts[rows[i * 5 + 4]]++;
  }
  size_t acquiredBytes = 0;
  for (int i = 0; i < workers; i++) {
    p->slots[i].output = (double *)calloc(r->wn + 6, 8);
    if (p->slots[i].output)
      acquiredBytes += (size_t)(r->wn + 6) * sizeof(double);
    p->slots[i].arena = (double *)malloc(maximumOperands * sizeof(double));
    if (p->slots[i].arena)
      acquiredBytes += maximumOperands * sizeof(double);
    p->slots[i].arenaCapacity = maximumOperands;
    if (!p->slots[i].output || !p->slots[i].arena) {
      // Fallback does not erase real transient allocations. Normal joins
      // retain their existing row peak; failed groups contribute the exact
      // successfully acquired output/arena bytes before reclaiming.
      if (acquiredBytes > r->peakRowBytes)
        r->peakRowBytes = acquiredBytes;
      for (int j = 0; j <= i; j++) {
        free(p->slots[j].output);
        p->slots[j].output = 0;
        free(p->slots[j].arena);
        p->slots[j].arena = 0;
        p->slots[j].arenaCapacity = 0;
      }
      free(g);
      return 0;
    }
  }
  g->activeBytes = g->peakBytes =
      (LONG64)workers * maximumOperands * sizeof(double);
  p->active = g;
  r->rowGroup = g;
  if (workers > r->workerCount)
    r->workerCount = workers;
  if (scoring && workers > r->scoreWorkerCount)
    r->scoreWorkerCount = workers;
  if (!scoring && workers > r->trainWorkerCount)
    r->trainWorkerCount = workers;
  for (int i = 0; i < workers; i++)
    assignRow(g, i, first + i);
  return g;
}
static void abortRowGroup(RowGroup *g, int error) {
  InterlockedExchange(&g->abort, 1);
  if (!g->parent->error)
    g->parent->error = error;
  EnterCriticalSection(&g->pool->lock);
  for (int i = 0; i < g->workers; i++) {
    RowPoolSlot *s = &g->pool->slots[i];
    if (s->state == RS_MATH || s->state == RS_MATH_BUSY) {
      s->run.error = error;
      s->state = RS_RUNNING;
      SetEvent(s->mathEvent);
    }
  }
  LeaveCriticalSection(&g->pool->lock);
}
static bool pumpRowMath(RowGroup *g) {
  RowPool *p = g->pool;
  Run *r = g->parent;
  for (int operation = 0; operation < 2; operation++) {
    RowPoolSlot *ready[GG_NATIVE_MAX_WORKERS];
    size_t offsets[GG_NATIVE_MAX_WORKERS], total = 0;
    int count = 0;
    EnterCriticalSection(&p->lock);
    for (int i = 0; i < g->workers; i++) {
      RowPoolSlot *s = &p->slots[i];
      if (s->state == RS_DONE && s->code) {
        int code = s->code;
        LeaveCriticalSection(&p->lock);
        abortRowGroup(g, code);
        return false;
      }
      if (s->state != RS_MATH || s->mathOp != operation)
        continue;
      if (s->mathCount > r->workCount) {
        LeaveCriticalSection(&p->lock);
        abortRowGroup(g, 6);
        return false;
      }
      if (total + s->mathCount > r->workCount)
        continue;
      offsets[count] = total;
      ready[count++] = s;
      memcpy(r->work + total, s->mathData, s->mathCount * 8);
      total += s->mathCount;
      s->state = RS_MATH_BUSY;
    }
    LeaveCriticalSection(&p->lock);
    if (!count)
      continue;
    if (!hostMathSpan(r, r->work, total, operation)) {
      abortRowGroup(g, r->error);
      return false;
    }
    EnterCriticalSection(&p->lock);
    for (int i = 0; i < count; i++) {
      RowPoolSlot *s = ready[i];
      memcpy(s->mathData, r->work + offsets[i], s->mathCount * 8);
      s->state = RS_RUNNING;
      SetEvent(s->mathEvent);
    }
    LeaveCriticalSection(&p->lock);
  }
  return true;
}
static void waitHostEvent(HANDLE event) {
  uint64_t began = profileStart();
  WaitForSingleObject(event, INFINITE);
  profileAdd(6, began);
}
static void closeRowGroup(Run *r, bool abort) {
  RowGroup *g = r->rowGroup;
  if (!g)
    return;
  if (abort)
    abortRowGroup(g, r->error ? r->error : 50);
  RowPool *p = g->pool;
  bool finished = false;
  while (!finished) {
    finished = true;
    EnterCriticalSection(&p->lock);
    for (int i = 0; i < g->workers; i++) {
      int state = p->slots[i].state;
      if (state != RS_DONE && state != RS_IDLE) {
        finished = false;
        break;
      }
    }
    LeaveCriticalSection(&p->lock);
    if (!finished) {
      if (!g->abort)
        pumpRowMath(g);
      waitHostEvent(p->hostEvent);
    }
  }
  LONG64 peak = InterlockedCompareExchange64(&g->peakBytes, 0, 0) +
                (LONG64)g->workers * (r->wn + 6) * 8;
  if (peak > (LONG64)r->peakRowBytes)
    r->peakRowBytes = (size_t)peak;
  EnterCriticalSection(&p->lock);
  for (int i = 0; i < g->workers; i++) {
    RowPoolSlot *s = &p->slots[i];
    free(s->output);
    s->output = 0;
    free(s->arena);
    s->arena = 0;
    s->arenaCapacity = 0;
    s->group = 0;
    s->state = RS_IDLE;
    memset(&s->run, 0, sizeof(Run));
  }
  p->active = 0;
  LeaveCriticalSection(&p->lock);
  r->rowGroup = 0;
  free(g);
}
static int consumeRow(Run *r, int index, double *out) {
  RowGroup *g = r->rowGroup;
  if (!g)
    return 51;
  RowPool *p = g->pool;
  RowPoolSlot *s = 0;
  for (;;) {
    if (g->abort)
      return r->error ? r->error : 50;
    EnterCriticalSection(&p->lock);
    s = 0;
    for (int i = 0; i < g->workers; i++)
      if (p->slots[i].index == index && p->slots[i].state != RS_IDLE) {
        s = &p->slots[i];
        break;
      }
    bool done = s && s->state == RS_DONE;
    int error = done ? s->code : 0;
#if GG_NATIVE_PROFILE
    if (done && s->profileRecord >= 0)
      profileRows[s->profileRecord].consume = profileStart() - profileOrigin;
#endif
    LeaveCriticalSection(&p->lock);
    if (done) {
      if (error) {
        abortRowGroup(g, error);
        return error;
      }
      break;
    }
    if (!pumpRowMath(g))
      return r->error ? r->error : 50;
    waitHostEvent(p->hostEvent);
  }
  Run *child = &s->run;
  if (!g->scoring && !g->domains) {
    memcpy(out, s->output, r->gradientN * 8);
    memcpy(out + r->wn, s->output + r->wn, 6 * 8);
  } else
    memcpy(out + r->wn, s->output + r->wn, 6 * 8);
  if (!g->scoring && !g->domains)
    observeD(child->cells, (int)child->gradientWord, out, r->gradientN,
             child->cellBaseWord, false);
  r->writes = child->writes;
  r->reads =
      child->reads + (!g->scoring && !g->domains ? (uint64_t)r->gradientN * 2 : 0);
  r->spanPasses += child->spanPasses;
  if (r->directMath) {
    r->mathCalls += child->mathCalls;
    r->mathValues += child->mathValues;
  }
  size_t high =
      (size_t)(child->cellBaseWord - r->cellBaseWord) + child->cellHighWater;
  if (high > r->cellHighWater)
    r->cellHighWater = high;
  r->lastCellCount = child->lastCellCount;
  r->lastPhase = child->lastPhase;
  r->lastStage = child->lastStage;
  r->stage = child->stage;
  r->sampleCells = child->cells;
  r->sampleBaseWord = child->cellBaseWord;
  int slot = (int)(s - p->slots);
  EnterCriticalSection(&p->lock);
  s->state = RS_IDLE;
  LeaveCriticalSection(&p->lock);
  if (g->next < g->first + g->count)
    assignRow(g, slot, g->next++);
  return 0;
}

static void persistD(uint32_t *cells, int base, const double *x, int n,
                     uint32_t cellBaseWord, bool worker) {
  uint64_t began = profileStart();
  int encoded = 0;
#if GG_NATIVE_SIMD_CODEC
  if (simdCodecEnabled) {
    persistSpan(x, cells + base, cellBaseWord + (uint32_t)base, n);
    encoded = n / 4 * 4;
  }
#endif
  for (int i = encoded; i < n; i++) {
    uint32_t u[2];
    memcpy(u, x + i, 8);
    for (int j = 0; j < 2; j++) {
      uint32_t local = (uint32_t)(base + 2 * i + j), w = cellBaseWord + local;
      cells[local] = cell(u[j], w);
    }
  }
  profileAdd(worker ? 0 : 7, began);
}
static void observeD(const uint32_t *cells, int base, double *x, int n,
                     uint32_t cellBaseWord, bool worker) {
  uint64_t began = profileStart();
  int decoded = 0;
#if GG_NATIVE_SIMD_CODEC
  if (simdCodecEnabled) {
    observeSpan(cells + base, x, cellBaseWord + (uint32_t)base, n);
    decoded = n / 4 * 4;
  }
#endif
  for (int i = decoded; i < n; i++) {
    uint32_t u[2];
    for (int j = 0; j < 2; j++) {
      uint32_t local = (uint32_t)(base + 2 * i + j), w = cellBaseWord + local;
      u[j] = uncell(cells[local], w);
    }
    memcpy(x + i, u, 8);
  }
  profileAdd(worker ? 0 : 7, began);
}
static int domainRows(RowPoolSlot *slot) {
  RowGroup *g = slot->group;
  Run *r = &slot->run;
  const int group = g->domainIds[slot->index], N = r->wn, K = r->gradientN;
  double *mean = g->domainOperands + (size_t)group * K;
  int seen = 0;
  for (int index = 0; index < g->trainRows; index++) {
    const int32_t *m = g->rows + index * 5;
    if (m[4] != group)
      continue;
    if (poolAborted(r))
      return 50;
    r->rows = m[1] - 1;
    int error = row(r, g->packed, g->packedN, g->weightHalf, g->tokens + m[0],
                    g->layers, g->ffn, g->rank, m[2], m[3], slot->output);
    if (error)
      return error;
    g->receipts[index][0] = slot->output[N];
    g->receipts[index][1] = slot->output[N + 2];
    g->receipts[index][2] = slot->output[N + 3];
    // Tiled gradients already crossed this boundary one span at a time.
    if (!r->tileGradients) {
      observeD(r->cells, (int)r->gradientWord, slot->output, K, r->cellBaseWord,
               true);
      r->reads += (uint64_t)K * 2;
    }
    if (seen) {
      observeD(g->domainCells, group * K * 2, mean, K, g->domainBaseWord, true);
      r->reads += (uint64_t)K * 2;
    } else
      memset(mean, 0, K * 8);
    // Every coefficient's row addition order is exactly the original order
    // within this group. Different groups own disjoint physical cells.
    for (int i = 0; i < K; i++)
      mean[i] += slot->output[i] / g->domainCounts[group];
    persistD(g->domainCells, group * K * 2, mean, K, g->domainBaseWord, true);
    r->writes += (uint64_t)K * 2;
    memset(mean, 0, K * 8);
    seen++;
    freeRow(r);
  }
  return seen == g->domainCounts[group] ? 0 : 53;
}
static void finishNativeStatistics(Run *r, double *out, int N) {
  if (r->headerSize == 16) {
    out[N + 10] = (double)r->spanPasses;
    out[N + 11] = (double)r->cellHighWater;
    out[N + 12] = (double)r->peakRowBytes;
    out[N + 13] = r->workerCount;
    out[N + 14] = (double)r->mathCalls;
    out[N + 15] = (double)r->mathValues;
  }
  if (r->sampleOutput) {
    const uint32_t *sampleCells = r->sampleCells ? r->sampleCells : r->cells;
    uint32_t sampleBase = r->sampleCells ? r->sampleBaseWord : r->cellBaseWord;
    size_t count = r->lastCellCount < 256 ? r->lastCellCount : 256;
    r->sampleOutput[0] = (uint32_t)count;
    r->sampleOutput[1] = (uint32_t)r->lastPhase;
    r->sampleOutput[2] = (uint32_t)r->lastCellCount;
    r->sampleOutput[3] = (uint32_t)r->lastStage;
    for (size_t i = 0; i < count; i++) {
      uint32_t word = (uint32_t)(i * r->lastCellCount / count);
      r->sampleOutput[4 + i * 3] = (sampleBase + word) * 4;
      r->sampleOutput[5 + i * 3] = sampleCells[word];
      r->sampleOutput[6 + i * 3] = ((sampleBase + word) / 1024) % 9;
    }
  }
}
static int batch(Run *r, const uint32_t *packed, int packedN,
                 const uint16_t *tokens, int tokensN, const int32_t *c,
                 double *out) {
  const int D = c[0], layers = c[1], F = c[3], rank = c[4], train = c[5],
            valid = c[6], N = c[7], weightHalf = c[8], G = r->groupCount;
  const int32_t *rows = c + r->configBase;
  if (train < 1 || train > 32 || valid < 0 || valid > 32 || G < 1 || G > 7 ||
      layers < 1 || layers > GG_NATIVE_MAX_LAYERS)
    return 40;
  int expected = 258 * D;
  for (int b = 0; b < layers; b++) {
    expected += D;
    for (int j = 0; j < 4; j++)
      factor(D, D, rank, &expected);
    expected += D;
    factor(D, F, rank, &expected);
    factor(D, F, rank, &expected);
    factor(F, D, rank, &expected);
  }
  if (expected + D != N)
    return 22;
  unsigned char *normMask = (unsigned char *)calloc(N, 1);
  bool mask = r->gradientMask != 0 || r->maskKind == 1;
  int *indices = mask ? (int *)malloc(N * sizeof(int)) : 0;
  if (!normMask || (mask && !indices)) {
    free(normMask);
    free(indices);
    return 41;
  }
  if (!mask)
    memset(normMask, 1, N);
  else if (r->gradientMask)
    memcpy(normMask, r->gradientMask, N);
  else {
    int off = 258 * D;
    for (int b = 0; b < layers; b++) {
      memset(normMask + off, 1, D);
      off += D;
      for (int j = 0; j < 4; j++)
        factor(D, D, rank, &off);
      memset(normMask + off, 1, D);
      off += D;
      factor(D, F, rank, &off);
      factor(D, F, rank, &off);
      factor(F, D, rank, &off);
    }
    memset(normMask + off, 1, D);
  }
  int K = 0, layoutOff = 258 * D;
  for (int i = 0; i < N; i++)
    if (normMask[i]) {
      if (indices)
        indices[K] = i;
      K++;
    }
  for (int b = 0; b < layers; b++) {
    layoutOff += D;
    for (int j = 0; j < 7; j++) {
      if (j == 4)
        layoutOff += D;
      Part p = factor(j == 6 ? F : D, j == 4 || j == 5 ? F : D,
                      rank, &layoutOff);
      int length = p.rank ? (p.ni + p.no) * p.rank : p.ni * p.no;
      r->partGradient[b][j] = 0;
      if (layoutOff > N) {
        free(normMask);
        free(indices);
        return 22;
      }
      for (int i = p.offset; i < p.offset + length; i++)
        if (normMask[i]) {
          r->partGradient[b][j] = 1;
          break;
        }
    }
  }
  if (layoutOff + D != N) {
    free(normMask);
    free(indices);
    return 22;
  }
  r->gradientN = K;
  r->gradientIndices = indices;
  r->gradientMask = mask ? normMask : 0;
  const size_t domainWords = (size_t)(r->strategy ? G : 1) * K * 2;
  r->tileGradients = GG_NATIVE_REUSE_REGISTERS && K > GG_GRADIENT_TILE &&
                     domainWords + (size_t)K * 2 > r->cellLimit;
  const size_t gradientWords = (r->tileGradients ? GG_GRADIENT_TILE : K) * 2;
  if (domainWords >= r->cellLimit || r->cellLimit - domainWords < gradientWords) {
    free(normMask);
    free(indices);
    return 49;
  }
  r->cellLimit -= domainWords;
  uint32_t *domainCells = r->cells + r->cellLimit;
  const uint32_t domainBaseWord = r->cellBaseWord + (uint32_t)r->cellLimit;
  const int allocatedK = K ? K : 1;
  double *domain = (double *)calloc(G * allocatedK, 8), *mean = (double *)calloc(allocatedK, 8),
         *gradient = (double *)calloc(allocatedK, 8), *one = (double *)calloc(N + 6, 8),
         *stageWeights = (double *)calloc(N, 8),
         *stageTranspose = simdCodecEnabled ? (double *)calloc(N, 8) : 0;
  uint32_t *nextPacked = (uint32_t *)malloc(packedN * 4);
  void *allocations[9] = {domain, mean, gradient, one, indices, nextPacked,
                          normMask, stageWeights, stageTranspose};
  for (int i = 0; i < 9; i++)
    r->batchAllocs[i] = allocations[i];
  r->batchAllocations = 9;
  r->stageTranspose = stageTranspose;
  r->stageTransposeBytes = stageTranspose ? (size_t)N * 8 : 0;
  r->batchOperandBytes = ((size_t)(G + 2) * allocatedK + 2 * N + 6) * 8 +
      (size_t)packedN * 4 + N + (indices ? (size_t)N * sizeof(int) : 0) +
      r->stageTransposeBytes;
  int error = 0;
  if (!domain || !mean || !gradient || !one || !domainCells || !nextPacked ||
      !normMask || !stageWeights || (simdCodecEnabled && !stageTranspose)) {
    error = 41;
    goto done;
  }
  memcpy(nextPacked, packed, packedN * 4);
  int seen[7] = {0}, counts[7] = {0}, valcounts[7] = {0}, trainOrder[7],
      valOrder[7], trainG = 0, valG = 0;
  double metrics[3][7][3] = {0}, loss = 0;
  uint64_t totalWrites = 0, totalReads = 0;
  for (int i = 0; i < N; i++) {
    int half = weightHalf + i, word = half / 2;
    uint32_t value = uncell(packed[word], (uint32_t)word);
    stageWeights[i] = (double)(int16_t)(value >> ((half % 2) * 16)) / 1024;
  }
  totalReads += N;
  r->stageWeightObservations += N;
  r->stageWeights = stageWeights;
  transposeStage(r, c);
  // The direct policy's callback is explicitly check-only. It runs solely on
  // the host thread with an empty view, never as a mathematical transform.
  if (r->directMath && !hostMathSpan(r, r->work, 0, 0)) {
    error = r->error;
    goto done;
  }
  for (int k = 0; k < train + valid; k++) {
    const int32_t *m = rows + k * 5;
    if (m[1] < 2 || m[1] > 33 || m[1] - 1 > c[9] || m[0] < 0 ||
        m[0] > tokensN - m[1] || m[4] < 0 || m[4] >= G || m[2] < 0 ||
        m[3] < 1 || m[2] > m[1] - 1 - m[3]) {
      error = 42;
      goto done;
    }
    int g = m[4];
    if (k < train) {
      if (!counts[g])
        trainOrder[trainG++] = g;
      counts[g]++;
    } else {
      if (!valcounts[g])
        valOrder[valG++] = g;
      valcounts[g]++;
    }
  }
  double rowReceipts[32][3] = {0};
  bool parallelDomains = false;
  // Small projected derivatives make the existing ordered parent reduction
  // inexpensive. Queue independent rows instead of limiting TRAIN to one
  // task per domain; each canonical gradient stays live until consumeRow's
  // fresh observation, before that physical slot can be reused.
  const bool projectedRows = GG_NATIVE_PROJECTED_ROWS && K <= N / 16;
  if (r->directMath && r->strategy && trainG > 1 && !projectedRows) {
    RowGroup *group = openRowGroup(r, packed, packedN, tokens, c, 0, trainG,
                                   false, 1, trainOrder, domainCells,
                                   domainBaseWord, domain, rowReceipts);
    if (group) {
      parallelDomains = true;
      r->parallelDomainGroups = trainG;
      for (int index = 0; index < trainG; index++) {
        if (!hostMathSpan(r, r->work, 0, 0)) {
          error = r->error;
          goto done;
        }
        error = consumeRow(r, index, one);
        totalWrites += r->writes;
        totalReads += r->reads;
        if (error)
          goto done;
      }
      closeRowGroup(r, false);
    }
  }
  if (!parallelDomains)
    openRowGroup(r, packed, packedN, tokens, c, 0, train, false, 1, 0, 0, 0, 0,
                 0);
  for (int k = 0; k < train; k++) {
    if (r->directMath && !hostMathSpan(r, r->work, 0, 0)) {
      error = r->error;
      goto done;
    }
    const int32_t *m = rows + k * 5;
    int group = m[4];
    r->rows = m[1] - 1;
    r->scoring = 0;
    r->stage = 1;
    r->writes = r->reads = 0;
    if (parallelDomains) {
      one[N] = rowReceipts[k][0];
      one[N + 2] = rowReceipts[k][1];
      one[N + 3] = rowReceipts[k][2];
      error = 0;
    } else
      error = r->rowGroup ? consumeRow(r, k, one)
                          : row(r, packed, packedN, weightHalf, tokens + m[0],
                                layers, F, rank, m[2], m[3], one);
    totalWrites += r->writes;
    totalReads += r->reads;
    freeRow(r);
    if (error)
      goto done;
    metrics[0][group][0] += one[N + 2];
    metrics[0][group][1] += one[N + 3];
    metrics[0][group][2]++;
    double fraction = 1.0 / (trainG * (double)counts[group]);
    loss += one[N] * fraction;
    if (parallelDomains)
      continue;
    if (r->strategy) {
      if (seen[group]) {
        observeD(domainCells, group * K * 2, mean, K, domainBaseWord, false);
        totalReads += K * 2;
      } else
        memset(mean, 0, K * 8);
      for (int i = 0; i < K; i++)
        mean[i] += one[i] / counts[group];
      persistD(domainCells, group * K * 2, mean, K, domainBaseWord, false);
      totalWrites += K * 2;
      seen[group] = 1;
      memset(mean, 0, K * 8);
    } else {
      if (k) {
        observeD(domainCells, 0, gradient, K, domainBaseWord, false);
        totalReads += K * 2;
      }
      for (int i = 0; i < K; i++)
        gradient[i] += fraction * one[i];
      persistD(domainCells, 0, gradient, K, domainBaseWord, false);
      totalWrites += K * 2;
      memset(gradient, 0, K * 8);
    }
  }
  closeRowGroup(r, false);
  r->writes = r->reads = 0;
  r->phase = 7;
  r->stage = 2;
  if (r->strategy) {
    for (int a = 0; a < trainG; a++) {
      int group = trainOrder[a];
      observeD(domainCells, group * K * 2, domain + a * K, K, domainBaseWord,
               false);
      totalReads += K * 2;
      if (mask) {
        double *projected = domain + (size_t)a * K;
        for (int i = 0; i < K; i++) {
          if (!finiteD(projected[i])) {
            error = 44;
            goto done;
          }
          if (!normMask[indices ? indices[i] : i])
            projected[i] = 0;
        }
        // Balance the actual allowed subspace, committing and observing the
        // projected means in the same canonical coordinates before Gram.
        persistD(domainCells, group * K * 2, projected, K, domainBaseWord,
                 false);
        totalWrites += (uint64_t)K * 2;
        memset(projected, 0, K * 8);
        observeD(domainCells, group * K * 2, projected, K, domainBaseWord,
                 false);
        totalReads += (uint64_t)K * 2;
        if (K)
          r->spanPasses++;
      }
    }
    double gram[49] = {0}, coefficients[7], products[7];
    for (int a = 0; a < trainG; a++)
      coefficients[a] = 1.0 / trainG;
    for (int a = 0; a < trainG; a++)
      for (int b = 0; b <= a; b++) {
        double v = 0;
        for (int i = 0; i < K; i++)
          v += domain[a * K + i] * domain[b * K + i];
        gram[a * trainG + b] = gram[b * trainG + a] = v;
      }
    geo(r, gram, trainG * trainG);
    geo(r, coefficients, trainG);
    for (int it = 0; it < 2048; it++) {
      double squared = 0, least = INFINITY;
      int index = 0;
      for (int a = 0; a < trainG; a++) {
        double v = 0;
        for (int b = 0; b < trainG; b++)
          v += gram[a * trainG + b] * coefficients[b];
        products[a] = v;
        squared += v * coefficients[a];
        if (v < least) {
          least = v;
          index = a;
        }
      }
      const double gap = squared - least;
      if (!finiteD(squared) || !finiteD(gap)) {
        error = 44;
        goto done;
      }
      if (gap <= 1e-10)
        break;
      double denominator = squared + gram[index * trainG + index] - 2 * least;
      if (!(denominator > 0) || !finiteD(denominator)) {
        error = 44;
        goto done;
      }
      double fraction = gap / denominator;
      if (fraction > 1)
        fraction = 1;
      if (fraction < 0)
        fraction = 0;
      for (int a = 0; a < trainG; a++)
        coefficients[a] *= 1 - fraction;
      coefficients[index] += fraction;
    }
    geo(r, gram, trainG * trainG);
    geo(r, coefficients, trainG);
    for (int i = 0; i < K; i++) {
      double v = 0;
      for (int a = 0; a < trainG; a++)
        v += coefficients[a] * domain[a * K + i];
      gradient[i] = v;
    }
    gradientSpan(r, gradient, K);
  } else {
    observeD(domainCells, 0, gradient, K, domainBaseWord, false);
    totalReads += K * 2;
  }
  if (mask) {
    for (int i = 0; i < K; i++)
      if (!normMask[indices ? indices[i] : i])
        gradient[i] = 0;
    gradientSpan(r, gradient, K);
  }
  double squared = 0;
  for (int i = 0; i < K; i++) {
    if (!finiteD(gradient[i])) {
      error = 44;
      goto done;
    }
    squared += gradient[i] * gradient[i];
  }
  const double gradNorm = sqrt(squared),
               fraction = gradNorm > r->clipNorm ? r->clipNorm / gradNorm : 1;
  int selected = 0;
  for (int i = 0; i < N; i++) {
    const double derivative = selected < K && (!indices || indices[selected] == i)
                                  ? gradient[selected++] : 0;
    const int half = weightHalf + i, word = half / 2, shift = (half % 2) * 16;
    const uint32_t old = uncell(nextPacked[word], (uint32_t)word);
    const double w = (double)(int16_t)(old >> shift) / 1024,
                 v = (w - r->learningRate * fraction * derivative) * 1024;
    double q = floor(v);
    if (v - q >= .5)
      q += 1;
    if (q > 32767)
      q = 32767;
    if (q < -32768)
      q = -32768;
    if ((int16_t)q != (int16_t)(old >> shift))
      r->changedCoefficients++;
    out[i] = q;
    const uint32_t value =
        (old & ~(65535u << shift)) | ((uint32_t)(uint16_t)(int16_t)q << shift);
    nextPacked[word] = cell(value, (uint32_t)word);
    if (uncell(nextPacked[word], (uint32_t)word) != value) {
      error = 45;
      goto done;
    }
  }
  totalWrites += r->writes + N;
  totalReads += r->reads + N;
  freeRow(r);
  r->scoring = 1;
  // Match Core's exact quantization fast path: unchanged signed Int16
  // coefficients produce the same TRAIN answers. Keep every coefficient
  // write/verification above and freshly score every held-out row below.
  // Private multistep callers perform the next derivative on these updated
  // coordinates. Core scores TRAIN_AFTER only after the final SGD step.
  r->trainAfterRows = !r->intermediateTrain && r->changedCoefficients ? train : 0;
  if (!r->changedCoefficients)
    memcpy(metrics[1], metrics[0], sizeof(metrics[1]));
  const int scoreFirst = r->trainAfterRows ? 0 : train,
            scoreCount = r->trainAfterRows + valid;
  // The updated coordinates are a distinct stage authority. Observe them
  // after joining initial workers, and only if a fresh scoring row uses them.
  if (scoreCount) {
    for (int i = 0; i < N; i++) {
      int half = weightHalf + i, word = half / 2;
      uint32_t value = uncell(nextPacked[word], (uint32_t)word);
      stageWeights[i] = (double)(int16_t)(value >> ((half % 2) * 16)) / 1024;
    }
    totalReads += N;
    r->stageWeightObservations += N;
    transposeStage(r, c);
  }
  openRowGroup(r, nextPacked, packedN, tokens, c, scoreFirst, scoreCount, true,
               0, 0, 0, 0, 0, 0);
  for (int stage = 1; stage < 3; stage++) {
    if (stage == 1 && !r->trainAfterRows)
      continue;
    int begin = stage == 1 ? 0 : train,
        end = stage == 1 ? train : train + valid;
    for (int k = begin; k < end; k++) {
      if (r->directMath && !hostMathSpan(r, r->work, 0, 0)) {
        error = r->error;
        goto done;
      }
      r->stage = stage + 2;
      const int32_t *m = rows + k * 5;
      r->rows = m[1] - 1;
      r->writes = r->reads = 0;
      error = r->rowGroup
                  ? consumeRow(r, k, one)
                  : row(r, nextPacked, packedN, weightHalf, tokens + m[0],
                        layers, F, rank, m[2], m[3], one);
      totalWrites += r->writes;
      totalReads += r->reads;
      freeRow(r);
      if (error)
        goto done;
      int g = m[4];
      metrics[stage][g][0] += one[N + 2];
      metrics[stage][g][1] += one[N + 3];
      metrics[stage][g][2]++;
      if (stage == 2 && r->validationRows) {
        int at = N + r->headerSize + G * 9 + (k - train) * 2;
        out[at] = one[N + 2];
        out[at + 1] = one[N + 3];
      }
    }
  }
  closeRowGroup(r, false);
  for (int stage = 0; stage < 3; stage++)
    for (int g = 0; g < G; g++)
      if (metrics[stage][g][2]) {
        metrics[stage][g][0] /= metrics[stage][g][2];
        metrics[stage][g][1] /= metrics[stage][g][2];
      }
  for (int stage = 0; stage < 3; stage++) {
    double l = 0, a = 0;
    int n = stage == 2 ? valG : trainG,
        *order = stage == 2 ? valOrder : trainOrder;
    for (int j = 0; j < n; j++) {
      int g = order[j];
      l += metrics[stage][g][0];
      a += metrics[stage][g][1];
    }
    out[N + stage * 2] = n ? l / n : 0;
    out[N + stage * 2 + 1] = n ? a / n : 0;
  }
  out[N + 6] = gradNorm;
  out[N + 7] = loss;
  out[N + 8] = (double)totalWrites;
  out[N + 9] = (double)totalReads;
  for (int stage = 0; stage < 3; stage++)
    for (int g = 0; g < G; g++)
      for (int f = 0; f < 3; f++)
        out[N + r->headerSize + stage * G * 3 + g * 3 + f] =
            metrics[stage][g][f];
  if (r->packedOutput)
    memcpy(r->packedOutput, nextPacked, packedN * 4);
  finishNativeStatistics(r, out, N);

done:
  closeRowGroup(r, true);
  freeRow(r);
  for (int i = 0; i < r->batchAllocations; i++)
    free(r->batchAllocs[i]);
  r->batchAllocations = 0;
  return error ? r->error ? r->error : error : r->error;
}
static NV argumentError(NE e, const char *message) {
  bool pending = false;
  nPending(e, &pending);
  if (!pending)
    nThrow(e, "NATIVE_CAUSAL_INVALID", message);
  return 0;
}
static int scoreBatch(Run *r, const uint32_t *packed, int packedN,
                      const uint16_t *tokens, int tokensN, const int32_t *c,
                      double *out) {
  const int count = c[6], N = c[7], G = r->groupCount, half = c[8];
  const int32_t *rows = c + r->configBase;
  double *weights = (double *)calloc(N, 8), *one = (double *)calloc(N + 6, 8);
  double *transposed = simdCodecEnabled ? (double *)calloc(N, 8) : 0;
  r->batchAllocs[0] = weights;
  r->batchAllocs[1] = one;
  r->batchAllocs[2] = transposed;
  r->batchAllocations = 3;
  r->stageTranspose = transposed;
  r->stageTransposeBytes = transposed ? (size_t)N * 8 : 0;
  r->batchOperandBytes = (size_t)(2 * N + 6) * 8 + r->stageTransposeBytes;
  int error = 0;
  if (!weights || !one || (simdCodecEnabled && !transposed)) {
    error = 41;
    goto done;
  }
  for (int i = 0; i < N; i++) {
    int at = half + i, word = at / 2;
    uint32_t value = uncell(packed[word], (uint32_t)word);
    weights[i] = (double)(int16_t)(value >> ((at % 2) * 16)) / 1024;
  }
  r->stageWeights = weights;
  transposeStage(r, c);
  r->stageWeightObservations = N;
  r->scoring = 1;
  r->stage = 5;
  uint64_t writes = 0, reads = N;
  double metrics[7][3] = {0};
  int order[7], groups = 0;
  for (int index = 0; index < count; index++) {
    const int32_t *m = rows + index * 5;
    if (m[1] < 2 || m[1] > 33 || m[1] - 1 > c[9] || m[0] < 0 ||
        m[0] > tokensN - m[1] || m[4] < 0 || m[4] >= G || m[2] < 0 ||
        m[3] < 1 || m[2] > m[1] - 1 - m[3]) {
      error = 42;
      goto done;
    }
  }
  if (r->directMath && !hostMathSpan(r, r->work, 0, 0)) {
    error = r->error;
    goto done;
  }
  openRowGroup(r, packed, packedN, tokens, c, 0, count, true, 5, 0, 0, 0, 0, 0);
  for (int index = 0; index < count; index++) {
    if (r->directMath && !hostMathSpan(r, r->work, 0, 0)) {
      error = r->error;
      goto done;
    }
    const int32_t *m = rows + index * 5;
    r->rows = m[1] - 1;
    r->writes = r->reads = 0;
    error = r->rowGroup ? consumeRow(r, index, one)
                        : row(r, packed, packedN, half, tokens + m[0], c[1],
                              c[3], c[4], m[2], m[3], one);
    writes += r->writes;
    reads += r->reads;
    freeRow(r);
    if (error)
      goto done;
    int group = m[4];
    if (!metrics[group][2])
      order[groups++] = group;
    metrics[group][0] += one[N + 2];
    metrics[group][1] += one[N + 3];
    metrics[group][2]++;
    if (r->validationRows) {
      int at = N + r->headerSize + G * 9 + index * 2;
      out[at] = one[N + 2];
      out[at + 1] = one[N + 3];
    }
  }
  closeRowGroup(r, false);
  double loss = 0, accuracy = 0;
  for (int i = 0; i < groups; i++) {
    int group = order[i];
    metrics[group][0] /= metrics[group][2];
    metrics[group][1] /= metrics[group][2];
    loss += metrics[group][0];
    accuracy += metrics[group][1];
  }
  out[N] = loss / groups;
  out[N + 1] = accuracy / groups;
  out[N + 8] = (double)writes;
  out[N + 9] = (double)reads;
  for (int group = 0; group < G; group++)
    for (int field = 0; field < 3; field++)
      out[N + 16 + group * 3 + field] = metrics[group][field];
  if (r->packedOutput)
    memcpy(r->packedOutput, packed, packedN * 4);
  finishNativeStatistics(r, out, N);
done:
  closeRowGroup(r, true);
  freeRow(r);
  for (int i = 0; i < r->batchAllocations; i++)
    free(r->batchAllocs[i]);
  r->batchAllocations = 0;
  return error ? r->error ? r->error : error : r->error;
}
static NV nativeBatchRun(NE e, NI info, bool version2, bool directMath,
                         bool scoreOnly) {
  NV a[11], ab[10], global, ret;
  size_t argc = 11, length[10], offset[10], bufferBytes[10];
  int type[10], callbackType;
  void *data[10];
  const int count = version2 ? 10 : 6, arguments = version2 ? 11 : 7;
  if (ng(e, info, &argc, a, 0, 0) || argc != (size_t)arguments)
    return argumentError(e, "Invalid native causal argument count");
  if (directMath && (!v8Exp || !v8Log))
    return argumentError(e, "Direct installed V8 Math is unavailable");
  for (int i = 0; i < count; i++) {
    int arg = i < 6 ? i : i + 1;
    bool isBuffer = false;
    void *bufferData;
    if (na(e, a[arg], &type[i], &length[i], &data[i], &ab[i], &offset[i]) ||
        nIsBuffer(e, ab[i], &isBuffer) || !isBuffer ||
        nBuffer(e, ab[i], &bufferData, &bufferBytes[i]))
      return argumentError(
          e, "Only live, non-shared ArrayBuffer typed arrays are accepted");
    for (int j = 0; j < i; j++) {
      bool same = false;
      if (nEqual(e, ab[i], ab[j], &same) || same)
        return argumentError(e, "Argument buffers must not alias");
    }
  }
  if (type[0] != 6 || type[1] != 4 || type[2] != 5 || type[3] != 8 ||
      type[4] != 8 || type[5] != 8 || length[2] < (version2 ? 12u : 191u) ||
      length[2] > (version2 ? 334u : 191u) || nType(e, a[6], &callbackType) ||
      callbackType != 7 || nGlobal(e, &global))
    return argumentError(e, "Invalid native causal argument type");
  int32_t config[334];
  memcpy(config, data[2], length[2] * 4);
  const int D = config[0], T = config[9], N = config[7], H = config[2],
            half = config[8], train = config[5], valid = config[6],
            G = version2 ? config[10] : 6, base = version2 ? 12 : 11;
  if (H < 1 || D < 2 || D > 64 || D % H || T < 1 || T > 32 || N < 1 ||
      N > 100000 || config[1] < 1 || config[1] > GG_NATIVE_MAX_LAYERS || config[3] < 8 ||
      config[3] > 256 || config[4] < 0 || config[4] > 64 ||
      train < (scoreOnly ? 0 : 1) || train > 32 || valid < 0 || valid > 32 ||
      G < 1 || G > 7 || half < 0 || half > 2000000 ||
      (length[2] != (size_t)(base + (train + valid) * 5) &&
       (!version2 || (length[2] != (size_t)(base + (train + valid) * 5 + 1) &&
                     length[2] != (size_t)(base + (train + valid) * 5 + 2)))) ||
      (!version2 &&
       (train != 24 || valid != 12 || config[10] < 0 || config[10] > 1)) ||
      (version2 && (config[11] < 0 || config[11] > 1)) ||
      (scoreOnly && (train != 0 || valid < 1 || config[11] != 0)) ||
      length[0] < ((size_t)half + N + 1) / 2 || length[0] > 1000000 ||
      length[1] > (size_t)(train + valid) * 33 ||
      (length[5] != (size_t)N + (version2 ? 16 : 10) + G * 9 &&
       (!version2 || length[5] != (size_t)N + 16 + G * 9 + valid * 2)) ||
      length[4] < 8192 || length[4] > 65536)
    return argumentError(e, "Native causal dimensions exceed the bounded job");
  int head = D / H;
  int layoutCount = 258 * D;
  for (int b = 0; b < config[1]; b++) {
    layoutCount += D;
    for (int j = 0; j < 4; j++)
      factor(D, D, config[4], &layoutCount);
    layoutCount += D;
    factor(D, config[3], config[4], &layoutCount);
    factor(D, config[3], config[4], &layoutCount);
    factor(config[3], D, config[4], &layoutCount);
  }
  if (layoutCount + D != N)
    return argumentError(e, "Native causal parameter layout mismatch");
  const size_t rowConfigCount = (size_t)(base + (train + valid) * 5);
  const int flags = version2 && length[2] == rowConfigCount + 2
                        ? config[rowConfigCount + 1] : 0;
  if ((flags & ~1) || ((flags & 1) && (scoreOnly || valid)))
    return argumentError(e, "Invalid intermediate native TRAIN flags");
  uint32_t scratchBase = 0;
  if (version2 && length[2] >= rowConfigCount + 1) {
    int32_t requested = config[rowConfigCount];
    if (requested < 0 || requested % 1024 || requested > 134217728 - 1048576)
      return argumentError(e, "Invalid native scratch address range");
    scratchBase = (uint32_t)requested;
    const uint32_t weightFirst = (uint32_t)half / 2,
                   weightLast = ((uint32_t)half + N - 1) / 2;
    if (weightFirst < scratchBase + 1048576 && weightLast >= scratchBase)
      return argumentError(e, "Native scratch overlaps parameter coordinates");
  }
  size_t rc = (size_t)T * head / 2;
  if (head % 2 || length[3] != rc * 4)
    return argumentError(e, "Invalid RoPE dimensions");
  double rate = .1, clip = 1;
  bool needsMask = false;
  if (version2) {
    if (type[6] != 1 || length[6] != (size_t)N || type[7] != 8 ||
        length[7] != 2 || type[8] != 6 || length[8] != length[0] ||
        type[9] != 6 || length[9] != 772)
      return argumentError(e, "Invalid mask, settings or packed output");
    double *settings = (double *)data[7];
    rate = settings[0];
    clip = settings[1];
    if (!finiteD(rate) || rate <= 0 || rate > 1 || !finiteD(clip) ||
        clip <= 0 || clip > 100)
      return argumentError(e, "Invalid learning rate or clip norm");
    for (int i = 0; i < N; i++) {
      unsigned char bit = ((unsigned char *)data[6])[i];
      if (bit > 1)
        return argumentError(e,
                             "Gradient mask must contain only zero/one bits");
      if (!bit)
        needsMask = true;
    }
  }
  // No borrowed model/config/input byte survives a host callback.
  uint32_t *packed = (uint32_t *)malloc(length[0] * 4);
  uint16_t *tokens = (uint16_t *)malloc(length[1] * 2);
  double *rope = (double *)malloc(length[3] * 8);
  double *output = (double *)calloc(length[5], 8);
  uint32_t *packedOutput = version2 ? (uint32_t *)malloc(length[0] * 4) : 0;
  uint32_t *sampleOutput = version2 ? (uint32_t *)calloc(772, 4) : 0;
  unsigned char *mask = needsMask ? (unsigned char *)malloc(N) : 0;
  Run *r = (Run *)calloc(1, sizeof(Run));
  if (!packed || !tokens || !rope || !output || !r ||
      (version2 && (!packedOutput || !sampleOutput)) || (needsMask && !mask)) {
    free(packed);
    free(tokens);
    free(rope);
    free(output);
    free(packedOutput);
    free(sampleOutput);
    free(mask);
    free(r);
    return argumentError(e, "Native causal allocation failed");
  }
  memcpy(packed, data[0], length[0] * 4);
  memcpy(tokens, data[1], length[1] * 2);
  memcpy(rope, data[3], length[3] * 8);
  if (mask)
    memcpy(mask, data[6], N);
  for (size_t i = 0; i < length[3]; i++)
    if (!finiteD(rope[i]) || fabs(rope[i]) > 1.00001) {
      free(packed);
      free(tokens);
      free(rope);
      free(output);
      free(packedOutput);
      free(sampleOutput);
      free(mask);
      free(r);
      return argumentError(
          e, "RoPE coefficients must be finite unit-range observations");
    }
  r->env = e;
  r->callback = a[6];
  r->global = global;
  r->workspace = ab[4];
  r->workspaceValue = a[4];
  r->workOffset = offset[4];
  r->workCount = length[4];
  r->workBytes = bufferBytes[4];
  r->work = (double *)data[4];
  r->width = D;
  r->heads = H;
  r->wn = N;
  r->gradientN = N;
  r->validationRows = version2 && length[5] == (size_t)N + 16 + G * 9 + valid * 2;
  r->workerCount = 1;
  r->directMath = directMath;
  r->intermediateTrain = (flags & 1) != 0;
  r->cellLimit = 1024 * 1024;
  r->cellBaseWord = scratchBase;
  r->cells = (uint32_t *)calloc(r->cellLimit, 4);
  r->groupCount = G;
  r->headerSize = version2 ? 16 : 10;
  r->configBase = base;
  r->strategy = version2 ? config[11] : 1;
  r->maskKind = version2 ? 0 : config[10];
  r->learningRate = rate;
  r->clipNorm = clip;
  r->gradientMask = mask;
  r->packedOutput = packedOutput;
  r->sampleOutput = sampleOutput;
  r->co = rope;
  r->si = rope + rc;
  r->ico = rope + 2 * rc;
  r->isi = rope + 3 * rc;
  int code = 0;
  bool entered = InterlockedCompareExchange(&nativeBusy, 1, 0) == 0;
#if GG_NATIVE_PROFILE
  if (entered) {
    for (int i = 0; i < 8; i++)
      InterlockedExchange64(profileTicks + i, 0);
    memset(profileRows, 0, sizeof(profileRows));
    profileRowCount = profileRowDrops = profileGroupCount = 0;
    profileDuration = 0;
    profileOrigin = profileStart();
  }
#endif
  if (!entered)
    code = 52;
  else if (!r->cells)
    code = 2;
  else if (setjmp(r->escape) == 0)
    code = scoreOnly ? scoreBatch(r, packed, (int)length[0], tokens,
                                  (int)length[1], config, output)
                     : batch(r, packed, (int)length[0], tokens, (int)length[1],
                             config, output);
  else
    code = r->error;
  closeRowGroup(r, true);
  freeRow(r);
  for (int i = 0; i < r->batchAllocations; i++)
    free(r->batchAllocs[i]);
  free(r->cells);
  free(packed);
  free(tokens);
  free(rope);
  free(mask);
  uint64_t completedHostCallbacks = r->hostMathCallbacks;
  int completedDomainGroups = r->parallelDomainGroups;
  int completedChangedCoefficients = r->changedCoefficients,
      completedTrainAfterRows = r->trainAfterRows;
  uint64_t completedStageWeightObservations = r->stageWeightObservations;
  size_t completedStageTransposeBytes = r->stageTransposeBytes,
         completedBatchOperandBytes = r->batchOperandBytes;
  int completedGradientN = r->gradientN;
  int completedTrainWorkers = r->trainWorkerCount,
      completedScoreWorkers = r->scoreWorkerCount;
  free(r);
#if GG_NATIVE_PROFILE
  if (entered)
    profileDuration = profileStart() - profileOrigin;
#endif
  if (entered)
    InterlockedExchange(&nativeBusy, 0);
  bool pending = false;
  nPending(e, &pending);
  if (pending) {
    free(output);
    free(packedOutput);
    free(sampleOutput);
    return 0;
  }
  // Validate every intrinsic buffer again. In particular no detached/resized
  // source or output is accepted, even though all computations owned copies.
  void *destination[10] = {0};
  if (!code)
    for (int i = 0; i < count; i++) {
      int arg = i < 6 ? i : i + 1, nowType;
      size_t nowLength, nowOffset, nowBytes;
      void *nowData, *bufferData;
      NV buffer;
      bool same = false;
      if (na(e, a[arg], &nowType, &nowLength, &nowData, &buffer, &nowOffset) ||
          nowType != type[i] || nowLength != length[i] ||
          nowOffset != offset[i] || nowData != data[i] ||
          nEqual(e, buffer, ab[i], &same) || !same ||
          nBuffer(e, buffer, &bufferData, &nowBytes) ||
          nowBytes != bufferBytes[i]) {
        code = 48;
        break;
      }
      destination[i] = nowData;
    }
  if (!code) {
    memcpy(destination[5], output, length[5] * 8);
    if (version2) {
      memcpy(destination[8], packedOutput, length[0] * 4);
      memcpy(destination[9], sampleOutput, 772 * 4);
    }
    lastHostMathCallbacks = completedHostCallbacks;
    lastParallelDomainGroups = completedDomainGroups;
    lastChangedCoefficients = completedChangedCoefficients;
    lastTrainAfterRows = completedTrainAfterRows;
    lastStageWeightObservations = completedStageWeightObservations;
    lastStageTransposeBytes = completedStageTransposeBytes;
    lastBatchOperandBytes = completedBatchOperandBytes;
    lastGradientN = completedGradientN;
    lastTrainWorkerCount = completedTrainWorkers;
    lastScoreWorkerCount = completedScoreWorkers;
  }
  free(output);
  free(packedOutput);
  free(sampleOutput);
  if (code)
    return argumentError(e,
                         "Native causal job failed without publishing output");
  if (nNumber(e, 0, &ret))
    return 0;
  return ret;
}
static NV nativeBatch(NE e, NI info) {
  return nativeBatchRun(e, info, false, false, false);
}
static NV nativeBatchV2(NE e, NI info) {
  return nativeBatchRun(e, info, true, false, false);
}
static NV nativeBatchV2Direct(NE e, NI info) {
  return nativeBatchRun(e, info, true, true, false);
}
static NV nativeScoreV2(NE e, NI info) {
  return nativeBatchRun(e, info, true, false, true);
}
static NV nativeScoreV2Direct(NE e, NI info) {
  return nativeBatchRun(e, info, true, true, true);
}
static NV nativeV8Math(NE e, NI info) {
  NV args[2], buffer, out;
  size_t argc = 2, length, offset, bytes;
  void *data, *backing;
  int type;
  int32_t operation;
  bool live;
  if (ng(e, info, &argc, args, 0, 0) || argc != 2 ||
      nInt32(e, args[0], &operation) || operation < 0 || operation > 1 ||
      na(e, args[1], &type, &length, &data, &buffer, &offset) || type != 8 ||
      length > 1000000 || nIsBuffer(e, buffer, &live) || !live ||
      nBuffer(e, buffer, &backing, &bytes) || !v8Exp || !v8Log)
    return argumentError(e, "Invalid direct V8 Math reference request");
  double *values;
  if (nNewBuffer(e, length * 8, (void **)&values, &buffer) ||
      nTyped(e, 8, length, buffer, 0, &out))
    return 0;
  V8MATH math = operation == 0 ? v8Exp : v8Log;
  for (size_t i = 0; i < length; i++)
    values[i] = math(((const double *)data)[i]);
  return out;
}
static NV nativeClose(NE e, NI info) {
  (void)info;
  if (InterlockedCompareExchange(&nativeBusy, 1, 0))
    return argumentError(e, "Cannot close native workers during an active job");
  closeRowPool(0);
  // Explicit last-source release is reversible: the next source can create
  // a fresh bounded pool in this same Node host. Reset only after all worker
  // joins, while holding the job guard. Failed initialization and environment
  // cleanup also call closeRowPool and must not reset its active INIT_ONCE.
  InitOnceInitialize(&poolOnce);
  InterlockedExchange(&nativeBusy, 0);
  NV result;
  if (nNumber(e, 0, &result))
    return 0;
  return result;
}
static NV nativeWorkerCount(NE e, NI info) {
  (void)info;
  NV result;
  if (nNumber(e, globalRowPool ? globalRowPool->threads : 0, &result))
    return 0;
  return result;
}
static NV nativeRetainedBytes(NE e, NI info) {
  (void)info;
  NV result;
  // No model, register or pure-address array is retained between jobs.
  // Pool metadata, thread stacks and OS handles are runtime overhead.
  if (nNumber(e, 0, &result))
    return 0;
  return result;
}
static NV nativeProfile(NE e, NI info) {
  (void)info;
  NV buffer, array;
  double *values;
  if (nNewBuffer(e, 8 * sizeof(double), (void **)&values, &buffer) ||
      nTyped(e, 8, 8, buffer, 0, &array))
    return 0;
  for (int i = 0; i < 8; i++)
    values[i] = 0;
#if GG_NATIVE_PROFILE
  LARGE_INTEGER frequency;
  QueryPerformanceFrequency(&frequency);
  for (int i = 0; i < 8; i++)
    values[i] = (double)InterlockedCompareExchange64(profileTicks + i, 0, 0) *
                1000 / (double)frequency.QuadPart;
#endif
  return array;
}
#if GG_NATIVE_PROFILE
// Numeric diagnostic only. The job guard excludes active workers/callback
// reentry, and the returned intrinsic buffer owns a bounded snapshot copy.
static NV nativeRowTimeline(NE e, NI info) {
  (void)info;
  if (InterlockedCompareExchange(&nativeBusy, 1, 0))
    return argumentError(e, "Cannot snapshot row profiling during an active job");
  NV buffer, array;
  double *values;
  const size_t count = 6 + (size_t)profileRowCount * PROFILE_ROW_FIELDS;
  if (nNewBuffer(e, count * sizeof(double), (void **)&values, &buffer) ||
      nTyped(e, 8, count, buffer, 0, &array)) {
    InterlockedExchange(&nativeBusy, 0);
    return 0;
  }
  LARGE_INTEGER frequency;
  QueryPerformanceFrequency(&frequency);
  const double milliseconds = 1000 / (double)frequency.QuadPart;
  values[0] = 1;
  values[1] = profileRowCount;
  values[2] = profileRowDrops;
  values[3] = PROFILE_ROW_FIELDS;
  values[4] = profileGroupCount;
  values[5] = profileDuration * milliseconds;
  for (int i = 0; i < profileRowCount; i++) {
    const ProfileRow *record = profileRows + i;
    double *out = values + 6 + (size_t)i * PROFILE_ROW_FIELDS;
    out[0] = record->queued * milliseconds;
    out[1] = record->start * milliseconds;
    out[2] = record->done * milliseconds;
    out[3] = record->consume * milliseconds;
    out[4] = record->group;
    out[5] = record->slot;
    out[6] = record->index;
    out[7] = record->stage;
    out[8] = record->scoring;
    out[9] = record->tokens;
    out[10] = record->answers;
    out[11] = record->pending;
  }
  InterlockedExchange(&nativeBusy, 0);
  return array;
}
#endif
static NV nativeExecutionStats(NE e, NI info) {
  (void)info;
  NV buffer, array;
  double *values;
  if (nNewBuffer(e, 10 * sizeof(double), (void **)&values, &buffer) ||
      nTyped(e, 8, 10, buffer, 0, &array))
    return 0;
  values[0] = (double)lastHostMathCallbacks;
  values[1] = lastParallelDomainGroups;
  values[2] = lastChangedCoefficients;
  values[3] = lastTrainAfterRows;
  values[4] = (double)lastStageWeightObservations;
  values[5] = (double)lastStageTransposeBytes;
  values[6] = lastGradientN;
  values[7] = (double)lastBatchOperandBytes;
  values[8] = lastTrainWorkerCount;
  values[9] = lastScoreWorkerCount;
  return array;
}
API int node_api_module_get_api_version_v1(void) { return 8; }
API NV napi_register_module_v1(NE e, NV exports) {
  HMODULE h = GetModuleHandleA(0);
#if GG_NATIVE_SIMD_CODEC
  simdCodecEnabled = detectAvx2Codec();
#endif
#define NLOAD(v, t, n)                                                         \
  do {                                                                         \
    v = (t)GetProcAddress(h, n);                                               \
    if (!v)                                                                    \
      return 0;                                                                \
  } while (0)
  NLOAD(ng, NGET, "napi_get_cb_info");
  NLOAD(na, NARR, "napi_get_typedarray_info");
  NLOAD(nc, NCREATE, "napi_create_function");
  NLOAD(ns, NSET, "napi_set_named_property");
  NLOAD(nGlobal, NGLOBAL, "napi_get_global");
  NLOAD(nCall, NCALL, "napi_call_function");
  NLOAD(nTyped, NTYPED, "napi_create_typedarray");
  NLOAD(nNumber, NNUMBER, "napi_create_double");
  NLOAD(nIsBuffer, NISBUFFER, "napi_is_arraybuffer");
  NLOAD(nBuffer, NBUFFER, "napi_get_arraybuffer_info");
  NLOAD(nNewBuffer, NNEWBUFFER, "napi_create_arraybuffer");
  NLOAD(nEqual, NEQUAL, "napi_strict_equals");
  NLOAD(nType, NTYPE, "napi_typeof");
  NLOAD(nThrow, NTHROW, "napi_throw_range_error");
  NLOAD(nPending, NPENDING, "napi_is_exception_pending");
  NLOAD(nCleanup, NCLEANUP, "napi_add_env_cleanup_hook");
  NLOAD(nInt32, NINT32, "napi_get_value_int32");
  v8Exp = (V8MATH)GetProcAddress(h, "?exp@ieee754@base@v8@@YANN@Z");
  v8Log = (V8MATH)GetProcAddress(h, "?log@ieee754@base@v8@@YANN@Z");
  NV fn;
#if GG_NATIVE_PROFILE
  if (nc(e, "rowTimeline", 11, nativeRowTimeline, 0, &fn) ||
      ns(e, exports, "rowTimeline", fn))
    return 0;
#endif
  if (nc(e, "batch", 5, nativeBatch, 0, &fn) || ns(e, exports, "batch", fn))
    return 0;
  if (nc(e, "batchV2", 7, nativeBatchV2, 0, &fn) ||
      ns(e, exports, "batchV2", fn))
    return 0;
  if (nc(e, "batchV2Direct", 13, nativeBatchV2Direct, 0, &fn) ||
      ns(e, exports, "batchV2Direct", fn) ||
      nc(e, "v8Math", 6, nativeV8Math, 0, &fn) ||
      ns(e, exports, "v8Math", fn) || nNumber(e, v8Exp && v8Log ? 1 : 0, &fn) ||
      ns(e, exports, "directMathAvailable", fn))
    return 0;
  if (nc(e, "scoreV2", 7, nativeScoreV2, 0, &fn) ||
      ns(e, exports, "scoreV2", fn) ||
      nc(e, "scoreV2Direct", 13, nativeScoreV2Direct, 0, &fn) ||
      ns(e, exports, "scoreV2Direct", fn))
    return 0;
  if (nNumber(e, 2, &fn) || ns(e, exports, "abiVersion", fn))
    return 0;
  if (nNumber(e, 1, &fn) || ns(e, exports, "validationRowsAvailable", fn) ||
      ns(e, exports, "intermediateTrainAvailable", fn) ||
      nNumber(e, 2, &fn) || ns(e, exports, "coordinateCapacityVersion", fn) ||
      nNumber(e, simdCodecEnabled ? 1 : 0, &fn) ||
      ns(e, exports, "simdProjectionAvailable", fn))
    return 0;
  if (nNumber(e, simdCodecEnabled ? 1 : 0, &fn) ||
      ns(e, exports, "simdCodecAvailable", fn))
    return 0;
  if (nc(e, "close", 5, nativeClose, 0, &fn) || ns(e, exports, "close", fn) ||
      nCleanup(e, closeRowPool, 0))
    return 0;
  if (nc(e, "workerCount", 11, nativeWorkerCount, 0, &fn) ||
      ns(e, exports, "workerCount", fn) ||
      nc(e, "retainedBytes", 13, nativeRetainedBytes, 0, &fn) ||
      ns(e, exports, "retainedBytes", fn))
    return 0;
  if (nc(e, "profile", 7, nativeProfile, 0, &fn) ||
      ns(e, exports, "profile", fn))
    return 0;
  if (nc(e, "executionStats", 14, nativeExecutionStats, 0, &fn) ||
      ns(e, exports, "executionStats", fn))
    return 0;
  return exports;
}
