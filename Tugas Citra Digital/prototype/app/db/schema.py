"""Skema DDL SQLite, migrasi idempoten, dan seeding default prototipe."""

from __future__ import annotations

import os
import sqlite3

from .. import config
from .connection import session

SCHEMA = """
PRAGMA journal_mode = WAL;
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS users (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    username      TEXT NOT NULL UNIQUE,
    full_name     TEXT NOT NULL,
    role          TEXT NOT NULL CHECK (role IN ('admin', 'satpam', 'hrga', 'beacukai')),
    password_hash TEXT,
    created_at    TEXT NOT NULL DEFAULT (datetime('now', '+7 hours'))
);

CREATE TABLE IF NOT EXISTS gate_devices (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    code               TEXT UNIQUE,
    name               TEXT NOT NULL,
    lane_id            TEXT NOT NULL DEFAULT 'LANE_IN',
    direction          TEXT NOT NULL CHECK (direction IN ('in', 'out', 'IN', 'OUT')),
    cctv_role          TEXT NOT NULL CHECK (cctv_role IN ('gate', 'gate_plate', 'gate_vehicle', 'approach')),
    source_type        TEXT NOT NULL DEFAULT 'webcam'
                       CHECK (source_type IN ('rtsp', 'webcam', 'manual')),
    rtsp_url           TEXT,
    sub_rtsp_url       TEXT,
    webcam_device_id   TEXT,
    roi_json           TEXT NOT NULL DEFAULT '[0.05,0.35,0.95,1.0]',
    priority           INTEGER NOT NULL DEFAULT 2,
    assist_source_code TEXT,
    status                   TEXT NOT NULL DEFAULT 'OFFLINE',
    last_seen_at             TEXT,
    object_detection_enabled INTEGER NOT NULL DEFAULT 1,
    is_active                INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS master_vehicles (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    plate_number     TEXT NOT NULL UNIQUE,
    sticker_code     TEXT UNIQUE,
    owner_name       TEXT NOT NULL,
    owner_type       TEXT NOT NULL CHECK (owner_type IN ('warga', 'karyawan', 'tamu')),
    vehicle_type     TEXT NOT NULL DEFAULT 'car',
    requires_booking INTEGER NOT NULL DEFAULT 0,
    valid_until      TEXT,
    is_active        INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS car_bookings (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    plate_number  TEXT NOT NULL,
    purpose       TEXT NOT NULL,
    valid_from    TEXT NOT NULL,
    valid_to      TEXT NOT NULL,
    status        TEXT NOT NULL DEFAULT 'active'
                  CHECK (status IN ('active', 'expired', 'cancelled'))
);

CREATE TABLE IF NOT EXISTS vehicle_bookings (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    plate_number           TEXT NOT NULL,
    visit_category         TEXT NOT NULL DEFAULT 'GUEST'
                           CHECK (visit_category IN ('COMPANY_CAR', 'EMPLOYEE', 'CARGO_LOGISTIC', 'GUEST')),
    driver_or_guest_name   TEXT NOT NULL DEFAULT '',
    company_or_vendor      TEXT NOT NULL DEFAULT '',
    visit_purpose_or_host  TEXT NOT NULL DEFAULT '',
    bc_doc_type            TEXT NOT NULL DEFAULT 'NONE'
                           CHECK (bc_doc_type IN ('NONE', 'BC 2.3', 'BC 2.5', 'BC 2.7', 'BC 4.0', 'BC 4.1', 'SURAT_JALAN')),
    bc_doc_number          TEXT NOT NULL DEFAULT '',
    valid_from             TEXT NOT NULL,
    valid_until            TEXT NOT NULL,
    status                 TEXT NOT NULL DEFAULT 'ACTIVE'
                           CHECK (status IN ('ACTIVE', 'USED', 'EXPIRED', 'CANCELLED')),
    created_by             TEXT NOT NULL DEFAULT '',
    created_at             TEXT NOT NULL DEFAULT (datetime('now', '+7 hours'))
);

CREATE TABLE IF NOT EXISTS detection_events (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id         TEXT NOT NULL,
    source             TEXT NOT NULL CHECK (source IN ('cctv', 'manual')),
    device_id          INTEGER REFERENCES gate_devices(id),
    camera_code        TEXT,
    direction          TEXT,
    cctv_role          TEXT,
    is_assist          INTEGER NOT NULL DEFAULT 0,
    image_path         TEXT,
    plate_text         TEXT,
    plate_confidence   REAL NOT NULL DEFAULT 0,
    sticker_code       TEXT,
    sticker_confidence REAL NOT NULL DEFAULT 0,
    fused_score        REAL NOT NULL DEFAULT 0,
    sharpness          REAL NOT NULL DEFAULT 0,
    is_best_frame      INTEGER NOT NULL DEFAULT 0,
    ocr_backend        TEXT,
    vehicle_class      TEXT,
    created_at         TEXT NOT NULL DEFAULT (datetime('now', '+7 hours'))
);

CREATE TABLE IF NOT EXISTS gate_logs (
    id                     INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id             TEXT NOT NULL,
    decision               TEXT NOT NULL CHECK (decision IN
                             ('AUTO_OPEN','NO_MATCH','OCR_FAILED','LOW_CONFIDENCE',
                              'MANUAL_OVERRIDE','REJECTED')),
    plate_text             TEXT,
    sticker_code           TEXT,
    fused_score            REAL NOT NULL DEFAULT 0,
    matched_vehicle_id     INTEGER REFERENCES master_vehicles(id),
    matched_booking_id     INTEGER REFERENCES car_bookings(id),
    snapshot_url           TEXT,
    reason                 TEXT,
    override_by            TEXT,
    override_note          TEXT,
    override_at            TEXT,
    direction              TEXT NOT NULL DEFAULT 'IN'
                           CHECK (direction IN ('IN', 'OUT')),
    visit_category         TEXT NOT NULL DEFAULT 'GUEST'
                           CHECK (visit_category IN ('COMPANY_CAR', 'EMPLOYEE', 'CARGO_LOGISTIC', 'GUEST')),
    paired_log_id          INTEGER REFERENCES gate_logs(id),
    dwell_minutes          INTEGER,
    driver_or_guest_name   TEXT NOT NULL DEFAULT '',
    company_or_vendor      TEXT NOT NULL DEFAULT '',
    visit_purpose_or_host  TEXT NOT NULL DEFAULT '',
    bc_doc_type            TEXT NOT NULL DEFAULT 'NONE'
                           CHECK (bc_doc_type IN ('NONE', 'BC 2.3', 'BC 2.5', 'BC 2.7', 'BC 4.0', 'BC 4.1', 'SURAT_JALAN')),
    bc_doc_number          TEXT NOT NULL DEFAULT '',
    seal_number            TEXT NOT NULL DEFAULT '',
    primary_device_id      INTEGER REFERENCES gate_devices(id),
    lane_id                TEXT,
    assist_used            INTEGER NOT NULL DEFAULT 0,
    created_at             TEXT NOT NULL DEFAULT (datetime('now', '+7 hours')),
    CHECK (decision <> 'MANUAL_OVERRIDE'
           OR (override_by IS NOT NULL AND override_note IS NOT NULL))
);

CREATE TABLE IF NOT EXISTS system_settings (
    key    TEXT PRIMARY KEY,
    value  TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    actor        TEXT NOT NULL,
    role         TEXT NOT NULL DEFAULT '',
    action       TEXT NOT NULL,
    target_type  TEXT NOT NULL DEFAULT '',
    target_id    TEXT NOT NULL DEFAULT '',
    details_json TEXT NOT NULL DEFAULT '{}',
    ip_address   TEXT NOT NULL DEFAULT '',
    created_at   TEXT NOT NULL DEFAULT (datetime('now', '+7 hours'))
);

CREATE INDEX IF NOT EXISTS idx_detection_session ON detection_events(session_id);
CREATE INDEX IF NOT EXISTS idx_gate_logs_created ON gate_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_gate_logs_decision ON gate_logs(decision);
CREATE INDEX IF NOT EXISTS idx_bookings_plate ON car_bookings(plate_number, status);
CREATE INDEX IF NOT EXISTS idx_vehicle_bookings_plate_status ON vehicle_bookings(plate_number, status);
CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON audit_logs(action, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_audit_logs_actor ON audit_logs(actor, created_at DESC);
"""

