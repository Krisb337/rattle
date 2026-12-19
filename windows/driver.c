// Runtime for the Windows score subset. Each pair contributes one wrapped score.
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <errno.h>
#include <string.h>

extern uint32_t score_sum(const uint32_t *, const uint32_t *, size_t);

static int parse(const char *s, uint32_t *out) {
    if (!*s || strspn(s,"0123456789") != strlen(s)) return 0;
    errno = 0;
    unsigned long long v = strtoull(s, NULL, 10);
    if (errno || v > UINT32_MAX) return 0;
    *out = (uint32_t)v;
    return 1;
}

int main(int argc, char **argv) {
    if (argc < 3 || argc%2 == 0) {
        fputs("usage: score.exe x y [x y ...]\n", stderr);
        return 2;
    }
    size_t n = (argc-1)/2;
    uint32_t *x = malloc(2*n*sizeof(*x));
    if (!x) return 3;
    for (size_t i=0;i<n;i++) {
        if (!parse(argv[2*i+1], &x[i]) || !parse(argv[2*i+2], &x[n+i])) {
            fputs("expected unsigned decimal 32-bit integers\n",stderr);
            free(x);
            return 2;
        }
    }
    printf("%u\n", (unsigned)score_sum(x,x+n,n));
    free(x);
    return 0;
}
