// Bake liquid surfaces with studio lighting and optical absorption.
// The desktop deforms the shaded sheets without allocating new frames.
// Run from the repository root with a C++17 compiler and libpng.
// c++ -O3 -std=c++17 tools/welcome_art.cpp -lpng -o build/welcome-art
// build/welcome-art assets/welcome
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <filesystem>
#include <initializer_list>
#include <png.h>
#include <string>
#include <vector>

using std::clamp;
using std::max;
using std::min;
using std::sqrt;

namespace {
constexpr int Side = 448, Samples = 3, N = Side * Samples;
constexpr float Unit = 360.f / N;

struct V {
    float x, y, z;
    V operator+(V b) const { return {x + b.x, y + b.y, z + b.z}; }
    V operator-(V b) const { return {x - b.x, y - b.y, z - b.z}; }
    V operator*(float f) const { return {x * f, y * f, z * f}; }
    float dot(V b) const { return x * b.x + y * b.y + z * b.z; }
    V normal() const { return *this * (1.f / sqrt(dot(*this))); }
};

float ramp(float v) {
    v = clamp(v, 0.f, 1.f);
    return v * v * (3.f - 2.f * v);
}

float union_surface(float a, float b, float k) {
    float h = max(0.f, k - std::abs(a - b));
    return max(a, b) + h * h / (4 * k);
}

using Map = std::vector<float>;

void relax(Map &layer);

// Sweep a variable-radius ball along a Catmull–Rom spline. A
// cross-section is a spherical cap. Large puddles flatten under gravity.
struct Liquid {
    Map surface = Map(N*N, -1e5f), sweep = Map(N*N, -1e5f);
    int l, t, r, b;
    void start() { l = t = N; r = b = 0; }

    void sphere(V p) {
        float radius = max(.22f, p.z);
        int x0 = max(0, int((p.x - radius - 26) / Unit)), x1 = min(N, int((p.x + radius + 26) / Unit) + 1);
        int y0 = max(0, int((p.y - radius - 26) / Unit)), y1 = min(N, int((p.y + radius + 26) / Unit) + 1);
        l = min(l, x0); r = max(r, x1); t = min(t, y0); b = max(b, y1);
        float flatten = 1.f / (1 + radius * .0145f);
        for (int j = y0; j < y1; ++j) {
            float dy = Unit*(j+.5f) - p.y, height = radius*radius - dy*dy;
            for (int i = x0; i < x1; ++i) {
                float dx = Unit*(i+.5f) - p.x;
                float q = (height - dx*dx)*flatten*flatten;
                sweep[j*N+i] = max(sweep[j*N+i], q);
            }
        }
    }

    void join(float blend) {
        for (int j = t; j < b; ++j) for (int i = l; i < r; ++i) {
            size_t k = j*N+i;
            float v = sweep[k];
            if (v > -1e4f) {
                surface[k] = union_surface(surface[k], v, blend*5.7f + .47f*max(v, 0.f));
                sweep[k] = -1e5f;
            }
        }
    }

    void run(std::initializer_list<V> knots, float blend = 12) {
        start();
        auto p = knots.begin();
        int n = int(knots.size());
        for (int i = 0; i < n-1; ++i) {
            auto a = p[max(0, i-1)], b = p[i], c = p[i+1], d = p[min(n-1, i+2)];
            int count = 2 + int(sqrt((c-b).dot(c-b)) / clamp(min(b.z,c.z)*.032f, .14f, 1.5f));
            for (int k = 0; k <= count; ++k) {
                float t = float(k) / count;
                sphere(b + ((c-a) + (a*2 - b*5 + c*4 - d + (b*3 - a - c*3 + d)*t)*t)*(.5f*t));
            }
        }
        join(blend);
    }

    void beads(std::initializer_list<V> drops) {
        // Relax the junctions before placing separate droplets. Keep the
        // narrow capillary threads while rounding the broad junctions.
        relax(surface);
        for (V d : drops) { start(); sphere(d); join(.1f); }
    }

