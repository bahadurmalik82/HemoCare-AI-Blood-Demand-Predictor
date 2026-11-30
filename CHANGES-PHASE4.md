# HemoCare — Phase 4 changelog (alerts + polish)

Phase 4 adds the one real feature this phase was for — persistent
shortage and low-stock alerts with a page to work through them —
plus the logo, the developer badge as a designed element, and a
polish pass (subtle animations, accessibility fixes, mobile layout,
README). No ML model or Phase 2 number changed.

## Alerts

**Model** — `Alert` in `app/models.py`: id, hospital_id (FK),
blood_group, risk_level (High / Medium / Low), title, message,
expected_units (nullable float), current_stock (nullable int),
is_read (default False), created_at (naive UTC — see the note in the
model: aware datetimes come back naive from SQLite, which made the
24-hour dedupe comparison ambiguous, so the column stores naive UTC
throughout).

**Service** — `app/services/alert_service.py`:
- `generate_alerts_for_hospital(hospital_id, predictions=None)`
  reuses the dashboard's prediction helpers
  (`predict_week_for_hospital` from `app/services/prediction.py` —
  no duplicated feature-building). An alert is created when the
  shortage risk for a group is **High**, or when the stock on hand
  is **2 units or fewer** (a group can be nearly empty even when the
  predicted band is Low). A High-risk alert carries the shortage
  rule's message; a low-stock-only alert gets a plain stock message
  ("Only 1 unit of AB- left in stock…").
- **Dedupe:** an UNREAD alert for the same hospital, blood group and
  risk level created within the last 24 hours blocks a new one, so a
  dashboard refresh does not flood the list. Acknowledging an alert
  clears the block, and so does an alert older than 24 hours.
- `acknowledge_alert(alert_id, user)` marks one alert read, only
  when it belongs to the user's hospital; anything else returns
  False and the route shows the same "not found" message, so one
  hospital cannot probe another's alerts.
- `unread_count(hospital_id)` feeds the navigation badge.

