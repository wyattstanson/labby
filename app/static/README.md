# Static assets

Served by the app itself at `/static`. Never point these at a CDN: the pages
are about someone's blood results, and a third-party request would tell that
third party the visit happened.

| Path | What | Licence |
| --- | --- | --- |
| `fonts/Outfit-Variable.woff2` | Display and body face | SIL Open Font License 1.1 |
| `fonts/OFL.txt` | Licence text that must ship with the font | |
| `media/hero.mp4` | Optional muted, looping hero video | must be yours to use |
| `dots.js` | Puts back decimal points Tesseract folds into a digit, for the scan page | this project's own |

The font and the video are optional. `app/main.py` checks for each at
startup and the templates only reference a file that exists, so a missing one
never shows up as a 404. Restart the server after adding one.
