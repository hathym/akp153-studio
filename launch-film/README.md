# AKP153 Studio — Cinematic Launch Film

25-second, 1920 × 1080 @ 60 fps launch film built with **Cinetic Studio 3.1** (Skia, HarfBuzz, NumPy, OpenCV, FFmpeg).

## Files
- `akp153-studio-launch.mp4` — Delivered 1080p60 Rec.709 H.264 + 48 kHz stereo AAC master (−14.5 LUFS, < −1.2 dBTP). This is the source of truth; `docs/media/akp153-studio-launch.mp4` is a byte-identical copy served by the landing page.
- `film.py` — Complete editable scene, motion, halftone transitions, hardware-to-mark morph, and audio mix script
- `edit.json` — Beat & script timing map (60 fps frame clock)
- `CREDITS.md` — Music, sound effects, font licenses, and reconstruction notes
- `fonts/` — DM Sans and Cascadia Code (SIL OFL 1.1, license texts alongside)
- `vendor/` — Vendored Cinetic Studio helper modules (`fx`, `graphic`, `kinetic`, `lettering`, `motion`, `stage`; MIT, see `vendor/LICENSE.txt`)

## Prerequisites
- Python 3.11+ with `skia-python`, `uharfbuzz`, `numpy`, `opencv-python`, `scipy` (this directory's `.venv` has them; `../requirements.txt` covers the Studio app, not the film)
- FFmpeg and ffprobe on `PATH`
- Source audio in `audio/` (see below)

### Source audio (not committed)
The third-party source recordings are **not tracked in git** (they are listed in `../.gitignore`) and must be placed in `launch-film/audio/` before rendering with `--mix`:

| File | Used for | Source / license |
| --- | --- | --- |
| `origami.mp3` | Music bed | 'Origami' by Scott Buckley, CC BY 4.0 — https://www.scottbuckley.com.au/library/origami/ |
| `whoosh_1800.mp3` | Transition whoosh | BigSoundBank `whoosh-7-s1800`, CC0 — https://bigsoundbank.com/whoosh-7-s1800.html |
| `kenney/Audio/*.ogg` | Key foley | Kenney "Interface Sounds", CC0 — https://kenney.nl/assets/interface-sounds |

Only the seven Kenney files listed in `CREDITS.md` are read by `film.py`.

## Rebuild from Source

Run from this directory (`launch-film/`):

```powershell
# 1. Fast 20-pose contact sheet proof (~3 seconds)
..\.venv\Scripts\python.exe film.py --sheet work\poses.png

# 2. Single full-resolution frame still
..\.venv\Scripts\python.exe film.py --still work\still.png --frame 820

# 3. Full 1080p60 render + beat-synced audio mix
..\.venv\Scripts\python.exe film.py --movie akp153-studio-launch.mp4 --mix
```

By default `film.py` imports the vendored helpers from `vendor/`. Set `CINETIC_STUDIO_SCRIPTS` to a Cinetic Studio `scripts/` directory to use your own checkout instead.

After re-rendering the master, refresh the landing-page copy so the two never drift:

```powershell
Copy-Item akp153-studio-launch.mp4 ..\docs\media\akp153-studio-launch.mp4 -Force
```

## Review & QA Checks

The QA scripts live in the Cinetic Studio skill, not in this repo. If you have it installed, point `CINETIC_STUDIO_SCRIPTS` at its `scripts/` directory:

```powershell
$env:CINETIC_STUDIO_SCRIPTS = "<path-to-cinetic-studio>\scripts"
..\.venv\Scripts\python.exe "$env:CINETIC_STUDIO_SCRIPTS\review.py" akp153-studio-launch.mp4 --web --launch --edit edit.json --cues work\matches.json --out work\review
..\.venv\Scripts\python.exe "$env:CINETIC_STUDIO_SCRIPTS\tempo.py" akp153-studio-launch.mp4 --out work\pace.json --tail 1.5
```

`work/` holds generated review artifacts and is ignored by git.