**Triggers:** alerts are generated when a hospital user loads their
dashboard (their hospital only, reusing the predictions the
dashboard already computed — the model is not run twice), and the
alerts page has a "Check for new alerts" button that runs the same
check on demand. Email alerts are NOT part of this phase — no email
is configured — and are noted as future work (see "What Phase 5
will do" and the README).

**Page** — `GET /alerts/` (login required, own hospital only):
newest first, filter tabs for Needs attention (unread, the default)
/ High risk / All, each alert showing group, risk badge, title,
message, expected vs stock, and time, with an Acknowledge button
(POST `/alerts/<id>/acknowledge`, CSRF-protected). An empty-state
card explains when the list is empty. The navigation has an Alerts
link with an unread-count badge.

**Alerts on the seeded data** (counted on a throwaway copy of the
seeded database; the real database was not touched): **94 alerts
across the 12 hospitals, 7–8 per hospital** — e.g. Civil Hospital
Sukkur 8 (5 High, 3 low-stock), Civil Hospital Karachi 7 (6 High, 1
low-stock), Bolan Medical Complex Quetta 8 (7 High, 1 low-stock).
Most groups flag because the seeded stock (5–40 units) is low
relative to a week's demand at the bigger hospitals, and the rare
groups sit at 1–2 units by design from Phase 1. That is the system
working as intended — the same risks the dashboard already showed
inline, now saved so staff can work through them. A second
generation run creates 0 new alerts (dedupe verified).

## Logo

- `app/static/img/logo.svg` — a flat blood drop in the site crimson
  (#b4232a) with a clean white pulse (heartbeat) line through it, on
  a transparent background. No gradients, no shadows, no glow.
  Geometry checked in code: all 205 sampled points of the pulse
  line fall inside the drop outline (nearest approach 5px from the
  edge at the widest point).
- `app/static/img/favicon.svg` — the same drop without the pulse,
  so it stays readable at 16 pixels; linked in `base.html`.
- The header brand, the landing hero, and the login/register cards
  now use the logo image (with `alt="HemoCare logo"`). No new
  colours were introduced.

## Developer badge

The footer credit is now a proper badge component (`.developer-badge`:
a small pill with the logo mark and "Built by Bahadur Ali —
Aspiring ML Engineer") shown on every page. The landing page has a
new "About the developer" card: Bahadur Ali, Aspiring ML Engineer,
BS Computer Science (AI) student at Sukkur IBA University, building
ML systems for real problems in Sindh and Balochistan. Plain
wording, no hype.

## Polish pass

**Animations** — all subtle and calm: the existing page fade-in,
a gentle hover lift on cards/steps/stat cards and buttons, and a
soft pulsing shadow on High-risk badges *inside the alert list
only* (2.4s, fading in and out — a quiet nudge, not a flashing
alarm). No bouncing, no sliding text, no gradient animation.

**Accessibility + consistency fixes:**
- Every form input on every page now has an accessible name — a
  `<label for="...">`, a wrapping `<label>`, or an `aria-label`.
  Proven by a test that parses the rendered HTML of all ten main
  pages (see Tests).
- **Real bug found and fixed:** the stock page rendered eight
  "Units in stock" inputs with the *same* `id="units"`, so no label
  could point at the right one. Each row now gets a unique id
  (`units-O+`, …) plus a visually-hidden `<label>` (`.visually-hidden`
  class added to the CSS). A test asserts the ids are unique.
- Visible keyboard focus: `a:focus-visible, button:focus-visible`
  now gets a 2px teal outline (inputs already had one).
- Contrast checked by computing WCAG ratios for every text/background
  pair used: teal on white 8.88:1, white on teal-dark 11.95:1,
  crimson on white 6.53:1, muted on page background 5.15:1, amber on
  amber-light 5.01:1, green on green-light 4.50:1, crimson on
  crimson-light 5.70:1 — all meet WCAG AA for normal text (4.5:1).
- Known limitation, left as is: WTForms renders the hidden CSRF
  input with `id="csrf_token"` in every form on a page, so a page
  with several forms has duplicate hidden ids. Hidden inputs need
  no label and browsers ignore the duplication; fixing it would mean
  custom CSRF rendering for no user-visible benefit.

**Mobile (360px)** — checked by rendering the landing page through
the test client and inspecting the served CSS (no headless browser
was available in this environment, so this is a rules check, not a
screenshot): a new `@media (max-width: 480px)` block stacks the
header and nav, shrinks the hero heading to 1.8rem, keeps the stat
cards in two columns at a smaller size, stacks the predict form's
two-column rows, stacks alert items, and tightens card padding.
Tables already scrolled horizontally inside `.table-wrap`
(`overflow-x: auto`), and the viewport meta tag was already
present. A test asserts the key rules exist.

**README** — rewritten for the finished Phase 4 state: the full
feature list, the ML core numbers, the demo flow (register →
dashboard → alerts → predict → stock → models), the updated project
layout, and the synthetic-data notice. The stale "Phase 1 (this
delivery)" wording and the "What Phase 2 will build" section are
gone.

## Files created

- `app/services/alert_service.py` — generation, dedupe, acknowledge,
  unread count.
- `app/routes/alerts.py` — alerts page, check, acknowledge.
- `app/templates/alerts.html` — filter tabs, alert list, empty state.
- `app/static/img/logo.svg`, `app/static/img/favicon.svg` — the logo.
- `tests/test_phase4.py` — 16 tests (see below).

## Files changed (genuine integration needs)

- `app/models.py` — the `Alert` model only.
- `app/__init__.py` — the alerts blueprint is registered, plus a
  context processor that injects `unread_alert_count` for the nav
  badge (0 for anonymous visitors; wrapped so a problem with the
  alerts table can never break a page render). **And a real bug
  found while verifying this phase:** `db.create_all()` ran *before*
  any model module was imported (blueprints register afterwards),
  so on a fresh database it created **no tables at all** — verified
  on an empty database file. The factory now imports the models
  (`from app import models`) before `create_all()`. Verified after
  the fix: a fresh database gets all six tables including `alerts`,
  and the landing page loads with 200. (A plain `import app.models`
  was tried first and broke the factory — it rebinds the local name
  `app` to the package — so the from-import form is used; see the
  code comment.) The existing seeded database is untouched by this:
  `create_all()` only adds the missing `alerts` table, and the
  seeded data still counts 70,080 demand rows, 0 staff users,
  0 alert rows.
- `app/routes/__init__.py` — exports `alerts_bp`.
- `app/routes/dashboard.py` — calls `generate_alerts_for_hospital`
  with the predictions it already computed (model not run twice);
  the inline alerts section is unchanged.
- `app/forms.py` — `CheckAlertsForm`, an empty form used only for
  its CSRF token on the "Check for new alerts" and Acknowledge
  buttons.
- `app/templates/base.html` — favicon link, logo image in the
  header, Alerts nav link with the unread badge, footer developer
  badge.
- `app/templates/landing.html` — hero logo, "About the developer"
  card.
- `app/templates/auth/login.html`, `app/templates/auth/register.html`
  — logo above the heading.
- `app/templates/stock.html` — unique input ids + visually-hidden
  labels (the duplicate-id fix above).
- `app/static/css/style.css` — logo/badge/nav-badge/filter-tab/
  alert-item styles, hover lift, alert pulse, focus-visible,
  visually-hidden, the 480px mobile block.
- `README.md` — rewritten (see above).

## Tests

Full suite: **69 tests, all passing** (15 Phase 1 + 24 Phase 2 +
14 Phase 3 + 16 Phase 4), run with
`venv/bin/python -m unittest discover -s tests`.

Phase 4 covers: alert generation creates High and low-stock alerts
and nothing for well-stocked Low/Medium groups (fabricated
predictions, so the test does not depend on the model); dedupe
within 24 hours, after acknowledgement, and after the 24-hour
window passes; generation with the real model (O+ High, B+ low
stock, nothing for 60-unit groups, nothing for a hospital with no
demand records); acknowledgement marks read and drops the count;
acknowledgement refuses another hospital's alert and a missing id;
alerts page scoping (user 2 sees none of user 1's alerts and cannot
acknowledge them); page filters (all / unread / high counts);
acknowledge button on the page; dashboard generates alerts exactly
once (second load adds none) and the nav badge shows the count;
check button creates alerts and requires CSRF; anonymous users are
redirected to login; logo.svg and favicon.svg exist, are valid SVG,
and are referenced on the landing page with alt text; landing has
the developer badge and the About card; every form input on all ten
main pages has a label (parsed from the rendered HTML); stock
inputs have unique ids; the mobile CSS rules exist.

Two test failures during development were test bugs, not app bugs:
the login follows redirects to the dashboard, which generates
alerts — the filters and check-button tests now clear those
dashboard-generated alerts before setting up their own rows.

## What Phase 5 will do

The final full test pass over everything (all four phases together),
a last end-to-end check of the whole site on the seeded database,
delivery, and the push to a new GitHub repository with clean
professional commits — one per real feature or phase. Possible later
additions (not in Phase 5 unless asked): email alerts once an email
account is configured, and an admin view across all hospitals.
