# Bloodmail typography

The application embeds the original files below directly in its executable. The Linux package embeds each face as a separate gzip member and restores the original bytes on first use. Each host loads them privately and falls back to local system fonts for unsupported glyphs. The app makes no network requests for fonts. Use `bloodmail --font-licenses` to print both notices.

- [Allo](https://allo.joshpuckett.me/) by Josh Puckett supplies the interface. Regular, Medium and SemiBold are the static text faces from the [1.2.5 release](https://allo.joshpuckett.me/downloads/Allo-1.2.5.zip). [License](Allo-OFL.txt)
- [Geist Mono](https://github.com/vercel/geist-font) by the Geist Project Authors supplies keyboard hints, codes, calendar ticks and tracking references. Regular is the static TrueType face from [v1.10.0](https://github.com/vercel/geist-font/releases/tag/v1.10.0). [License](GeistMono-OFL.txt)

Both fonts use the SIL Open Font License 1.1. The files are unmodified. Keep both notices with any distributed builds.