SEED_USERS = [
    ("admin", "Administrator Sistem", "admin"),
    ("satpam1", "Budi Santoso", "satpam"),
    ("hrga1", "Rina Kusuma (HRGA)", "hrga"),
    ("beacukai1", "Petugas Pengawas Bea Cukai", "beacukai"),
]

SEED_PASSWORDS = {
    "admin": os.getenv("SGS_ADMIN_PASSWORD", config.ADMIN_PASSWORD),
    "satpam1": os.getenv("SGS_SATPAM_PASSWORD", config.SATPAM_PASSWORD),
    "hrga1": os.getenv("SGS_HRGA_PASSWORD", config.HRGA_PASSWORD),
    "beacukai1": os.getenv("SGS_BEACUKAI_PASSWORD", config.BEACUKAI_PASSWORD),
}

SEED_DEVICES = [
    (
        "cam_in_gate",
        "CCTV 1 - Gerbang Masuk (Plat Nomor)",
        "LANE_IN",
        "in",
        "gate",
        "rtsp" if config.DEFAULT_CAMERA_RTSP["cam_in_gate"] else "webcam",
        config.DEFAULT_CAMERA_RTSP["cam_in_gate"] or "rtsp://192.168.10.12:554/stream1",
        "",
        "",
        "[0.05,0.35,0.95,1.0]",
        1,
        None,
        0,
        1,
    ),
    (
        "cam_in_approach",
        "CCTV 2 - Gerbang Masuk (Jenis Kendaraan & Penguat Plat)",
        "LANE_IN",
        "in",
        "gate_vehicle",
        "rtsp" if config.DEFAULT_CAMERA_RTSP["cam_in_approach"] else "webcam",
        config.DEFAULT_CAMERA_RTSP["cam_in_approach"] or "rtsp://192.168.10.11:554/stream1",
        "",
        "",
        "[0.05,0.35,0.95,1.0]",
        2,
        None,
        1,
        1,
    ),
    (
        "cam_out_gate",
        "CCTV 3 - Gerbang Keluar (Plat Nomor)",
        "LANE_OUT",
        "out",
        "gate",
        "rtsp" if config.DEFAULT_CAMERA_RTSP["cam_out_gate"] else "webcam",
        config.DEFAULT_CAMERA_RTSP["cam_out_gate"] or "rtsp://192.168.10.14:554/stream1",
        "",
        "",
        "[0.05,0.35,0.95,1.0]",
        1,
        None,
        0,
        1,
    ),
    (
        "cam_out_approach",
        "CCTV 4 - Gerbang Keluar (Jenis Kendaraan & Penguat Plat)",
        "LANE_OUT",
        "out",
        "gate_vehicle",
        "rtsp" if config.DEFAULT_CAMERA_RTSP["cam_out_approach"] else "webcam",
        config.DEFAULT_CAMERA_RTSP["cam_out_approach"] or "rtsp://192.168.10.13:554/stream1",
        "",
        "",
        "[0.05,0.35,0.95,1.0]",
        2,
        None,
        1,
        1,
    ),
]

