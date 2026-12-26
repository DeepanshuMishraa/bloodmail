# The Bloodmail mark

Ruby is a little homing bird with the silhouette of a drop of blood. The red
wings hold a letter close, and a heart seals the fold. The warm paper tile
keeps the silhouette readable over a busy desktop. Inside the app Ruby sits
directly on the window material.

![Bloodmail](bloodmail.png)

The transparent source is [mascot.png](mascot.png). [icon.svg](icon.svg)
provides the continuous corners, paper finish, and contact shadow for the
app icon. Keep both in the same directory.

Run `python3 tools/app_icon.py` from the checkout with librsvg's
`rsvg-convert` and cairocffi installed to package the ICNS, ICO, PNG, X11
window icon, 256 × 256 premultiplied BGRA welcome asset and the small PNG
embedded in the local browser return page. Pass
`--check` to verify those exports. Only the small compiled assets are needed
at runtime.

<details>
<summary>Original artwork prompt for the built-in image generation tool</summary>

Create the final standalone brand mascot for Bloodmail, a thoughtfully designed native Mac email client. One extraordinary, iconic sculptural mark. A tiny homing bird whose entire silhouette is one plump, unmistakable luminous blood-red droplet, cuddling a folded warm ivory envelope to its chest with two short red wings. The single pointed tip of the drop sweeps and curls gently up and to the right like a windswept feather. The silhouette is important. Its squishy rounded lower half, the flipper-like wings hugging the letter around the left and right sides, and no separate head or neck give it a charming reassuring presence. Tiny pair of deep glossy black-coffee vertical oval eyes with delicate catchlights, tiny golden orange bird beak, slight curious tilt. One small red heart in relief precisely where the folded V meets on the cream envelope. The letter should be quite large and perfectly recognizable at 32px. No writing or stamps. Facing viewer with a very slight turn. The character is calm, warm and endearing, like a familiar friend coming home with a letter. Make a very distinct, simple silhouette.

Design quality of a meticulously art-directed high-end macOS application icon. Tactile, sculpted translucent red enamel, with attractive precise reflected highlights and layered rich tones from candy scarlet to deep garnet, finely beveled folds on the warm off-white satin paper, soft studio lighting from the top left. Use bold simple volumes, subtle subsurface light and gentle ambient occlusion where forms touch. Strong legibility. No fur, no drawn outlines, no fussy feather detail. No medical symbolism, gore, drips or splashes, no arms or fingers, no accessories, no feet. Not a sticker, no outline. Original character design. Square composition. Full mascot centered, entire silhouette fits comfortably and fills about 90% of height with a slim even transparent margin. Isolated on real TRANSPARENT alpha, including corners. No floor, circle, shadow on the ground, container, backdrop, rounded square, badge or text. Only this one finished icon, large.

</details>
