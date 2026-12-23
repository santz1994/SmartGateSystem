# Logging Audit Report — SmartGateSystem

> **Historical snapshot:** Bagian 1–6 mencatat temuan dan rekomendasi sebelum
> remediasi, bukan status source saat ini. Status verifikasi yang lebih baru
> tercatat di bagian 7. Laporan logging ini tidak menyatakan integrasi HRApp
> atau aktuasi gerbang fisik.

**Target Repository:** `santz1994/smartgatesystem`  
**Audit Scope:** Operational Gate Logging, Application/Runtime Logging, Security Audit Trails, and Concurrency Reliability  
**Basis of Review:** Repository structure and module manifest (`app/`, `templates/`, `docs/`). *Note: Line-by-line verification items are flagged explicitly where raw source code inspection is required.*

---

## 1. Executive Summary

`SmartGateSystem` separates **vehicle access logging** cleanly at the UI level (`logs.html`, `log_detail.html`), but lacks a dedicated **application and security logging architecture** in the backend (`app/`). Because the system is evolving toward multi-camera RTSP ingestion (`camera_manager.py`, `RENCANA_MULTI_KAMERA_4CH.md`), relying on ad-hoc console output or unrotated logs creates operational blind spots, security exposure risks (e.g., leaked RTSP credentials), and potential SQLite write-lock bottlenecks.

---

## 2. Current Logging Landscape

### 2.1 Operational Access Logging (Gate Events)
* **Frontend Surface:**
  * `app/templates/logs.html` (5.5 KB): Main event ledger and filtering interface.
  * `app/templates/log_detail.html` (10.9 KB): Largest template in the project, serving as the granular inspection view for individual detections (evidence snapshots, OCR plate output, confidence scores, and access decisions).
* **Backend Coupling:**
  * Event persistence, query filtering, and business logic are embedded inside monolithic files: `app/db.py` (41.9 KB), `app/service.py` (41.0 KB), and `app/web.py` (42.6 KB).

### 2.2 Application & Runtime Logging
* **Missing Dedicated Module:** There is no `app/logger.py` or `app/logging_config.py` in the codebase.
* **Implied Risk:** Logging is likely handled via default Flask/Werkzeug/Waitress stdout streams or scattered `print()` / `logging.getLogger()` calls inside `run.py`, `pipeline.py`, `ocr.py`, and `camera_manager.py`.

### 2.3 Security & Operator Audit Logging
* **Gap Identified:** While `app/auth.py` (3.2 KB) manages authentication, there is no visible separation between **vehicle access logs** (automated CV events) and **operator audit logs** (human administrative actions).

---

## 3. Key Findings & Risks

| Severity | Finding | Affected Modules | Impact |
| :--- | :--- | :--- | :--- |
| **High** | **No Centralized Log Configuration / Rotation** | `run.py`, `config.py`, `camera_manager.py` | Unbounded log files or ephemeral stdout logs make post-mortem debugging of camera drops, OCR timeouts, and crashes impossible in production. |
| **High** | **Potential Credential Leakage in Logs** | `camera_manager.py`, `camera_settings.html`, `auth.py` | RTSP URLs (`rtsp://user:pass@ip:554/...`) or session/sticker tokens logged during connection errors expose sensitive credentials in plaintext. |
| **High** | **SQLite Write Contention on Multi-Camera Logging** | `db.py`, `service.py`, `camera_manager.py` | Concurrent gate events from 2–4 cameras writing simultaneously to SQLite without WAL mode and busy timeouts will trigger `sqlite3.OperationalError: database is locked`. |
| **Medium** | **Missing Operator Audit Trail** | `auth.py`, `web.py`, `vehicles.py`, `bookings.html` | Manual gate overrides, vehicle registry edits, booking deletions, and failed login attempts cannot be attributed to a specific operator (`who`, `when`, `before/after`). |
| **Medium** | **No Correlation IDs Across Pipeline Stages** | `pipeline.py`, `detect_yolo.py`, `ocr.py`, `fusion.py` | Difficult to trace a single vehicle's journey across `cctv1_approach` → `cctv2_gate` → OCR → DB write when multiple vehicles arrive in quick succession. |
| **Low** | **No Log Retention / Archival Policy** | `db.py`, `data/` | Continuous snapshot and event logging will eventually exhaust disk space on edge hardware (e.g., mini-PC / Jetson / NUC). |

---

## 4. Code-Level Verification Checklist

Use this checklist when auditing the raw source files:

- [ ] **`app/config.py` & `run.py`**: Verify whether `logging.config.dictConfig` and `RotatingFileHandler` / `TimedRotatingFileHandler` are configured at startup.
- [ ] **`app/camera_manager.py`**: Check how RTSP stream disconnects, frame decode failures, and reconnect loops are logged (ensure rate-limiting so a dead camera does not spam gigabytes of logs).
- [ ] **`app/camera_manager.py` & `app/web.py`**: Verify that RTSP URLs are sanitized (masking `user:pass@`) before being written to any log or error response.
- [ ] **`app/db.py`**: Confirm SQLite is initialized with `PRAGMA journal_mode=WAL;` and `PRAGMA busy_timeout=5000;` for concurrent log writes.
- [ ] **`app/pipeline.py` & `app/ocr.py`**: Check whether inference latency (YOLO ms, OCR ms, total pipeline ms) is logged for performance monitoring.
- [ ] **`app/auth.py`**: Verify failed login attempts, lockouts, and session expirations are logged with client IP and username.