SEED_VEHICLES = [
    ("B 1234 XYZ", "STK-WRG-0042", "Ahmad Wijaya", "warga", "car", 0, None),
    ("D 5678 ABC", "STK-KRY-0107", "Siti Rahayu", "karyawan", "car", 0, None),
    ("B 9012 QWE", None, "PT Mitra Logistik", "tamu", "truck", 1, None),
]

SEED_BOOKINGS = [
    ("B 9012 QWE", "Pengiriman material", "2020-01-01 00:00:00", "2099-12-31 23:59:59", "active"),
]

SEED_VEHICLE_BOOKINGS = [
    (
        "B 9012 QWE",
        "CARGO_LOGISTIC",
        "Hendra Wijaya",
        "PT Mitra Logistik",
        "Gudang Bahan Baku / Warehouse",
        "BC 4.0",
        "000123-20261127",
        "2020-01-01 00:00:00",
        "2099-12-31 23:59:59",
        "ACTIVE",
        "hrga1",
    ),
]

_GATE_LOG_MIGRATIONS: tuple[tuple[str, str], ...] = (
    ("direction", "TEXT NOT NULL DEFAULT 'IN'"),
    ("visit_category", "TEXT NOT NULL DEFAULT 'GUEST'"),
    ("paired_log_id", "INTEGER"),
    ("dwell_minutes", "INTEGER"),
    ("driver_or_guest_name", "TEXT NOT NULL DEFAULT ''"),
    ("company_or_vendor", "TEXT NOT NULL DEFAULT ''"),
    ("visit_purpose_or_host", "TEXT NOT NULL DEFAULT ''"),
    ("bc_doc_type", "TEXT NOT NULL DEFAULT 'NONE'"),
    ("bc_doc_number", "TEXT NOT NULL DEFAULT ''"),
    ("seal_number", "TEXT NOT NULL DEFAULT ''"),
    ("primary_device_id", "INTEGER"),
    ("lane_id", "TEXT"),
    ("assist_used", "INTEGER NOT NULL DEFAULT 0"),
)

