Libertinus Sans, Libertinus Serif Display and Libertinus Mono, v7.051 (https://github.com/alerque/libertinus),
SIL Open Font License 1.1 (see OFL.txt).

The Sans, Serif Display and Serif Semibold (the Orlando page, /orlando/) files are converted from the upstream **OTF** files and subset to Latin:

    pyftsubset LibertinusSans-Regular.otf --flavor=woff2 --layout-features='*' \
      --unicodes="U+0020-007E,U+00A0-017F,U+0218-021B,U+02C6,U+02DA,U+02DC,U+2010-2015,U+2018-201E,U+2020-2022,U+2026,U+2030,U+2032,U+2033,U+2039,U+203A,U+2044,U+20AC,U+2190-2193,U+2212,U+2215,U+2122"

Do not swap these for Google Fonts or for the upstream WOFF2/TTF files: those
builds have no GSUB table (alerque/libertinus#594), so small caps, old-style
figures and ligatures silently stop working.

Fallbacks live in `assets/scss/custom.scss` (`--font-text`, `--font-head`,
`--font-mono`). After any change to fonts or the theme, run:

    hugo --minify && python3 scripts/check-fonts.py public

The deploy workflow runs the same check before publishing.