    // The mailbox has narrower gutters than the welcome screen. Draw an
    // independent meniscus along each rim, with the pendant drops and
    // catch points in the outer 8 pt. Keep control centers free.
    void rim(int variant) {
        if (variant == 4) {
            // A second pool sits in the open part of the mailbox title
            // bar. Its pendant aligns with the active folder marker.
            run({{2,-5,6},{37,-6,9},{64,-14,22},{114,-6,24},{142,-8,20},
                 {184,-10,21},{239,-11,28},{262,-2,31},{292,-12,32},
                 {325,-17,34},{344,-6,12},{358,-2,3}},9);
            run({{275,1,18},{288,16,15},{308,25,11},{325,30,7.3f},
                 {330,46,6.2f},{332,70,4.7f},{331,79,10}},6);
            run({{186,1,9},{207,13,7.5f},{209,22,4},{208,32,5.75f}},4);
            run({{104,6,6},{87,14,4},{80,16,4.7f}},4);
            beads({{56,16,3.8f},{68,20,1.7f},{86,26,2.1f},{133,21,4.2f},{142,32,1.95f},
                   {185,20,3.2f},{204,49,4.55f},{220,32,2.5f},{266,44,2.5f},
                   {292,38,5.3f},{298,47,1.7f},{308,69,2.2f},{343,58,3.1f}});
        } else if (variant == 0) {
            run({{-21,44,32},{-4,10,33},{29,-5,19},{67,-9,16},{107,-5,13},{144,-11,19},
                 {187,-5,10},{202,-3,8},{242,-7,11},{267,-1,4},{298,-4,4}},6);
            run({{-6,12,25},{-9,48,20},{-5,83,10},{1,110,7},{7,128,5},{8,144,3},{9,155,6.7f}},5);
            run({{112,1,7},{132,7,5},{143,9,4},{146,13,4.7f}},5);
            run({{187,-2,7},{193,6,3},{202,8,2.4f}},5);
            beads({{116,13,2.3f},{154,20,2.5f},{166,14,1.7f},{195,14,2.2f},
                   {234,9,2.2f},{276,6,1.7f},{20,94,1.8f},{13,103,2.9f}});
        } else if (variant == 1) {
            run({{-19,48,25},{-10,15,28},{14,-10,21},{44,-5,12},{88,-7,12},
                 {119,-11,17},{168,-5,9},{198,-6,9},{239,-9,13},{258,-2,4},{274,0,1.5f}},5);
            run({{-6,18,18},{-6,43,12},{-3,68,12},{-4,99,10},{2,122,6.8f},
                 {7,132,5},{8,145,3.3f},{7.5f,154,6.7f}},5);
            run({{228,-2,5.9f},{233,4,4},{242,12,2.8f},{248,15,4.3f}},3);
            beads({{227,11,1.8f},{256,18,2.2f},{268,12,2.9f},{274,17,.9f},{16,112,2.2f}});
        } else if (variant == 2) {
            run({{-24,68,27},{-4,35,18},{3,10,18},{45,-5,12},{86,-5,16},
                 {126,-6,12},{158,-8,13},{191,-10,12},{235,-5,9},{264,-7,9},{286,-2,2.5f}},5);
            run({{-5,131,5},{1,106,5},{3,91,6},{-3,67,10},{0,38,12}},4);
            run({{5,24,11},{9,42,6},{9,50,5.6f}},5);
            run({{21,7,7},{32,11,5},{47,13,3.2f}},3);
            beads({{7,126,2.6f},{13,112,1.6f},{17,84,2.4f},{63,14,2.7f},{108,17,1.8f},{129,11,2.9f}});
        } else {
            run({{-17,60,27},{-5,26,21},{2,8,27},{32,1,14},{49,-4,13},
                 {82,-5,11},{105,-2,12},{140,-10,14},{177,-8,13},{203,-6,8},{238,-6,6}},6);
            run({{2,25,14},{-6,72,13},{-4,102,11},{0,130,6},{6,145,4},{9,152,5.1f}},5);
            run({{8,20,11},{11,31,5},{8,47,5.6f},{5,65,3}},5);
            run({{7,18,11},{21,19,6},{38,16,3},{56,15,4}},4);
            beads({{8,174,3.4f},{14,164,1.7f},{12,99,2.4f},{20,56,1.5f},
                   {67,17,2.4f},{75,14,1.2f},{125,13,1.6f},{161,10,2.5f}});
        }
    }