---

## 5. Recommended Logging Architecture

### 5.1 Introduce `app/logging_config.py`
Centralize all runtime logging into a dedicated module initialized in `run.py`:
* **Handlers:**
  * `console`: Human-readable format for local development.
  * `app_file`: `RotatingFileHandler("logs/smartgate.log", maxBytes=10_000_000, backupCount=5)` for `INFO` and above.
  * `error_file`: `RotatingFileHandler("logs/error.log", maxBytes=10_000_000, backupCount=5)` for `ERROR` and above.
* **Sanitization Filter:** Attach a `logging.Filter` that redacts RTSP credentials (`rtsp://***:***@...`), passwords, and bearer/sticker tokens automatically.

### 5.2 Add Request & Event Correlation IDs
Generate a short `event_id` (e.g., UUID4 prefix) when a frame enters `pipeline.py` and pass it through `detect_yolo.py`, `ocr.py`, `fusion.py`, and `db.py`. This links all debug logs directly to the database row displayed in `log_detail.html`.

### 5.3 Separate Security/Operator Audit Logs
Add a dedicated `audit_logs` table in `app/db.py` to track administrative actions:

| Column | Type | Purpose |
| :--- | :--- | :--- |
| `id` | `INTEGER PK` | Auto-increment ID |
| `timestamp` | `TEXT (ISO-8601)` | UTC/WIB timestamp of the action |
| `actor_id` | `TEXT` | Authenticated username / user ID |
| `action` | `TEXT` | e.g., `MANUAL_GATE_OPEN`, `VEHICLE_DELETE`, `CAMERA_UPDATE`, `LOGIN_FAILED` |
| `target_type` | `TEXT` | e.g., `vehicle`, `booking`, `camera`, `auth` |
| `target_id` | `TEXT` | ID of the affected record |
| `details_json` | `TEXT` | Sanitized before/after diff or reason |
| `ip_address` | `TEXT` | Client IP address |

### 5.4 Implement Log & Snapshot Retention
Add a scheduled background cleanup task (or CLI script under `tools/`) to:
1. Purge or archive gate event snapshots older than $N$ days (configurable via `RETENTION_DAYS` in `config.py`).
2. Vacuum SQLite periodically during off-peak hours.

---

## 6. Priority Remediation Roadmap

1. **Immediate:** Add `app/logging_config.py` with `RotatingFileHandler` and an RTSP credential-masking filter.
2. **Short-Term:** Enable SQLite WAL mode and busy timeouts in `app/db.py` before deploying multi-camera streams.
3. **Medium-Term:** Implement the `audit_logs` table and wire it into `auth.py`, `vehicles.py`, `bookings`, and manual gate actions.
4. **Long-Term:** Add `event_id` correlation across `pipeline.py` and automated snapshot retention cleanup.

---

## 7. Verification & Remediation Status (2026-12-08 — Source-Code Audit)

| Finding | Verification on Live Source Code | Status |
| :--- | :--- | :---: |
| Centralized log rotation (`app/logging_config.py`) | Implemented `RotatingFileHandler` (`data/logs/smartgate.log` & `error.log`, 10 MB × 5) initialized in `run.py` & `web.py:create_app()`. | **Closed** |
| RTSP / token credential masking in logs | Implemented `SensitiveDataFilter` (`app/logging_config.py`) + `mask_rtsp_url()`/`preserve_masked_rtsp()` (`app/db.py`) + rate-limited RTSP error logs (`app/camera_manager.py`). | **Closed** |
| SQLite write contention (`WAL` + `busy_timeout`) | Enforced `PRAGMA journal_mode = WAL`, `PRAGMA busy_timeout = 5000`, `PRAGMA synchronous = NORMAL` per connection in `app/db.py:connect()`. | **Closed** |
| Thread-safe deduplication & stale `IN` pairing guard | Added `_RECENT_LOG_LOCK` in `app/service.py:_plate_log_duplicate()` and `MAX_PAIR_DWELL_HOURS=168` guard in `app/db.py:_pair_exit_in_tx()`. | **Closed** |
| Separate operator audit trail (`audit_logs`) | Added `audit_logs` table, `db.insert_audit_log()`, `GET /api/audit-logs` (admin-only), wired to login/logout, override/reject/update, vehicles, bookings, camera config, and settings. | **Closed** |
| Correlation ID & snapshot retention | Verified existing `session_id` correlation across `service.py`/`db.py` and `_prune_snapshots()` (`MAX_SNAPSHOT_SESSIONS=200`). | **Verified** |
| Automated regression verification | `python tests\test_pipeline.py` — **211/211 checks passing**. | **Verified** |