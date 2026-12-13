# Frontend asset licenses

- `../tailwind.css` is generated with Tailwind CSS v3.4.17 and is covered by the MIT license in `TAILWIND-LICENSE.txt`.
- `../fonts/` contains Inter and JetBrains Mono WOFF2 subsets from Google Fonts. Their SIL Open Font License 1.1 texts are in `OFL-Inter.txt` and `OFL-JetBrains-Mono.txt`.
- Chat controls use inline SVG in `../index.html`. The app icon is VEDA-authored local SVG/PNG/ICO artwork in `../veda-icon.*`; VEDA does not load an icon CDN or remote icon font.

The app loads only local copies of these assets. `tailwind.input.css`, `tailwind.config.js`, and the compiled `tailwind.css` are the stylesheet source and output. To rebuild, use Tailwind's standalone Windows CLI v3.4.17:

```powershell
.\tailwindcss-windows-x64.exe -i .\frontend\tailwind.input.css -o .\frontend\tailwind.css --config .\frontend\tailwind.config.js --minify
```
