#include <stdio.h>
#include <stdlib.h>

int main(void) {
    char path[4096];
    snprintf(path, sizeof path, "%s/launched", getenv("BLOODMAIL_TEST_RELEASE"));
    FILE *f = fopen(path, "w");
    if (!f) return 1;
    fputs("installed", f);
    return fclose(f) != 0;
}
