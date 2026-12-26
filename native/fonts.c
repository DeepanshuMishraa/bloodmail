// Compile the original static faces directly into read-only data. The OS
// hosts use process-private fonts and never install them on the machine.
#include "fonts.h"
static const uint8_t regular[] = {
#embed "../assets/fonts/Allo-Regular.otf"
};
static const uint8_t medium[] = {
#embed "../assets/fonts/Allo-Medium.otf"
};
static const uint8_t semibold[] = {
#embed "../assets/fonts/Allo-SemiBold.otf"
};
static const uint8_t mono[] = {
#embed "../assets/fonts/GeistMono-Regular.ttf"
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
