#include <stdint.h>
#include <windows.h>
typedef uint32_t (*kernel)(const uint32_t*, const uint32_t*, size_t);
__declspec(dllexport) double measure(kernel f, const uint32_t *a, const uint32_t *b,
                                     size_t n, unsigned count, uint32_t expected) {
    LARGE_INTEGER start,end,hz;
    QueryPerformanceFrequency(&hz);
    if (f(a,b,n)!=expected) return -1;
    QueryPerformanceCounter(&start);
    for (unsigned i=0; i<count; ++i) {
        if (f(a,b,n)!=expected) return -1;
    }
    QueryPerformanceCounter(&end);
    return (end.QuadPart-start.QuadPart)*1e6/hz.QuadPart/count;
}
