// Compile the original faces into read-only data. Linux packaging stores
// each as an independent gzip member, inflated once on first use.
#include "fonts.h"
static const uint8_t regular[] = {
#ifdef BM_GZIP_FONTS
#embed "../assets/fonts/Allo-Regular.otf.gz"
#else
#embed "../assets/fonts/Allo-Regular.otf"
#endif
};
static const uint8_t medium[] = {
#ifdef BM_GZIP_FONTS
#embed "../assets/fonts/Allo-Medium.otf.gz"
#else
#embed "../assets/fonts/Allo-Medium.otf"
#endif
};
static const uint8_t semibold[] = {
#ifdef BM_GZIP_FONTS
#embed "../assets/fonts/Allo-SemiBold.otf.gz"
#else
#embed "../assets/fonts/Allo-SemiBold.otf"
#endif
};
static const uint8_t mono[] = {
#ifdef BM_GZIP_FONTS
#embed "../assets/fonts/GeistMono-Regular.ttf.gz"
#else
#embed "../assets/fonts/GeistMono-Regular.ttf"
#endif
};
const BMFont bm_fonts[BM_FONT_COUNT] = {
    {regular, sizeof(regular)}, {medium, sizeof(medium)},
    {semibold, sizeof(semibold)}, {mono, sizeof(mono)}
};
static const uint8_t notices[] = {
#embed "../assets/fonts/Allo-OFL.txt" suffix(, 10, 10,)
#embed "../assets/fonts/GeistMono-OFL.txt"
};
size_t bm_font_notices(BUFFER(out)) { return copy_out(out, out_len, notices, sizeof(notices)); }
