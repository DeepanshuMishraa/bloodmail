# The Bloodmail mark

Ruby is a sharp-eyed drop of blood. Two ivory fangs catch a folded letter,
with a streak of blood running down its seam. A dark oxblood glass tile carries
the reflected light and the smaller drops at the edges. The quiet center
keeps the outline and ivory envelope clear in the Dock. Inside the app Ruby
sits directly on the window material.

![Bloodmail](bloodmail.png)

[icon.svg](icon.svg) defines the continuous corners, rim and contact shadows.
Keep the transparent [mascot](mascot.png) and the [oxblood texture](oxblood.png)
next to it. The desktop packages use only compiled sizes.

Run `(cd tools/assets && blood run -- icons --app)` from the repository root
with the pinned Blood toolchain, a C compiler, pkg-config, Cairo and librsvg’s
`rsvg-convert` installed to package the ICNS, ICO, PNG, X11
window icon, 256 × 256 premultiplied BGRA welcome asset and the small PNG
embedded in the local browser return page. Pass
`--check` to verify those exports. Only the small compiled assets are needed
at runtime.

Linux uses [simplified artwork](icon-small.svg) at 16, 24 and 32 px. It
shares the original tile outline with the 48, 64, 128 and 256 px renders.
Each size keeps at least one transparent pixel around the tile. The Debian
package installs these PNGs in `hicolor`; the portable ZIP keeps its single
256 px `bloodmail.png`. The same seven renders form `bloodmail.argb`, the
X11 `_NET_WM_ICON` stream of big-endian width, height and straight ARGB words.

<details>
<summary>Mascot prompt for the built-in image generation tool</summary>

Edit the attached transparent Bloodmail red droplet brand mascot. Transform this sweet bird into a menacing, absolutely iconic supernatural blood predator for a meticulously designed native Mac email app. Preserve the distinctive single swept-back pointed red blood-drop silhouette, overall placement, square composition, translucent sculpted enamel and large unmistakable letter. Redesign everything cute. This should feel genuinely dangerous, ominous, premium cinematic survival horror, not friendly, humorous or cartoonish.

A single sculpted drop of wet ruby blood, glossy, with deep almost-black garnet shadows and intensely bright liquid scarlet refractions along its rim. Its front resolves into a sharply cut shadowy, faceless predatory mask, with two narrow perfectly shaped blade-like slits of scorching pale-hot ember light, leaning down to the center for a truly sinister gaze. No pupils, round eyes, eyebrows, beak, nose, cheeks, smile or separate head. At its lower front, a large beautifully beveled tarnished ivory paper envelope is caught between two long sharply pointed ivory vampire fangs that pierce down from the crimson shadow. A single vivid liquid blood drop falls from one fang and streaks across the folded paper. Keep the letter's crisp V fold obvious and aesthetically simple. NO HEART anywhere. Remove the seal entirely. Replace both round hugging hands with tapering slashes of blood glass wrapping the outer edges of the letter like talons. Compose 3-4 bold shapes only for instant recognition at 32 pixels. Express threat through shape and lighting. No busy detailing or filigree. Sculptural rich glass, refined harder studio reflections, blood-red translucency. No background, no tile, no extra objects, text, feet, floor or watermark, no detached splashes, no ground shadow. THE FINISHED ASSET IS ONLY ONE ISOLATED FOREGROUND EMBLEM ON TRUE TRANSPARENT ALPHA. Fit whole silhouette tightly within a square with just a slim even transparent margin.

</details>

<details>
<summary>Oxblood tile prompt for the built-in image generation tool</summary>

A finished, square, edge-to-edge 1:1 background texture plate only, commissioned for the tiny background layer behind a scarlet blood-drop mascot in a premium desktop app icon. No mascot or foreground graphics in this image. Macro studio still life of polished near-black burgundy glass streaked with actual wet, thick, viscous blood. The center 65% of the square must stay extremely dark black-cherry and smooth, uninterrupted negative space. Frame that in dark, luscious clotted red with glossy, thick pools of freshly spilled blood curling in from the edges, several distinctly rounded viscous garnet droplets along the sides, a few pinpoint specks and one or two threatening rivulets slowly running down from the top left. A brilliant thin, sharp scarlet glint catches the liquid, with a fiercer blood-red glow toward the lower right edge. Restrained art direction and deep three-dimensional reflections, sleek and unsettling, dangerous cinematic survival-horror atmosphere. Rich dark oxblood, arterial crimson, near black and lacquer red only. No human, gore scene or body. No text, lettering, objects, symbols or center drop. Absolutely no white ground, no outer border, no rounded corners, no tile, no vignette framing shape. The wet glass texture fills the entire square right to all four edges.

</details>

## Welcome artwork

The small [OAuth key](interface/oauth-key.svg) is an original Bloodmail mark.
Its bow has a drop-shaped opening. Rebuild the glyph atlas with
`(cd tools/assets && blood run -- icons --atlas)`. To verify the atlas and
all app icons together, run `(cd tools/assets && blood run -- icons --check)`.

[The offline renderer](../tools/welcome_art.cpp) bakes optical depth, liquid
normals and reflected light into four sheets. It also draws the droplet,
switch track and five smaller workspace surfaces. A shared
[pressure field](../native/liquid.h) moves the native textures and reacts to
droplet impacts. The app keeps no extra lighting maps or animation frames.
[Welcome motion](../src/ui/liquid.blood) settles after inactivity and wakes
on input. The [workspace](../src/ui/rim.blood) responds to navigation and
clicks, then sleeps between interactions. Both honor Reduce Motion.

To regenerate the PNGs in [welcome](welcome), use a C++17 compiler and
libpng from the repository root.

```sh
mkdir -p build
c++ -O3 -std=c++17 tools/welcome_art.cpp -lpng -o build/welcome-art
build/welcome-art assets/welcome
```
