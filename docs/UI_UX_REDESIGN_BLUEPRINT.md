# Smart Gate System — Post-Redesign UI/UX & Frontend Code Audit Report

> **Catatan status:** Dokumen ini merekam temuan sebelum perbaikan UI dan
> merupakan snapshot historis. Temuan yang tercatat bukan otomatis bug yang
> masih ada; lihat status pada [AUDIT_UI_UX_FRONTEND.md](AUDIT_UI_UX_FRONTEND.md).
> Audit antarmuka ini juga tidak memperluas lingkup KP menjadi integrasi HRApp
> atau aktuasi gerbang fisik.

> **STATUS: RESOLVED (Phase A + Phase B Implemented & Verified — `APP_VERSION = "2026.12.15b"`, `526/526` Tests PASS, Live Browser QA `1440×900` / `1366×768` / `375×812` PASS)**

- **Audit Date:** 15 December 2026 (WIB / GMT+7)
- **Audited Commit / Version:** `d0af4ec` (`APP_VERSION = "2026.12.15a"`, Clean Cyber-Industrial Dark Theme)
- **Audit Mode:** Non-destructive read-only code & live browser inspection (`http://127.0.0.1:5000`)
- **Viewports Verified:** Desktop (`1440×900`), Tablet (`768×1024`), Mobile (`375×812`)
- **Scope:** All 14 Jinja2 templates (`app/templates/**`), `app/static/style.css`, all 11 vanilla JS modules (`app/static/js/*.js`), `app/routes/logs.py`, `app/routes/vehicles.py`, and `app/web.py`

---

## 1. Executive Summary

### Overall UI/UX Health Score: **8.1 / 10**

| Dimension | Score | Current State Summary |
| :--- | :-: | :--- |
| **Visual Hierarchy, Layout & Responsiveness** | **7.6 / 10** | Strong cyber-industrial dark palette, full-width `/vehicles` & `/bookings` tables, and clean `1440px` desktop alignment, but undermined by `#nav-toggle` leaking onto desktop `1440px`, severe horizontal overflow on `/camera` at `375px`, minor right-edge clipping on `/training` at `375px`, and non-sticking `thead th` on main tables. |
| **Interactive States & User Flows** | **8.0 / 10** | Unified `<dialog>` modal engine, hover/focus-visible/disabled/loading states, and `data-confirm` work reliably across desktop and mobile, but `:active` press states are missing, `#log-quick-modal` on `/logs` shows blank `Skor Fusi`/`Alasan`, `/logs/<id>` `Tolak Akses` lacks confirmation, and async views (`/audit-logs`, `/upload`) lack loading skeletons / client-side file guards. |
| **Accessibility (WCAG 2.1/2.2 AA)** | **7.9 / 10** | Good color contrast on dark surfaces, native `<dialog>` top-layer focus trapping, and zero inline styles/handlers, but missing a Skip-to-Main-Content link, browser DevTools flags 2 unassociated `<label>` elements and 1 `<input>` without `id`/`name`, mobile `.btn-sm` targets sit at `36px`, and raw emoji glyphs lack `aria-hidden="true"`. |
| **Frontend Architecture & Performance** | **8.8 / 10** | Clean zero-CDN vanilla architecture (`525/525` tests passing, strict CSP `style-src 'self'`, 100% `esc()` & `X-CSRF-Token`), but contains 5× copy-pasted 22-attribute `.js-log-quick` button blocks, missing `width`/`height` attributes on thumbnail `<img>` tags (CLS risk), a `404` on `/favicon.ico`, and unused CSS selectors. |

