# Vendored static files

| File | Package | Version | Source |
|---|---|---|---|
| `pico.green.min.css` | Pico CSS (MIT), green theme | 2.1.1 | https://cdn.jsdelivr.net/npm/@picocss/pico@2.1.1/css/pico.green.min.css |
| `fonts/press-start-2p-latin.woff2`, `fonts/press-start-2p-latin-ext.woff2` | Press Start 2P (SIL OFL 1.1, `fonts/press-start-2p-OFL.txt`), the latin and latin-ext subsets | @fontsource/press-start-2p 5.3.1 | https://www.npmjs.com/package/@fontsource/press-start-2p (`files/press-start-2p-latin-400-normal.woff2`, `files/press-start-2p-latin-ext-400-normal.woff2`, `LICENSE`) |

To update Pico, download the new release's `css/pico.green.min.css` over this file and
change the version here. To update the font, copy the package's two files and `LICENSE`
over these, keeping these names, and change the version here; the `@font-face` rules in
`rangefinder/stream.css` give each file's `unicode-range`, as the package's `index.css`
does.