    void corner(int variant) {
        // Coordinates start at the outer corner. Top glass carries the
        // hanging rivulets, the lower corners catch their splashes.
        if (variant == 0) {
            run({{-23,165,27},{-33,107,63},{-12,32,93},{44,5,75},{109,-20,63},{202,-33,41},{267,-11,11}});
            run({{-2,65,57},{47,65,45},{100,32,36},{169,29,17},{230,8,7},{275,6,9}}, 65);
            run({{10,83,42},{32,117,25},{39,161,13},{37,197,6.1},{41,221,5.2},{41,239,10},{39,251,13}}, 49);
            run({{7,134,25},{-2,179,20},{-9,225,17},{-2,256,7},{-2,286,9}});
            run({{70,66,23},{81,86,24},{99,102,12},{111,122,5.8},{109,142,3.6},{107,155,6.9}}, 30);
            run({{94,66,4},{118,60,8},{146,52,5},{162,44,3},{189,37,5}}, 6);
            run({{212,9,10},{218,25,5},{234,29,4.7}}, 6);
            beads({{36,294,1.9},{50,183,1.5},{69,160,4},{93,150,1.8},
                   {104,192,1.45},{134,110,2.4},{171,75,1.1},{177,51,2.1},
                   {201,38,1.55},{255,34,2.85},{290,13,2.25},{305,10,5.8},{321,19,1.1}});
        } else if (variant == 1) {
            run({{-31,204,36},{-46,141,74},{-17,79,80},{18,19,76},{103,-21,77},{188,-19,52},{236,-25,30}});
            run({{41,12,59},{101,28,47},{150,34,27},{196,29,18},{256,0,9},{285,-2,11}}, 58);
            run({{25,65,56},{53,105,37},{43,140,21},{12,181,15},{7,215,7},{8,236,10}}, 83);
            run({{89,44,30},{123,72,16},{134,94,9},{133,124,5},{136,148,5.5},{135,165,11}}, 35);
            run({{166,34,14},{193,54,10},{215,53,4},{222,56,4.8}}, 9);
            run({{67,90,9},{80,118,7},{85,137,3.7},{85,153,2.4},{85,158,5.2}}, 12);
            run({{31,135,13},{34,169,10},{39,181,4},{38,199,2},{39,207,4.6}}, 8);
            beads({{6,290,2.4},{73,182,2.2},{93,177,1.4},{137,215,1.9},
                   {164,106,2.2},{193,82,3.2},{202,76,1.1},{256,45,1.45},{271,21,5.2},
                   {297,23,2.2},{319,9,3.4},{331,14,1.1},{119,145,1.3}});
        } else if (variant == 2) {
            run({{-25,179,29},{-30,130,62},{5,40,111},{90,-6,86},{182,-16,65},{250,-20,43},{315,-8,14}});
            run({{6,105,42},{18,137,32},{34,164,18},{62,191,10},{73,214,6.5},{70,231,3.2},{64,238,5.8}}, 52);
            run({{-3,158,28},{5,202,18},{3,239,10},{8,260,5},{9,273,6}}, 30);
            run({{27,82,55},{72,108,33},{111,99,23},{148,71,16},{188,52,13},{230,47,8},{257,50,5.4}}, 51);
            run({{70,99,20},{94,132,17},{104,143,10},{128,151,5.3},{158,152,4.7},{169,155,7.3}}, 18);
            run({{143,34,29},{217,24,16},{258,30,9},{282,25,4},{294,27,6.1}}, 18);
            run({{73,28,69},{133,21,40},{174,34,20}}, 80);
            beads({{68,277,1.4},{37,230,3.2},{44,224,.9},{12,292,2.25},{81,210,1.2},
                   {135,190,2},{178,173,3.75},{188,179,1.3},{219,103,1.9},
                   {224,73,3.1},{269,59,3.8},{280,63,1.5},{321,21,3.6},{340,13,1.5}});
        } else {
            run({{-33,198,39},{-26,130,87},{13,51,98},{85,10,93},{150,-12,71},{236,-18,38},{305,-9,16}});
            run({{5,105,47},{45,132,35},{83,155,21},{106,163,14},{115,179,8},{124,201,4.2},{131,211,6.8}}, 43);
            run({{12,122,35},{25,169,24},{10,215,14},{16,241,6.6},{19,254,8.5}}, 30);
            run({{51,70,53},{101,101,39},{147,75,29},{189,49,21},{239,26,10},{256,30,9.3}}, 58);
            run({{133,55,34},{174,96,19},{199,113,10},{221,117,6.6},{234,113,3.8},{241,108,5.7}}, 23);
            run({{161,21,33},{220,14,20},{273,15,12},{316,7,5},{332,9,7}}, 31);
            beads({{28,278,3.8},{38,290,1.9},{5,303,2.9},{62,235,2},{99,202,4.3},
                   {161,248,1.6},{134,159,2.1},{206,143,4},{274,128,2},
                   {282,79,2.8},{268,49,1.7},{309,37,3.8},{333,26,1.2}});
        }
    }
};

// Bend the broad sheets of liquid while keeping the small drops spherical.
// Sampling the field before shading preserves surface normals through joins.
float at(const Map &image, int x, int y) {
    return image[clamp(y,0,N-1)*N+clamp(x,0,N-1)];
}

void blur(Map &layer, int radius) {
    Map tmp(N*N);
    for (int pass=0; pass<2; ++pass) {
        for (int y=0;y<N;++y) {
            double sum=0;
            for (int x=-radius; x<=radius; ++x) sum+=at(layer,x,y);
            for (int x=0;x<N;++x) {
                tmp[x*N+y]=sum/(2*radius+1);
                sum+=at(layer,x+1+radius,y)-at(layer,x-radius,y);
            }
        }
        layer.swap(tmp);
    }
}

void relax(Map &layer) {
    Map blurred = layer;
    for (auto &q : blurred) q = max(-165.f, q);
    blur(blurred,18);
    blur(blurred,13);
    for (int i=0; i<N*N; ++i) {
        float q=layer[i], s=blurred[i];
        float f = .96f * ramp((s+43.f)/44.f);
        float softened = q + f*clamp(s-q,-9.f-.25f*max(q,0.f),102.f);
        layer[i] = q > 0 ? max(.68f*q,softened) : softened;
    }
}

struct Softbox {
    V normal, u, v;
    float width, height, feather;
    Softbox(V n, float w, float h, float angle, float softness)
        : normal(n.normal()), width(w), height(h), feather(softness) {
        V a = V{-normal.y,normal.x,0}.normal();
        V b = V{-normal.z*a.y,normal.z*a.x,normal.x*a.y-normal.y*a.x};
        u=a*std::cos(angle)+b*std::sin(angle);
        v=b*std::cos(angle)-a*std::sin(angle);
    }
    float light(V r) const {
        float z = r.dot(normal);
        if (z <= 0) return 0;
        float dx = (width*z-std::abs(r.dot(u)))/feather;
        float dy = (height*z-std::abs(r.dot(v)))/feather;
        return ramp(dx+.5f)*ramp(dy+.5f);
    }
};

V shade(float height, V n, float x, float y) {
    static const Softbox reflection({.46f,.7f,.53f},.71f,.03f,.08f,.056f);
    static const Softbox strip({.65f,.37f,.56f},.34f,.153f,-.5f,.12f);
    static const Softbox warm({.32f,.44f,.88f},.38f,.085f,.6f,.13f);
    static const Softbox overhead({-.58f,-.79f,.25f},.81f,.058f,.08f,.052f);
    static const Softbox window({-.52f,-.74f,.52f},.62f,.22f,.13f,.32f);
    static const Softbox side({-.86f,.1f,-.18f},.57f,.041f,-.08f,.042f);
    static const Softbox bounce({.6f,.7f,-.22f},1.6f,.19f,.04f,.16f);
    static const Softbox rim({.98f,-.13f,.12f},.56f,.06f,.04f,.055f);
    static const Softbox soft({.4f,-.51f,.72f},.24f,.064f,-.42f,.058f);
    V ray = n*(2*n.z)-V{0,0,1};
    float fresnel=.035f+.965f*std::pow(clamp(1-n.z,0.f,1.f),5.f);
    float diffuse = clamp(.42f-.38f*n.y-.2f*n.x,0.f,1.f);
    float thickness=height*(1.0f+.18f*std::sin(x*.07f+y*.029f));
    float absorb = std::exp(-.148f*thickness);
    float lid = ramp(.6f+ray.y-.55f*ray.x);
    float red = .004f+.02f*diffuse+.47f*absorb;
    red *= 1.f-.87f*ramp((-ray.y-.26f)*1.8f)*ramp(n.z*5);
    red += .082f*lid*std::exp(-.033f*thickness);
    red += .23f*std::pow(ramp((ray.x+.52f*ray.y-.4f)*1.3f),2.f);
    red += .42f*std::pow(ramp((.47f-ray.x-.65f*ray.y)*.58f),4.f)*std::exp(-.031f*thickness);
    V color{red,.00007f+.0017f*red,.00032f+.011f*red};
    float glow = window.light(ray);
    float white = overhead.light(ray)*23 + side.light(ray)*12 + soft.light(ray)*6
              + reflection.light(ray)*9.f + strip.light(ray)*2;
    color = color*(1-fresnel) + V{1,.96f,.96f}*(white*fresnel)
        + V{1,.54f,.56f}*(glow*fresnel*1.6f + warm.light(ray)*.026f)
        + V{.18f,.0009f,.004f}*ramp((ray.x*ray.x+ray.y*ray.y-.55f)*2.8f)*ramp(1.2f-.9f*ray.x)
        + V{1,.014f,.01f}*bounce.light(ray)
        + V{1,.42f,.31f}*(rim.light(ray)*.72f)
        + V{.14f,.014f,.01f}*(fresnel*.9f);
    return {sqrt(clamp(color.x,0.f,1.f)), sqrt(clamp(color.y,0.f,1.f)),sqrt(clamp(color.z,0.f,1.f))};
}

// The free droplets are composited independently from the attached sheets.
void bead(const std::string &folder) {
    constexpr int size = 80;
    std::array<uint8_t, size*size*4> pixels{};
    for (int i=0;i<size*size;++i) {
        float x=(i%size+.5f-40)/33.f, y=(i/size+.5f-39)/33.f;
        float z=sqrt(max(0.f,1.f-x*x-y*y));
        float a=ramp((1.f-sqrt(x*x+y*y))*33.f+.5f);
        V c=shade(z*12,V{x,y,z}.normal(),25,95);
        if (!a) {
            a=.21f*ramp((1.21f-sqrt(x*x+(y-.055f)*(y-.055f)))*4.5f);
            c=V{.17f,0,.01f};
        }
        auto p=pixels.data()+i*4;
        p[0]=std::lround(255*c.x);p[1]=std::lround(255*c.y);p[2]=std::lround(255*c.z);p[3]=std::lround(255*a);
    }
    png_image img{};
    img.version=PNG_IMAGE_VERSION; img.width=img.height=size; img.format=PNG_FORMAT_RGBA;
    std::string file=folder+"/bead.png";
    if(!png_image_write_to_file(&img,file.c_str(),false,pixels.data(),0,nullptr)) std::exit(1);
}

// A falling drop keeps a round nose and a tapering neck. Bake each
// orientation under the same lights so a lateral drop stays lit from above.
void falling_drop(const std::string &folder, int direction) {
    constexpr int size = 64;
    std::array<uint8_t, size*size*4> pixels{};
    auto field = [direction](float x,float y) {
        float along=direction==0 ? y : direction==1 ? -x : x;
        float across=direction==0 ? x : y;
        float u=clamp((along+29.f)/58.f,0.f,1.f);
        float neck=0.16f+.84f*ramp(u/.67f);
        float belly=1.f-std::pow((along-11.f)/(along<11.f ? 40.f : 18.f),2.f);
        return (17.f*17.f)*neck*neck*belly - across*across;
    };
    for (int i=0;i<size*size;++i) {
        float x=(i%size+.5f)-32.f, y=(i/size+.5f)-32.f;
        float q=field(x,y);
        float gx=field(x-.5f,y)-field(x+.5f,y);
        float gy=field(x,y-.5f)-field(x,y+.5f);
        float a=ramp(.5f+q/std::max(1.f,std::sqrt(gx*gx+gy*gy)));
        if (!a) continue;
        float z=sqrt(max(0.f,q));
        V c=shade(z*.6f,V{gx,gy,2.f*z}.normal(),25,95);
        auto p=pixels.data()+i*4;
        p[0]=std::lround(255*c.x);p[1]=std::lround(255*c.y);p[2]=std::lround(255*c.z);p[3]=std::lround(255*a);
    }
    png_image img{};
    img.version=PNG_IMAGE_VERSION; img.width=img.height=size; img.format=PNG_FORMAT_RGBA;
    std::string file=folder+"/fall-"+std::to_string(direction)+".png";
    if(!png_image_write_to_file(&img,file.c_str(),false,pixels.data(),0,nullptr)) std::exit(1);
}

// A small convex meniscus across the 38 x 22 pt switch track. Use the same
// studio lights as the corner sheets, with a shallower optical path so the
// red is still clear in the narrow strip on the left of the white thumb.
void switch_track(const std::string &folder) {
    constexpr int scale = 4, size = 38 * scale;
    std::array<uint8_t, size * size * 4> pixels{};
    auto surface = [](float x, float y) {
        float a = std::abs(x-19) - 8, b = std::abs(y-19);
        float d = 11 - std::hypot(max(0.f,a), max(0.f,b)) - min(0.f,max(a,b));
        d = union_surface(d, 2.f - std::hypot(x-6.9f, y-29.4f), 2.5f);
        d = union_surface(d, .85f - std::hypot(x-11.9f, y-30.1f), 1.8f);
        if (d <= 0) return 0.f;
        float wave = .36f * std::sin(y*.47f+x*.29f) + .21f*std::cos(x*.52f-y*.25f);
        return 3.15f * sqrt(1 - std::exp(-.45f*d)) + wave * ramp(d/2);
    };
    constexpr float eps = .12f;
    // The thumb always covers the midpoint. Leaving the right side clear
    // lets the thumb uncover the liquid without changing a scroll view's clip.
    for (int j=0; j<size; ++j) for (int i=0; i<size/2; ++i) {
        V total{};
        int count = 0;
        for (int v=0; v<Samples; ++v) for (int u=0; u<Samples; ++u) {
            float x = (i+(u+.5f)/Samples)/scale, y = (j+(v+.5f)/Samples)/scale;
            float z = surface(x,y);
            if (z <= 0) continue;
            V n = V{surface(x-eps,y)-surface(x+eps,y), surface(x,y-eps)-surface(x,y+eps), 2*eps}.normal();
            V c = shade(z*3.1f,n,x*3,y*3);
            static const Softbox sheen({-.36f,-.58f,.78f},.43f,.095f,.35f,.2f);
            float highlight = .55f * sheen.light(n*(2*n.z)-V{0,0,1});
            c = c*(1-highlight) + V{1,.94f,.99f}*highlight;
            float light = .34f + .46f*ramp((y-13)/14) + .13f*std::sin(y*.48f+x*.25f);
            c.x = sqrt(light*light + c.x*c.x*(1-light*light));
            total = total + c;
            count++;
        }
        if (!count) continue;
        auto p = pixels.data() + (j*size+i)*4;
        p[0]=std::lround(255*total.x/count); p[1]=std::lround(255*total.y/count);
        p[2]=std::lround(255*total.z/count); p[3]=std::lround(255.f*count/(Samples*Samples));
    }
    png_image img{};
    img.version=PNG_IMAGE_VERSION; img.width=img.height=size; img.format=PNG_FORMAT_RGBA;
    std::string file=folder+"/switch.png";
    if(!png_image_write_to_file(&img,file.c_str(),false,pixels.data(),0,nullptr)) std::exit(1);
}

// Bake the idle workspace at 2x. Its only moving pieces are the small
// travelling drops, so reading a message needs no per-pixel simulation.
void frame_art(const std::string &folder, int corner) {
    constexpr int samples = 4, side = N/samples;
    Liquid shape;
    shape.rim(corner);
    auto &height=shape.surface;
    auto &shadow=shape.sweep;
    for (int i=0; i<N*N; ++i) {
        float x=(i%N)*Unit, y=(i/N)*Unit;
        float z=sqrt(max(height[i],0.f));
        height[i]=z + (.94f*std::sin(.083f*x+y*.113f+corner) + .47f*std::sin(.23f*y-x*.16f))*ramp(z/7.f);
        shadow[i]=ramp(z/2.f);
    }
    blur(shadow,6);
    blur(shadow,5);
    Map film=height;
    blur(film,5);
    int sx = (corner&1) ? -1 : 1, sy = corner==2 || corner==3 ? -1 : 1;
    std::vector<uint8_t> pixels(side*side*4);
    for (int j=0;j<side;++j) for (int i=0;i<side;++i) {
        V total{};
        float alpha=0;
        for (int yy=j*samples; yy<(j+1)*samples; ++yy) for (int xx=i*samples; xx<(i+1)*samples; ++xx) {
            int x=sx==1?xx:N-xx-1,y=sy==1?yy:N-yy-1;
            float z=height[y*N+x];
            if (z>.01f) {
                V n = V{sx*(at(film,x-1,y)-at(film,x+1,y)),
                        sy*(at(film,x,y-1)-at(film,x,y+1)),2*Unit}.normal();
                V c=shade(z*.78f,n,x*Unit,y*Unit);
                c.x=sqrt(.085f + .915f*c.x*c.x);
                total=total+c;
                alpha+=1;
            } else {
                float a=.32f*at(shadow,x-2*sx,y-5*sy);
                alpha+=a;
                total=total+V{.11f,0.f,.015f}*a;
            }
        }
        if (alpha<=0) continue;
        auto p=&pixels[(j*side+i)*4];
        p[0]=std::lround(255*total.x/alpha); p[1]=std::lround(255*total.y/alpha);
        p[2]=std::lround(255*total.z/alpha); p[3]=std::lround(alpha*(255.f/(samples*samples)));
    }
    png_image img{};
    img.version=PNG_IMAGE_VERSION; img.width=img.height=side; img.format=PNG_FORMAT_RGBA;
    std::string file=folder+"/rim-"+std::to_string(corner)+".png";
    if(!png_image_write_to_file(&img,file.c_str(),false,pixels.data(),0,nullptr)) std::exit(1);
}

// A quarter torus carries the wet highlight continuously around each
// rounded corner. The two tangents meet the thin straight-edge films.
void fillet(const std::string &folder, int corner) {
    constexpr int n=32, samples=4;
    std::vector<uint8_t> pixels(n*n*4);
    int sx = (corner==1 || corner==2) ? -1 : 1, sy = corner>=2 ? -1 : 1;
    for (int j=0;j<n;++j) for (int i=0;i<n;++i) {
        V total{};
        int count=0;
        for (int yy=0;yy<samples;++yy) for (int xx=0;xx<samples;++xx) {
            float x=n-i-(xx+.5f)/samples, y=n-j-(yy+.5f)/samples;
            float radius=std::sqrt(x*x+y*y), a=std::atan2(y,x);
            float width=2.65f + 1.4f*std::sin(2*a) + .43f*std::sin(8*a+corner);
            float d=radius-(n-width);
            float h=width*width-d*d;
            if (h<=0) continue;
            float height=std::sqrt(h);
            V normal=V{-d*sx*x/radius,-d*sy*y/radius,height}.normal();
            V c=shade(1.6f*height,normal,x,y);
            c.x=std::sqrt(.085f+.915f*c.x*c.x);
            total=total+c;
            ++count;
        }
        if (!count) continue;
        int x=sx<0?n-i-1:i, y=sy<0?n-j-1:j;
        auto p=&pixels[(y*n+x)*4];
        p[0]=std::lround(255*total.x/count); p[1]=std::lround(255*total.y/count);
        p[2]=std::lround(255*total.z/count); p[3]=std::lround(255.f*count/(samples*samples));
    }
    png_image img{};
    img.version=PNG_IMAGE_VERSION; img.width=img.height=n; img.format=PNG_FORMAT_RGBA;
    std::string file=folder+"/bend-"+std::to_string(corner)+".png";
    if(!png_image_write_to_file(&img,file.c_str(),false,pixels.data(),0,nullptr)) std::exit(1);
}

// Narrow menisci for the workspace. Shade in screen space, so light still
// comes from the same softboxes on the floor, lintel and both uprights.
// Taper to the same cap at the two ends to join unequal lengths cleanly.
void trail(const std::string &folder, int edge) {
    constexpr int samples = 2, width = N/samples, height = 40;
    const bool vertical = edge & 1;
    Liquid liquid;
    liquid.run({{-9,-1,5},{10,-1,5},{39,-.9f,4.2f},{64,-1.7f,6.8f},
                {79,-1.5f,7.4f},{109,-2.1f,5.2f},{143,-1.1f,4.1f},
                {178,-.8f,5.2f},{194,-.4f,5.8f},{232,-2,4.8f},{246,-2,6.2f},
                {257,-1,8.5f},{271,-2,7.6f},{288,-1,5.5f},{318,-1,4.1f},
                {350,-1,5},{369,-1,5}},1);
    if (!edge) {
        liquid.run({{76,2,4.2f},{73,7,2.1f},{73.3f,11.8f,1.58f},{73.1f,14,3.55f}},1);
        liquid.run({{253,4,4.1f},{258,8,2.7f},{260,11,3.25f}},1.4f);
        liquid.run({{279,1,3.2f},{283,4,2.5f},{283,6.4f,1.85f}},1);
        liquid.run({{168,3,2.4f},{170,6,1.9f}},1);
    } else if (vertical) {
        liquid.run({{63,2,3.8f},{72,6,3},{84,6.8f,1.8f},{94,8,2.35f},{101,9.5f,4.9f}},1);
        liquid.run({{218,2,2.2f},{225,4,1.6f},{238,6.5f,3.8f}},1.1f);
        liquid.run({{294,2,1.6f},{305,4,1.85f},{311,6.4f,2.45f}},.6f);
    } else {
        liquid.run({{137,2,2.6f},{162,2,5.2f},{179,3,7.3f},{198,2,4.7f},{207,1,2.7f}},2);
    }
    for (V d : {V{23,6,1.35f}, V{30,7.8f,.83f}, V{55,9.1f,1.6f}, V{59,7.5f,.72f},
                V{81,9.6f,1.35f}, V{114,14,1.9f}, V{119,8,.95f}, V{148,7,2.4f},
                V{218,10,1.3f}, V{226,11,.83f}, V{263,16,1.42f}, V{282,9.8f,1.07f},
                V{301,7.5f,1.14f}, V{333,6.6f,1.46f}}) {
        liquid.start(); liquid.sphere(d); liquid.join(.1f);
    }
    auto &z = liquid.surface;
    for (int j=0; j<height*samples+1; ++j) for (int i=0; i<N; ++i) {
        const float u = i * Unit, v = j * Unit;
        float &q = z[j*N+i];
        q = sqrt(max(q,0.f));
        q += (.28f*std::sin(.23f*u+v*.85f)+.12f*std::cos(.54f*u-.4f*v))*ramp(q/2);
    }
    std::vector<uint8_t> pixels(width*height*4);
    for (int y=0;y<height;++y) for (int x=0;x<width;++x) {
        V rgb{};
        float alpha=0;
        for (int j=y*samples;j<(y+1)*samples;++j) for (int i=x*samples;i<(x+1)*samples;++i) {
            float depth=z[j*N+i];
            if (depth<=.01f) continue;
            float a=at(z,i-1,j)-at(z,i+1,j), b=at(z,i,j-1)-at(z,i,j+1);
            if (edge==1 || edge==2) b=-b;
            if (edge>=2) a=-a;
            V n=V{vertical?b:a,vertical?a:b,2*Unit}.normal();
            V c=shade(depth*1.65f,n,i*Unit,j*Unit);
            c.x=sqrt(.085f + .915f*c.x*c.x);
            rgb=rgb+c; alpha+=1;
        }
        if (!alpha) continue;
        int u = edge>=2 ? width-x-1 : x, v = edge==1 || edge==2 ? height-y-1 : y;
        auto p=&pixels[(vertical ? u*height+v : v*width+u)*4];
        p[0]=std::lround(255*rgb.x/alpha); p[1]=std::lround(255*rgb.y/alpha);
        p[2]=std::lround(255*rgb.z/alpha); p[3]=std::lround(alpha*(255.f/(samples*samples)));
    }
    png_image img{};
    img.version=PNG_IMAGE_VERSION; img.width=vertical?height:width; img.height=vertical?width:height;
    img.format=PNG_FORMAT_RGBA;
    std::string file=folder+"/trail-"+std::to_string(edge)+".png";
    if(!png_image_write_to_file(&img,file.c_str(),false,pixels.data(),0,nullptr)) std::exit(1);
}

// Integrate the material and light at every subpixel before downsampling.
void render(const std::string &folder, int corner) {
    Liquid shape;
    shape.corner(corner);
    auto &height=shape.surface;
    auto &shadow=shape.sweep;
    for (int y=0;y<N;++y) for (int x=0;x<N;++x) {
        int i=y*N+x;
        float a=x*Unit, b=y*Unit;
        float val=sqrt(max(height[i],0.f));
        float waves = 2.1f*std::sin(.047f*a+.02f*b+std::sin(.07f*b)*1.3f+corner)
                     +1.2f*std::cos(.075f*b-.019f*a+1.6f*std::sin(a*.027f))
                     +.32f*std::sin(.17f*b-.11f*a+1.6f*std::cos(b*.14f));
        height[i]=val+waves*ramp(val/18.f);
        shadow[i]=ramp(val/4);
    }
    Map fluid = height;
    blur(fluid,13);
    blur(fluid,11);
    blur(shadow,11);
    blur(shadow,10);
    int sx = (corner&1) ? -1 : 1, sy = corner>=2 ? -1 : 1;
    std::vector<uint8_t> pixels(Side*Side*4);
    for (int j=0;j<Side;++j) for (int i=0;i<Side;++i) {
        V total{};
        float alpha=0;
        for (int yy=j*Samples; yy<(j+1)*Samples; ++yy) for (int xx=i*Samples; xx<(i+1)*Samples; ++xx) {
            int x=sx==1?xx:N-xx-1,y=sy==1?yy:N-yy-1;
            float z=height[y*N+x];
            if (z>.01f) {
                float t=ramp(z/13.f);
                auto value=[&](int i,int j){return at(fluid,i,j)*t+at(height,i,j)*(1-t);};
                V normal = V{sx*(value(x-1,y)-value(x+1,y)),sy*(value(x,y-1)-value(x,y+1)),2*Unit}.normal();
                V c=shade(z,normal,x*Unit,y*Unit);
                total=total+c;
                alpha+=1;
            } else {
                float a=at(shadow,x-3*sx,y-8*sy)*.54f;
                alpha+=a;
                total=total+V{.18f,0,.02f}*a;
            }
        }
        if (alpha<=0) continue;
        auto p=&pixels[(j*Side+i)*4];
        p[0]=std::lround(255*total.x/alpha);
        p[1]=std::lround(255*total.y/alpha);
        p[2]=std::lround(255*total.z/alpha);
        p[3]=std::lround(alpha*(255.f/(Samples*Samples)));
    }
    png_image img{};
    img.version=PNG_IMAGE_VERSION; img.width=img.height=Side; img.format=PNG_FORMAT_RGBA;
    std::string file=folder+"/sheet-"+std::to_string(corner)+".png";
    if(!png_image_write_to_file(&img,file.c_str(),false,pixels.data(),0,nullptr)){
        std::fprintf(stderr,"%s: %s\n",file.c_str(),img.message); std::exit(1);
    }
}
} // namespace

int main(int argc, char **argv) {
    if (argc != 2 && !(argc == 3 && (std::string(argv[2]) == "--trails" || std::string(argv[2]) == "--switch"))) return 2;
    std::filesystem::create_directories(argv[1]);
    if (argc == 3 && std::string(argv[2]) == "--switch") { switch_track(argv[1]); return 0; }
    for (int i=0; i<4; ++i) { trail(argv[1],i); fillet(argv[1],i); }
    for (int i=0; i<3; ++i) falling_drop(argv[1], i);
    if (argc==3) return 0;
    for (int i=0; i<4; ++i) {
        render(argv[1],i);
        frame_art(argv[1],i);
    }
    frame_art(argv[1],4);
    bead(argv[1]);
    switch_track(argv[1]);
}
