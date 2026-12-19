# Native Windows x64 arithmetic backend

The Windows experiment now has two paths. This page describes direct assembly generation. The older bench.py experiment in README.md emits Rust and CUDA.

Run these commands from the windows directory with Python 3.11 and Visual Studio 2022 Build Tools with C++ installed in the default location. Execution requires AVX2. The comparisons also require NumPy and native Rust.

    .\compile.cmd score.rt --out out/square
    .\out\square\score.exe 3 4 5 7
    .\compile.cmd quartic.rt --out out/quartic
    .\out\quartic\score.exe 3 4 5 7
    python compare.py 2
    python compare.py 4

The two programs print 193 and 23137 respectively. They take decimal unsigned 32-bit arguments in pairs, apply the input function and sum modulo 2^32. Comparison builds use out/native-score as scratch space.

## Implementation and boundaries

algebra.py accepts only the exact score signature in score.rt and a restricted expression grammar over x and y with wrapping_add, wrapping_sub and wrapping_mul. It normalizes coefficients modulo 2^32, divides by x, y, x+y and x-y and checks a shorter product by independently normalizing its expression with the same checker. It only factors products with no residual factor except one. Expressions above 120 operations or needing over four temporary registers are unsupported. This is a symbolic equivalence check, separate from AnTT.

native_score.py emits scalar and vector x64 assembly directly. The loop handles 32 pairs per iteration with two partial sums. It folds memory operands, interleaves independent instructions and reuses identical operands. Microsoft ml64 assembles COFF objects. LINK produces DLLs, and CL links the optimized object with a small C command-line driver and static CRT into a PE executable. The kernel uses volatile registers under the Windows x64 ABI and does not call other functions. Rust is only needed for comparison.

Upstream rattle/compiler/backend/link/src/lib.rt emits Linux ELF and targets x86_64-linux. The new path does not consume upstream MIR or implement its ABI, standard library, language frontend or proof guarantees. No Windows or CUDA correctness theorem has been established.

## Results from the Ryzen 7 5800X

Median warm kernel time in microseconds. Each case uses the same packed, offset arrays and one thread. The native harness times repeated function pointer calls in 33 shuffled rounds, excludes build, conversion and process startup and checks every return value. Inputs include overflow cases. Each implementation agreed with NumPy for lengths 0 through 97 and the measured lengths. Rust 1.98.1 used opt-level 3, target-cpu native and wrapping arithmetic.

| Workload | Pairs | Direct without factoring | Optimized | Rust same source | Compact expanded Rust | Hand-factored Rust |
|---|---:|---:|---:|---:|---:|---:|
| Square | 2048 | 0.247 | 0.089 | 0.090 | — | 0.091 |
| Square | 65536 | 7.137 | 3.697 | 3.717 | — | 3.741 |
| Square | 4194307 | 1316 | 1087 | 1165 | — | 1062 |
| Fourth power | 2048 | 1.886 | 0.097 | 0.282 | 0.220 | 0.119 |
| Fourth power | 65536 | 62.139 | 4.729 | 9.446 | 8.112 | 4.700 |
| Fourth power | 4194307 | 4745 | 1664 | 1819 | 1904 | 1632 |

The 65,536-pair fourth-power interquartile ranges were 4.65–5.12 µs optimized, 9.34–9.66 µs same-source Rust, 7.76–8.22 µs compact Rust and 4.62–4.99 µs hand-factored Rust. The expanded example was chosen to stress factoring. At the largest size the timing ranges overlap substantially. The advantage is automatic simplification on a specific expression. There is no evidence of a general speed advantage over well-optimized Rust.

## Windows references

- [x64 calling convention](https://learn.microsoft.com/en-us/cpp/build/x64-calling-convention?view=msvc-170)
- [MASM for x64](https://learn.microsoft.com/en-us/cpp/assembler/masm/masm-for-x64-ml64-exe?view=msvc-170)
- [PE and COFF format](https://learn.microsoft.com/en-us/windows/win32/debug/pe-format)