### Top 5 Systemic Issues
1. **CSS Cascade Bug Exposes Mobile `#nav-toggle` (`☰`) on Desktop (`1440×900`):** `button.btn-icon { display: inline-grid; }` (`style.css:632-638`) has higher specificity and appears later than `.nav-toggle { display: none; }` (`style.css:251-253`), rendering a stray 40×40px hamburger button right next to the brand logo on desktop.
2. **Mobile `375px` Horizontal Overflow on `/camera` & Right-Edge Clipping on `/training`:** Grid cards `.cam-slot` and `.training-top-grid > .card` lack `min-width: 0` / wrapping safeguards, causing `/camera` cards to stretch to ~600px+ at `375×812` and breaking topbar alignment.
3. **Broken Sticky Table Headers (`thead th`) on Primary Data Tables (`/logs`, `/vehicles`, `/bookings`, `/audit-logs`):** `.table-scroll` (`style.css:917`) establishes an `overflow-x: auto` scroll context with `max-height: none`, preventing `thead th { position: sticky; top: 0; }` from sticking during page scroll.
4. **Incomplete Data Parity in `#log-quick-modal` on `/logs`:** `_group_log_entries()` (`app/routes/logs.py:146-169`) omits `fused_score` and `reason`, forcing `logs.html:297-298, 393-394` to hardcode `data-score="—"` and `data-reason=""`, so operators inspecting logs from `/logs` see blank diagnostics compared to `/`.
5. **WCAG Form Semantics & Template DRY Technical Debt:** Browser DevTools reports unassociated `<label>` tags (`upload.html:13`, `log_detail.html:103, 106`) and an unnamed `<input readonly>` (`log_detail.html:100`), while `.js-log-quick` markup is duplicated 5 times across `dashboard.html` and `logs.html` instead of using a single Jinja2 macro.

---

## 2. Findings by Severity

### Critical

#### C-01: Severe Horizontal Overflow on `/camera` at Mobile (`375×812`)
- **Issue & Category:** Responsive Layout / Viewport Overflow
- **Location:** `Tugas Citra Digital/prototype/app/static/style.css:1505-1575`, `Tugas Citra Digital/prototype/app/templates/camera.html:45-99`
- **User Impact:** On mobile (`375×812`), `.cam-slot` cards expand horizontally to `~600px+`, breaking viewport framing and making the sticky `.topbar` and `#cam-toolbar` appear half-width relative to the page canvas.
- **Recommended Fix:** Add `min-width: 0; max-width: 100%;` to `.cam-slot` and `.cam-grid-4ch > *`, allow `.cam-slot .badge-row` to wrap (`flex-wrap: wrap`) on `@media (max-width: 640px)`, ensure `.slot-control-bar` wraps cleanly with `flex-wrap: wrap`, and allow `.cam-controls-row` select `#cam-interval` to shrink (`min-width: 0; max-width: 100%;`).

---

### High

#### H-01: Mobile Hamburger `#nav-toggle` (`☰`) Visible on Desktop (`1440×900`)
- **Issue & Category:** Visual Hierarchy & CSS Specificity Bug
- **Location:** `Tugas Citra Digital/prototype/app/static/style.css:251-253` vs. `style.css:631-640`; `Tugas Citra Digital/prototype/app/templates/base.html:22`
- **User Impact:** Desktop operators (`1440×900`, `1366×768`) see a redundant `40×40px` `☰` button immediately beside the brand title even though the full horizontal navigation bar is already visible, creating visual clutter and confusion.
- **Recommended Fix:** Increase selector specificity on desktop hide rule to `button.nav-toggle, .nav-toggle { display: none; }` placed **after** `button.btn-icon` (or move `.nav-toggle { display: none; }` below `.btn-icon`), and keep `button.nav-toggle, .nav-toggle { display: inline-grid; }` inside `@media (max-width: 860px)` (`style.css:2082`).

