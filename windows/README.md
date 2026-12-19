# Windows performance experiment

For direct Windows executable generation and the newer CPU results, see [NATIVE.md](NATIVE.md). The following describes the earlier Rust and CUDA path.

Use the windows-performance branch on Windows x64. Run windows\run.cmd with Python 3.11, NumPy, Visual Studio 2022 Build Tools with C++, stable MSVC Rust, CUDA 13.4 and an NVIDIA GPU. Use trusted local sources only. The script compiles and loads native DLLs.

## Scope

bench.py accepts only the score.rt signature shown here with a single expression composed of x, y and wrapping_add, wrapping_sub and wrapping_mul. It maps the function over two fields of eight-word records and sums the results modulo 2^32. It compares normalized polynomial coefficients modulo 2^32 before replacing a matching expression with a shorter equivalent product. It caches subtree results within the process. The simulated edit added three misses and six hits. This checker is separate from AnTT and trusts the parser, code generators and compilers.

CPU output uses rustc -O with native CPU targeting and wrapping arithmetic. The generated parallel loop partitions disjoint ranges and combines wrapping sums. A ridge regression on log timings selects additional layout, thread and rewrite combinations after eight initial measurements. The reported policy charges conversion once per reuse group. Search time is excluded. GPU output uses CUDA with block reductions and a final atomic add. The GPU timings include a scalar readback. Resident input excludes the upload. Neither GPU timing includes packing.

## Observations

One local run on a Ryzen 7 5800X, Rust 1.98.1, CUDA default device, 4,194,307 synthetic records, checksum 1085212938. Times in ms. CPU figures are medians of 21 shuffled rounds. GPU figures are medians of 15 warm runs.

| Case | Rust original | Generated square | Hand-factored Rust |
|---|---:|---:|---:|
| Records, one thread | 5.938 | 6.056 | |
| Packed, one thread | 1.062 | 1.024 | 0.941 |
| Packed, four threads | 0.957 | 0.911 | 0.951 |

The four-thread interquartile ranges were 0.743–1.142, 0.664–1.217 and 0.779–1.244 ms respectively. Rust with plain wrapping-mode operators took 0.832 ms. The search selected original Rust with four threads on packed input. No clear CPU win. Packing alone took 21.257 ms. CUDA took 4.228 ms with upload or 0.059 ms resident. No equivalent Rust GPU kernel was measured. The experiment says little about other workloads.

## Native host work

From the repository root run python windows/build_antt.py check or python windows/build_antt.py build. This copies tracked source paths to windows/out/native and resolves Git text links for Windows. Use a fresh output directory after deleting or renaming sources. Cargo uses stable with the locked dependency versions. This is an experimental host port. The upstream self-hosted Rattle compiler still targets Linux. No proof connects the Windows or CUDA outputs to upstream's Linux model.

On Windows the memory arenas reserve address space and commit as they grow. Recycled pages stay committed. The Unix abort hook and terminal process groups are unavailable, and Linux procfs memory statistics are unavailable. The two renamed Cubical override paths and Mathlib name file allow checkout but regeneration has not been validated.

The Windows x64 AnTT executable built locally with Rust 1.98.1. Run python windows/check_cache.py after building. The checker accepted an identity proof, reused it, refused an invalid edit with TypeMismatch and reused the restored proof. Windows combines the source stamp with a digest of the executable at its installed path. Keep that path and ANTT_CACHE_DIR trusted, set the latter explicitly to a private writable directory and use LF endings. Use --no-cache to force rechecking. Directory identity checks treat Windows folders as unheld. No large-project cache performance claim is made.
