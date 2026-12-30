# Credits & Licensing — AKP153 Studio Launch Film

## Music
- **'Origami' by Scott Buckley** – released under CC-BY 4.0. www.scottbuckley.com.au
  - Source: https://www.scottbuckley.com.au/library/origami/
  - License: https://creativecommons.org/licenses/by/4.0/
  - Usage notes: https://www.scottbuckley.com.au/library/using-this-music/
  - Edits: Four beat-aligned 14-beat phrases (150 BPM) joined on phrase boundaries (`0.386 s`, `11.586 s`, `22.786 s`, `173.986 s`) to preserve the original ending cadence at 22.4 s, subtly ducked under primary key contacts, faded out over the final 0.6 s, loudness-normalized to −14.5 LUFS, and mixed with sound effects.

## Sound Effects
- **Interface Sounds** by Kenney — CC0 1.0 Universal (Public Domain Dedication)
  - Source: https://kenney.nl/assets/interface-sounds (mirror: https://opengameart.org/content/interface-sounds)
  - License: https://creativecommons.org/publicdomain/zero/1.0/
  - Recordings used: `click_002.ogg`, `switch_002.ogg`, `switch_006.ogg`, `tick_001.ogg`, `confirmation_002.ogg`, `open_001.ogg`, `pluck_001.ogg` (trimmed, subtly panned and rate-shifted on progress ticks).
- **Short air pass (`whoosh-7-s1800`)** by Joseph Sardin (BigSoundBank) — CC0 1.0 Universal
  - Source: https://bigsoundbank.com/whoosh-7-s1800.html
  - License: https://bigsoundbank.com/licenses.html / https://creativecommons.org/publicdomain/zero/1.0/
  - Edits: Trimmed and subtly rate-shifted for halftone transitions and camera pull-back.

## Typography
- **DM Sans** (Variable) — SIL Open Font License 1.1 (matches `akp153-studio/frontend`); font and license text in `fonts/DMSans.ttf`, `fonts/DMSans-LICENSE.txt`
- **Cascadia Code** — SIL Open Font License 1.1 (hardware LCD telemetry & MCP tile labels); font and license text in `fonts/CascadiaCode.ttf`, `fonts/CascadiaCode-LICENSE.txt`

## Tooling
- **Cinetic Studio** helper modules vendored in `vendor/` (`fx.py`, `graphic.py`, `kinetic.py`, `lettering.py`, `motion.py`, `stage.py`) — MIT License, Copyright (c) 2026 Leonxlnx; full text in `vendor/LICENSE.txt`.

## Product Material Disclosure
- All hardware layouts, Live Deck MCP prompt flow (`Which tests should I run?` → `Fast` → `10%–100%` → layout restore), Information Kanban widgets, profile presets (`Dev`, `Stream`, `Media`), brand palette (`#F8F7F2`, `#1B1B19`, `#FF572B`, `#102034`, `#73EEB2`), and mark (`docs/deck.svg`) are measured vector reconstructions based directly on AKP153 Studio v1.8.1 source assets (`docs/landing.css`, `docs/landing.js`, `docs/deck.svg`, `docs/screenshots/`).
- No personal accounts, tokens, or real user data appear in the film.
- Third-party source audio files live locally in `launch-film/audio/` for rebuilding. That directory and `launch-film/work/` are ignored by git and must not be added to redistributable source bundles; only the mixed film itself (`akp153-studio-launch.mp4`) is distributed, with attribution above.