#### H-02: `#log-quick-modal` Shows Blank `Skor Fusi` and `Alasan` on `/logs`
- **Issue & Category:** Interactive User Flow / Data Parity Defect
- **Location:** `Tugas Citra Digital/prototype/app/routes/logs.py:146-169`, `Tugas Citra Digital/prototype/app/templates/logs.html:297-298, 393-394`
- **User Impact:** Opening Quick-Action Preview (`Ringkas`) for the exact same log (`#3`) shows `Skor Fusi: 0.96` and the full decision reason on `/`, but displays `Skor Fusi: —` and `Alasan: —` on `/logs`, forcing operators to navigate away to `/logs/<id>` before deciding Bypass/Reject.
- **Recommended Fix:** Include `"fused_score": float(r.get("fused_score") or 0.0)` and `"reason": r.get("reason") or ""` in `_group_log_entries()` (`app/routes/logs.py:146-169`), and pass `data-score="{{ '%.2f'|format(entry.fused_score) }}"` and `data-reason="{{ entry.reason }}"` in `logs.html`.

#### H-03: Sticky Table Headers (`thead th`) Do Not Stick on Main Tables (`/logs`, `/vehicles`, `/bookings`, `/audit-logs`)
- **Issue & Category:** Layout & Data Table Ergonomics
- **Location:** `Tugas Citra Digital/prototype/app/static/style.css:917-950`
- **User Impact:** `.table-scroll` sets `overflow-x: auto` without a vertical `max-height`, which implicitly computes `overflow-y: auto` per CSS Overflow spec. As a result, `table.data thead th { position: sticky; top: 0; }` attaches to `.table-scroll` (which never scrolls vertically) instead of the browser viewport—so column headers scroll out of view on long 50–100 row tables.
- **Recommended Fix:** Apply a viewport-aware bounded height class (e.g., `.table-scroll--page { max-height: calc(100dvh - 240px); overflow: auto; }`) to primary data tables on desktop (`≥ 768px`)—matching the verified working behavior of `.table-scroll--bounded` on `/training`—so headers stick cleanly with zero horizontal scroll conflict.

#### H-04: WCAG 2.1 Form Accessibility Warnings (Unassociated `<label>` & Unnamed `<input>`)
- **Issue & Category:** Accessibility (WCAG 1.3.1 Info & Relationships, 3.3.2 Labels or Instructions)
- **Location:** `Tugas Citra Digital/prototype/app/templates/log_detail.html:99-106`, `Tugas Citra Digital/prototype/app/templates/upload.html:13`
- **User Impact:** Browser DevTools logs `No label associated with a form field (count: 2)` and `A form field element should have an id or name attribute (count: 1)`. Screen readers cannot announce the purpose of the read-only officer field or the button groups properly.
- **Recommended Fix:**
  1. Add `id="guard-officer"` to `<input id="guard-officer" ... readonly aria-readonly="true">` at `log_detail.html:100`.
  2. Replace standalone non-control `<label>Arah Gerbang</label>`, `<label>Kategori Kunjungan</label>` (`log_detail.html:103, 106`), and `<label>Pilih Arah Gerbang</label>` (`upload.html:13`) with `<span class="field-label" id="...">` linked via `aria-labelledby` on the corresponding `role="group"` container.

#### H-05: Missing Skip-to-Main-Content Link & Main Landmark ID
- **Issue & Category:** Accessibility (WCAG 2.4.1 Bypass Blocks)
- **Location:** `Tugas Citra Digital/prototype/app/templates/base.html:13, 61`
- **User Impact:** Keyboard-only operators must tab through 8–10 topbar links and dropdown items on every single page load before reaching the primary workspace.
- **Recommended Fix:** Add `<a class="skip-link" href="#main-content">Lewati ke konten utama</a>` as the first child of `<body>` and add `id="main-content" tabindex="-1"` to `<main>`, styled visibly only on `:focus`.

---

### Medium