_GATE_DEVICE_MIGRATIONS: tuple[tuple[str, str], ...] = (
    ("code", "TEXT"),
    ("lane_id", "TEXT NOT NULL DEFAULT 'LANE_IN'"),
    ("source_type", "TEXT NOT NULL DEFAULT 'webcam'"),
    ("sub_rtsp_url", "TEXT"),
    ("webcam_device_id", "TEXT"),
    ("roi_json", "TEXT NOT NULL DEFAULT '[0.05,0.35,0.95,1.0]'"),
    ("priority", "INTEGER NOT NULL DEFAULT 2"),
    ("assist_source_code", "TEXT"),
    ("status", "TEXT NOT NULL DEFAULT 'OFFLINE'"),
    ("last_seen_at", "TEXT"),
    ("object_detection_enabled", "INTEGER"),
)

_DETECTION_EVENT_MIGRATIONS: tuple[tuple[str, str], ...] = (
    ("device_id", "INTEGER"),
    ("camera_code", "TEXT"),
    ("direction", "TEXT"),
    ("cctv_role", "TEXT"),
    ("is_assist", "INTEGER NOT NULL DEFAULT 0"),
)


def _migrate_users_roles(conn: sqlite3.Connection) -> None:
    """Perluas CHECK constraint users.role pada DB lama agar menerima hrga & beacukai."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'users'"
    ).fetchone()
    ddl = row["sql"] if row and row["sql"] else ""
    if "'hrga'" in ddl and "'beacukai'" in ddl:
        return
    users_cols = {r["name"] for r in conn.execute("PRAGMA table_info(users)")}
    has_pw = "password_hash" in users_cols
    conn.execute(
        """
        CREATE TABLE users_v2 (
            id            INTEGER PRIMARY KEY AUTOINCREMENT,
            username      TEXT NOT NULL UNIQUE,
            full_name     TEXT NOT NULL,
            role          TEXT NOT NULL CHECK (role IN ('admin', 'satpam', 'hrga', 'beacukai')),
            password_hash TEXT,
            created_at    TEXT NOT NULL DEFAULT (datetime('now', '+7 hours'))
        )
        """
    )
    if has_pw:
        conn.execute(
            "INSERT INTO users_v2 (id, username, full_name, role, password_hash, created_at) "
            "SELECT id, username, full_name, role, password_hash, created_at FROM users"
        )
    else:
        conn.execute(
            "INSERT INTO users_v2 (id, username, full_name, role, created_at) "
            "SELECT id, username, full_name, role, created_at FROM users"
        )
    conn.execute("DROP TABLE users")
    conn.execute("ALTER TABLE users_v2 RENAME TO users")


def _migrate_gate_devices_roles(conn: sqlite3.Connection) -> None:
    """Perluas CHECK constraint gate_devices.cctv_role agar menerima peran 2-kamera depan gerbang."""
    row = conn.execute(
        "SELECT sql FROM sqlite_master WHERE type = 'table' AND name = 'gate_devices'"
    ).fetchone()
    ddl = row["sql"] if row and row["sql"] else ""
    if "'gate_vehicle'" in ddl:
        return
    if conn.in_transaction:
        conn.commit()
    conn.execute("PRAGMA foreign_keys = OFF")
    try:
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(gate_devices)")]
        conn.execute(
            """
            CREATE TABLE gate_devices_v2 (
                id                       INTEGER PRIMARY KEY AUTOINCREMENT,
                code                     TEXT UNIQUE,
                name                     TEXT NOT NULL,
                lane_id                  TEXT NOT NULL DEFAULT 'LANE_IN',
                direction                TEXT NOT NULL CHECK (direction IN ('in', 'out', 'IN', 'OUT')),
                cctv_role                TEXT NOT NULL CHECK (cctv_role IN ('gate', 'gate_plate', 'gate_vehicle', 'approach')),
                source_type              TEXT NOT NULL DEFAULT 'webcam'
                                         CHECK (source_type IN ('rtsp', 'webcam', 'manual')),
                rtsp_url                 TEXT,
                sub_rtsp_url             TEXT,
                webcam_device_id         TEXT,
                roi_json                 TEXT NOT NULL DEFAULT '[0.05,0.35,0.95,1.0]',
                priority                 INTEGER NOT NULL DEFAULT 2,
                assist_source_code       TEXT,
                status                   TEXT NOT NULL DEFAULT 'OFFLINE',
                last_seen_at             TEXT,
                object_detection_enabled INTEGER NOT NULL DEFAULT 1,
                is_active                INTEGER NOT NULL DEFAULT 1
            )
            """
        )
        v2_cols = {
            "id", "code", "name", "lane_id", "direction", "cctv_role", "source_type",
            "rtsp_url", "sub_rtsp_url", "webcam_device_id", "roi_json", "priority",
            "assist_source_code", "status", "last_seen_at", "object_detection_enabled", "is_active",
        }
        shared = [c for c in cols if c in v2_cols]
        col_list = ", ".join(shared)
        select_exprs = [
            "COALESCE(object_detection_enabled, CASE WHEN cctv_role IN ('gate', 'gate_plate') THEN 0 ELSE 1 END)"
            if c == "object_detection_enabled"
            else c
            for c in shared
        ]
        conn.execute(
            f"INSERT INTO gate_devices_v2 ({col_list}) SELECT {', '.join(select_exprs)} FROM gate_devices"
        )
        conn.execute("DROP TABLE gate_devices")
        conn.execute("ALTER TABLE gate_devices_v2 RENAME TO gate_devices")
        conn.commit()
    finally:
        conn.execute("PRAGMA foreign_keys = ON")


def _migrate(conn: sqlite3.Connection) -> None:
    """Tambah kolom/tabel/indeks yang belum ada di DB lama secara idempoten."""
    _migrate_gate_devices_roles(conn)

    existing = {row["name"] for row in conn.execute("PRAGMA table_info(detection_events)")}
    if "vehicle_class" not in existing:
        conn.execute("ALTER TABLE detection_events ADD COLUMN vehicle_class TEXT")
    for col_name, col_def in _DETECTION_EVENT_MIGRATIONS:
        if col_name not in existing:
            conn.execute(f"ALTER TABLE detection_events ADD COLUMN {col_name} {col_def}")

    dev_cols = {row["name"] for row in conn.execute("PRAGMA table_info(gate_devices)")}
    for col_name, col_def in _GATE_DEVICE_MIGRATIONS:
        if col_name not in dev_cols:
            conn.execute(f"ALTER TABLE gate_devices ADD COLUMN {col_name} {col_def}")
    conn.execute(
        "UPDATE gate_devices "
        "SET object_detection_enabled = CASE WHEN cctv_role IN ('gate', 'gate_plate') THEN 0 ELSE 1 END "
        "WHERE object_detection_enabled IS NULL"
    )

    conn.execute(
        "UPDATE gate_devices SET code = 'cam_in_approach', lane_id = 'LANE_IN', priority = 2 "
        "WHERE code IS NULL AND LOWER(direction) = 'in' AND cctv_role IN ('approach', 'gate_vehicle')"
    )
    conn.execute(
        "UPDATE gate_devices SET code = 'cam_in_gate', lane_id = 'LANE_IN', priority = 1 "
        "WHERE code IS NULL AND LOWER(direction) = 'in' AND cctv_role IN ('gate', 'gate_plate')"
    )
    conn.execute(
        "UPDATE gate_devices SET code = 'cam_out_approach', lane_id = 'LANE_OUT', priority = 2 "
        "WHERE code IS NULL AND LOWER(direction) = 'out' AND cctv_role IN ('approach', 'gate_vehicle')"
    )
    conn.execute(
        "UPDATE gate_devices SET code = 'cam_out_gate', lane_id = 'LANE_OUT', priority = 1 "
        "WHERE code IS NULL AND LOWER(direction) = 'out' AND cctv_role IN ('gate', 'gate_plate')"
    )
    # Migrasi peran & nama bawaan lama (approach -> 2 kamera depan gerbang: Plat Nomor + Jenis Kendaraan & Penguat).
    conn.execute("UPDATE gate_devices SET cctv_role = 'gate_vehicle' WHERE cctv_role = 'approach'")
    legacy_name_map = (
        ("cam_in_gate", "CCTV 1 - Gerbang Masuk (Plat Nomor)", ("CCTV 2 - Gate Masuk", "CCTV 2 - Zona Gate")),
        (
            "cam_in_approach",
            "CCTV 2 - Gerbang Masuk (Jenis Kendaraan & Penguat Plat)",
            ("CCTV 1 - Pendekatan Masuk", "CCTV 1 - Zona Pendekatan"),
        ),
        ("cam_out_gate", "CCTV 3 - Gerbang Keluar (Plat Nomor)", ("CCTV 4 - Gate Keluar", "CCTV 4 - Zona Gate")),
        (
            "cam_out_approach",
            "CCTV 4 - Gerbang Keluar (Jenis Kendaraan & Penguat Plat)",
            ("CCTV 3 - Pendekatan Keluar", "CCTV 3 - Zona Pendekatan"),
        ),
    )
    for code_val, new_name, old_names in legacy_name_map:
        marks = ", ".join("?" * len(old_names))
        conn.execute(
            f"UPDATE gate_devices SET name = ? WHERE code = ? AND name IN ({marks})",
            (new_name, code_val, *old_names),
        )
    conn.execute(
        "CREATE UNIQUE INDEX IF NOT EXISTS idx_gate_devices_code "
        "ON gate_devices(code) WHERE code IS NOT NULL"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_detection_device ON detection_events(device_id)")

    _migrate_users_roles(conn)
    users_cols = {row["name"] for row in conn.execute("PRAGMA table_info(users)")}
    if "password_hash" not in users_cols:
        conn.execute("ALTER TABLE users ADD COLUMN password_hash TEXT")

    log_cols = {row["name"] for row in conn.execute("PRAGMA table_info(gate_logs)")}
    for col_name, col_def in _GATE_LOG_MIGRATIONS:
        if col_name not in log_cols:
            conn.execute(f"ALTER TABLE gate_logs ADD COLUMN {col_name} {col_def}")

    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_gate_logs_dir_cat_created "
        "ON gate_logs(direction, visit_category, created_at DESC)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_gate_logs_bc_doc ON gate_logs(bc_doc_number)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_vehicle_bookings_plate_status "
        "ON vehicle_bookings(plate_number, status)"
    )
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_created ON audit_logs(created_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_action ON audit_logs(action, created_at DESC)")
    conn.execute("CREATE INDEX IF NOT EXISTS idx_audit_logs_actor ON audit_logs(actor, created_at DESC)")
    conn.execute(
        "CREATE INDEX IF NOT EXISTS idx_gate_logs_unclosed ON gate_logs(direction, paired_log_id, created_at DESC)"
    )


def init_db(force: bool = False) -> None:
    """Buat skema + seed. Idempoten; ``force`` menghapus DB lama."""
    if force and config.DB_PATH.exists():
        config.DB_PATH.unlink()
    with session() as conn:
        conn.executescript(SCHEMA)
        _migrate(conn)
        from ..auth import hash_password

        if conn.execute("SELECT COUNT(*) FROM users").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO users (username, full_name, role, password_hash) VALUES (?,?,?,?)",
                [(u, n, r, hash_password(SEED_PASSWORDS[u])) for u, n, r in SEED_USERS],
            )
            conn.executemany(
                "INSERT INTO master_vehicles "
                "(plate_number, sticker_code, owner_name, owner_type, vehicle_type, requires_booking, valid_until) "
                "VALUES (?,?,?,?,?,?,?)",
                SEED_VEHICLES,
            )
            conn.executemany(
                "INSERT INTO car_bookings (plate_number, purpose, valid_from, valid_to, status) VALUES (?,?,?,?,?)",
                SEED_BOOKINGS,
            )
        else:
            for u, n, r in SEED_USERS:
                conn.execute(
                    "INSERT OR IGNORE INTO users (username, full_name, role, password_hash) VALUES (?,?,?,?)",
                    (u, n, r, hash_password(SEED_PASSWORDS[u])),
                )

        for dev in SEED_DEVICES:
            exists = conn.execute("SELECT 1 FROM gate_devices WHERE code = ?", (dev[0],)).fetchone()
            if not exists:
                conn.execute(
                    "INSERT INTO gate_devices "
                    "(code, name, lane_id, direction, cctv_role, source_type, rtsp_url, "
                    "sub_rtsp_url, webcam_device_id, roi_json, priority, assist_source_code, "
                    "object_detection_enabled, is_active) "
                    "VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    dev,
                )

        if conn.execute("SELECT COUNT(*) FROM vehicle_bookings").fetchone()[0] == 0:
            conn.executemany(
                "INSERT INTO vehicle_bookings "
                "(plate_number, visit_category, driver_or_guest_name, company_or_vendor, "
                "visit_purpose_or_host, bc_doc_type, bc_doc_number, valid_from, valid_until, status, created_by) "
                "VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                SEED_VEHICLE_BOOKINGS,
            )

        for username, password in SEED_PASSWORDS.items():
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE username = ? AND password_hash IS NULL",
                (hash_password(password), username),
            )
        for key, value in config.DEFAULTS.items():
            conn.execute("INSERT OR IGNORE INTO system_settings (key, value) VALUES (?,?)", (key, str(value)))
        conn.execute(
            "INSERT OR IGNORE INTO system_settings (key, value) VALUES ('yolo_variant', ?)",
            (os.getenv("SGS_YOLO_VARIANT", "yolo11n").strip() or "yolo11n",),
        )
