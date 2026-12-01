# HemoCare — Redesign v2 (1 Dec 2026)

A genuine step-change, not a reskin. The v1 redesign still looked flat
and pale, and its entrance fade could be caught mid-flight with the
wrong numbers showing. v2 fixes all of that, verified with real
browser screenshots (desktop 1280px + mobile 390px) of every page.

## How to apply (Windows, your laptop)

1. Stop the server: press `Ctrl+C` in the VS Code terminal.
2. Extract this zip **over** `E:\PROJECTS\HemoCare-AI-Blood-Demand-Predictor`
   (every file below lands in its exact place — same folder names).
3. Start the server again: `venv\Scripts\python run.py`
4. Open http://127.0.0.1:5000 and **hard-refresh once: Ctrl+Shift+R**
   (this clears any cached copy of the old design; from now on the
   server never caches static files, and the CSS/JS links carry ?v=2).
5. Verify: `venv\Scripts\python -m unittest discover -s tests`
   — expect **83 tests, all passing**.

Your database, your hospital login and your trained model are untouched.
Nothing in this zip touches them. Nothing is pushed to GitHub.

## Files in this zip (save each one at the path shown)

- `config.py` — development server never caches static files
  (`SEND_FILE_MAX_AGE_DEFAULT = 0`), so a new design can never look
  stale again.
- `app/templates/base.html` — CSS/JS links now carry `?v=2`
  (cache-busting); sidebar has a "MENU" section label; hospital
  card at the bottom of the sidebar.
- `app/templates/landing.html` — premium deep-teal hero panel: white
  display headline, "before you run out" hook, two CTAs, stat strip
  built into the hero, blood-drop motif with slow pulse rings.
  Numbers are final values printed in the HTML (no count-up).
  4th stat is now "Donors registered" — the old "Units short"
  number was wrong (it showed -57,895, a minus sign, because the
  total supplied is higher than the total needed). The problem
  paragraph now says this honestly instead of repeating the wrong
  number.
- `app/templates/dashboard.html` — stat cards now have an icon, a big
  final number, a label and a context line (e.g. "At 2 units or
  fewer"). Numbers are static, never counted up.
- `app/static/css/style.css` — the v2 visual system: warm paper
  background instead of flat grey, deeper teal scale, bigger display
  type, tighter letter-spacing, consistent 8px spacing grid, refined
  table headers (uppercase, letter-spaced), page headers with a
  divider rule, flash messages as clean white cards with a coloured
  left bar. **Entrance fade deleted** — content is 100% visible on
  first paint. Shine sweep, hover lifts, ambient background and
  hover tilt kept, restrained and fast. Respects
  prefers-reduced-motion.
- `app/static/js/main.js` — count-up animation removed entirely
  (it could be caught mid-flight showing wrong numbers).
  Compatibility checker, probability bars, sidebar drawer and
  flash fade kept.
- `tests/test_phase5.py` — the old count-up test replaced with a
  static-numbers test (hero prints final values, no `data-count`
  anywhere) + 2 new cache-busting tests (?v=2 links present,
  dev config never caches statics).

## What was verified (real browser, not just code inspection)

- Screenshots at 1280x900 and 390x844, taken 150ms after load AND
  after settling: identical — nothing faded, numbers final on first
  paint (12 hospitals, 6 cities, 175,071 units, 14 donors).
- Every page screenshotted and read: landing, login, register,
  dashboard, predict, models, stock, donors — desktop and mobile.
  No text overlaps, no horizontal overflow, sidebar renders
  correctly, mobile uses the hamburger drawer.
- All routes return the right status: public pages 200, protected
  pages redirect to login when logged out, unknown page 404.
- Full test suite: **83/83 passing** (81 carried over + 2 new).