#### M-01: Right-Edge Text Clipping on `/training` at Mobile (`375×812`)
- **Issue & Category:** Responsive Layout / Overflow
- **Location:** `Tugas Citra Digital/prototype/app/static/style.css:300-310`, `Tugas Citra Digital/prototype/app/templates/training.html:52-88`
- **User Impact:** At `375×812`, the `Detail Benchmark & Runtime` card clips text near the right viewport edge (`...2.646 train / 294 val / 3`) because grid children and long inline `<code>` tokens lack `min-width: 0` and word wrapping.
- **Recommended Fix:** Add `min-width: 0;` on `.training-top-grid > .card`, wrap `table.kv` inside `.table-scroll` (or set `table.kv { table-layout: fixed; }` with `overflow-wrap: anywhere;` on `td` and `code` at `≤ 640px`).

#### M-02: `.cam-stage` Aspect-Ratio Compression at Desktop (`1440×900`)
- **Issue & Category:** Visual Hierarchy & Video Ergonomics
- **Location:** `Tugas Citra Digital/prototype/app/static/style.css:1530-1540`
- **User Impact:** `height: clamp(190px, 27vh, 320px)` forces `.cam-stage` to `665×243px` (~2.74:1) at `1440×900`, leaving wide black pillarbox gaps on both sides of 16:9 streams and making license plates smaller than necessary on larger monitors.
- **Recommended Fix:** Raise desktop clamp ceiling to `height: clamp(210px, 31vh, 360px)` at `≥ 1400px` (while keeping `27vh` at `1366×768` so all 4 cameras remain above the fold on 768px laptops).

#### M-03: Missing `:active` Button States, Destructive Confirm on `/logs/<id>` `Tolak Akses`, & Loading Skeletons
- **Issue & Category:** Interactive States & User Feedback
- **Location:** `Tugas Citra Digital/prototype/app/static/style.css:545-645`, `Tugas Citra Digital/prototype/app/templates/log_detail.html:184`, `Tugas Citra Digital/prototype/app/static/js/audit_logs.js:58-76`, `Tugas Citra Digital/prototype/app/static/js/log_detail.js:60-88`
- **User Impact:**
  1. Buttons lack tactile `:active` feedback (`transform: translateY(1px)` or darker press surface).
  2. Clicking `Tolak Akses` on `/logs/<id>` permanently rejects access immediately without a `showConfirm()` prompt, unlike `Hapus` (`/vehicles`) and `Batalkan` (`/bookings`).
  3. `/audit-logs` displays plain text `"Memuat data…"` instead of shimmer/pulse skeleton rows and does not toggle `.is-loading` on `#audit-refresh` while fetching.
- **Recommended Fix:** Add `button:active:not(:disabled), .btn:active:not([aria-disabled="true"]) { transform: translateY(1px); }` in `style.css`; prompt `showConfirm(..., { variant: 'danger' })` before `reject` in `log_detail.js`; and add CSS `.skeleton-line` rows + `.is-loading` on `#audit-refresh` in `audit_logs.js`.

#### M-04: 5× Duplicated 22-Attribute `.js-log-quick` Button Markup (DRY Violation)
- **Issue & Category:** Frontend Architecture & Maintainability
- **Location:** `Tugas Citra Digital/prototype/app/templates/dashboard.html:55-80, 137-162`, `Tugas Citra Digital/prototype/app/templates/logs.html:67-92, 275-303, 371-399`
- **User Impact:** Any future field addition to `#log-quick-modal` requires editing 5 separate HTML blocks, directly causing Bug H-02 (`data-score`/`data-reason` drift between `/` and `/logs`).
- **Recommended Fix:** Extract a reusable Jinja2 macro `log_quick_btn(log_id, plate, direction, decision, ...)` in `app/templates/partials/macros.html` and invoke it in all 5 locations.

#### M-05: Mobile Touch Targets Below `40px` on `.btn-sm`
- **Issue & Category:** Accessibility & Mobile Ergonomics (WCAG 2.5.8 Target Size)
- **Location:** `Tugas Citra Digital/prototype/app/static/style.css:661-667`
- **User Impact:** `.btn-sm` computes to `36px` height across all viewports. While compact on desktop tables, `36px` is tighter than the `40–44px` operator touch standard on mobile/tablet touchscreens.
- **Recommended Fix:** Keep `36px` on desktop (`> 640px`), and bump `.btn-sm { min-height: 40px; padding: 6px 12px; }` inside `@media (max-width: 640px)`.

