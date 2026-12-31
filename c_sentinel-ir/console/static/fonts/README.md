# Console fonts

The console serves its own fonts, so it works offline and a visitor's browser
contacts no other site.

| File | What it is | Licence |
|---|---|---|
| `roboto.woff2` | Roboto, latin letters, weights 400 to 700 | `LICENCE-roboto.txt` |
| `roboto-mono.woff2` | Roboto Mono, latin letters | `LICENCE-roboto-mono.txt` |
| `material-symbols.woff2` | Material Symbols, only the icons in `icons.txt` | `LICENCE-material-symbols.txt` |
| `icons.txt` | The icon names in the subset | |

After using a new icon in the page, run `python scripts/fetch_fonts.py`.
`console/tests/test_fonts.py` fails while an icon is missing from the subset.