#### M-06: Client-Side File Guards & Object URL Cleanup in `/upload`
- **Issue & Category:** Interactive User Flow & Memory Performance
- **Location:** `Tugas Citra Digital/prototype/app/static/js/upload.js:13-75`
- **User Impact:** Selecting >6 files or a file >16 MB uploads the full payload before receiving HTTP `400`/`413` from the server; object URLs created for previews are not revoked on `pagehide`.
- **Recommended Fix:** Pre-validate `files.length <= 6` and each `file.size <= 16 * 1024 * 1024` in `upload.js` with `showToast(..., 'warn')`, and revoke `previewUrls` on `window.addEventListener('pagehide', ...)`.

#### M-07: Dashboard Polling Replaces DOM Without Preserving Keyboard Focus
- **Issue & Category:** Performance & Keyboard Accessibility
- **Location:** `Tugas Citra Digital/prototype/app/static/js/dashboard.js:36-44`
- **User Impact:** When a new alert arrives every 3s, `current.replaceChildren(...fresh.childNodes)` destroys any active focus inside `#pending-list` or `#log-table-body`, resetting focus to `<body>`.
- **Recommended Fix:** Skip replacing a panel if `current.contains(document.activeElement)` (or restore focus to the matching `[data-log-id]` element after replacement).

---

### Low

#### L-01: Missing `/favicon.ico` Returns HTTP `404` on Initial Load
- **Issue & Category:** Broken Asset / Console Noise
- **Location:** `Tugas Citra Digital/prototype/app/templates/base.html:4-12`, `app/templates/login.html:4-10`
- **User Impact:** Browser logs `404 Not Found` for `GET /favicon.ico` on first visit.
- **Recommended Fix:** Add a lightweight local static SVG favicon (`app/static/favicon.svg`) and link `<link rel="icon" type="image/svg+xml" href="{{ url_for('static', filename='favicon.svg', v=app_version) }}">` in `base.html` and `login.html` (100% CSP `'self'` compliant).

#### L-02: Missing Explicit `width`/`height` Attributes on `img.thumb` Elements
- **Issue & Category:** Performance (Cumulative Layout Shift / CLS)
- **Location:** `dashboard.html:134`, `logs.html:54, 232, 311`, `log_detail.html:214`
- **User Impact:** Thumbnail images shift row height slightly while decoding on slower LAN connections.
- **Recommended Fix:** Add `width="84" height="54" loading="lazy"` to `img.thumb` elements.

#### L-03: Raw Emoji Glyphs in Icon Buttons Without `aria-hidden="true"`
- **Issue & Category:** Accessibility & Cross-OS Visual Consistency
- **Location:** `base.html:22, 72`, `login.html:32`, `core.js:187, 210`
- **User Impact:** Emoji characters (`👁`, `🙈`, `☰`, `✕`) render inconsistently across Windows/Linux/Android fonts and may be read literally by some screen readers unless wrapped.
- **Recommended Fix:** Wrap button icons in `<span aria-hidden="true">...</span>` or use crisp 16×16 inline `<svg aria-hidden="true">` icons (100% CSP-safe).

#### L-04: Unused CSS Selectors & Legacy Domain Term `"Warga"`
- **Issue & Category:** Frontend Architecture & Domain Consistency
- **Location:** `app/static/style.css:668-672` (`.btn-md` unused in templates), `app/routes/vehicles.py:16` (`OWNER_TYPES = ("warga", "karyawan", "tamu")` rendered in `vehicles.html:103`)
- **User Impact:** Minor dead CSS rules and residential terminology (`Warga`) inside an industrial/customs gate system.
- **Recommended Fix:** Remove unused `.btn-md` (or apply consistently) and map display label for `warga` → `Internal / Operasional` in `vehicles.html` (preserving DB value `"warga"` so zero tests or schema constraints break).

#### L-05: Nested `<dialog>` Stacking When Opening Lightbox From `#log-quick-modal`
- **Issue & Category:** Modal Stacking Edge Case
- **Location:** `Tugas Citra Digital/prototype/app/static/js/core.js:46-66, 235-248`
- **User Impact:** Clicking `#qm-snapshot` inside `#log-quick-modal` opens `#lightbox-dialog` on top (works in modern Chromium), but closing `#lightbox-dialog` restores focus to `#qm-snapshot` while keeping `has-modal-open` correctly only if `syncBodyScrollLock()` checks remaining open dialogs (already handled, but `Esc` handling should be verified across Firefox/WebKit).
- **Recommended Fix:** Explicitly guard `closeModal()` so focus always returns to the active element inside the underlying open dialog.

---

## 3. Phased Remediation Plan

### Phase A — Low-Risk Quick Wins (CSS & Template Fixes, ~30 min, 0 Backend Breaking Changes)
1. **Fix `#nav-toggle` desktop visibility (H-01):** Move `button.nav-toggle, .nav-toggle { display: none; }` below `button.btn-icon` in `style.css`.
2. **Fix `/camera` & `/training` mobile `375px` overflow/clipping (C-01, M-01):** Add `min-width: 0` on `.cam-slot` and `.training-top-grid > .card`, wrap badges/controls at `≤ 640px`, and apply `overflow-wrap: anywhere` on `table.kv` mobile cells.
3. **Fix WCAG DevTools form warnings & Skip Link (H-04, H-05):** Add `id="guard-officer"` on `log_detail.html:100`, replace 3 unassociated `<label>` tags with `.field-label` + `aria-labelledby`, and add `.skip-link` + `#main-content` in `base.html`.
4. **Fix sticky `thead th` & `.cam-stage` desktop height & `:active` / mobile `.btn-sm` (H-03, M-02, M-03, M-05):** Add `.table-scroll--page`, raise `.cam-stage` clamp at `≥ 1400px`, add `:active` press feedback, and bump `.btn-sm` to `40px` on `≤ 640px`.
5. **Add `favicon.svg` & `width`/`height`/`loading="lazy"` on `img.thumb` (L-01, L-02):** Eliminate `404 /favicon.ico` and thumbnail CLS.

### Phase B — Structural UI & Architecture Refactors (~45 min, 100% Test-Protected)
1. **Fix `#log-quick-modal` data parity on `/logs` (H-02):** Export `fused_score` & `reason` in `app/routes/logs.py::_group_log_entries()`.
2. **Deduplicate `.js-log-quick` via Jinja2 macro (M-04):** Create `log_quick_btn(...)` in `app/templates/partials/macros.html` and replace all 5 duplicated blocks across `dashboard.html` and `logs.html`.
3. **Enhance async UX & safety (M-03, M-06, M-07):** Add `showConfirm` for `reject` in `log_detail.js`, shimmer skeleton rows + `.is-loading` in `audit_logs.js`, client-side file size/count guard + `pagehide` URL cleanup in `upload.js`, and focus-preserving polling in `dashboard.js`.
4. **Polish icons & domain labels (L-03, L-04, L-05):** Wrap icon glyphs with `aria-hidden="true"` (or inline SVG), add friendly display label for `owner_type` in `vehicles.html`, and add regression checks to `tests/test_pipeline.py`.

### Verification Gate (After Approval & Execution)
- Re-run all 4 static CSP scans (`0` inline `style=`, `0` inline `on*=`, `0` inline `<script>`, `0` external `https?://`).
- Re-run `python tests/test_pipeline.py` (`100% PASS`).
- Re-verify live browser at `1440×900`, `768×1024`, and `375×812` (`0` desktop `#nav-toggle`, `0` mobile `/camera` overflow, `0` `/favicon.ico` 404, `0` DevTools form a11y warnings).
