"""Separate, append-only SQLite for the USR-DR164-only application.

The old project's monitoring.db and esp32_real_readings are never opened.
"""
from __future__ import annotations
import json
from contextlib import closing, contextmanager
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

SIGNATURE = "GPRO_USR_DR164_STANDALONE_V1"
ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DB = ROOT / "data" / "usr_dr164.sqlite3"


def db_path() -> Path:
    dest = Path(os.environ.get("GPRO_USR_DB", str(DEFAULT_DB))).expanduser().resolve()
    if dest.name.lower() in {"monitoring.db", "esp32_test.db"}:
        raise RuntimeError("DILARANG: database legacy tidak boleh digunakan pada aplikasi baru")
    return dest


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="microseconds")


def _check_existing(path: Path):
    if not path.exists():
        return False
    if not path.is_file():
        raise RuntimeError("Path database bukan berkas")
    # Forbid accidental writes to any SQLite DB not created by this app.
    try:
        with closing(sqlite3.connect(path.as_uri() + "?mode=ro", uri=True)) as con:
            row = con.execute("SELECT value FROM app_meta WHERE key='signature'").fetchone()
            if row is None or row[0] != SIGNATURE:
                raise RuntimeError("Database bukan milik aplikasi USR-DR164; ditolak agar histori aman")
    except sqlite3.DatabaseError as exc:
        raise RuntimeError("Database sudah ada tetapi bukan format GPro USR-DR164") from exc
    return True


def initialize():
    path = db_path()
    exists = _check_existing(path)
    if not exists:
        path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=15)) as con:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA journal_mode=WAL")
        con.executescript("""
        CREATE TABLE IF NOT EXISTS app_meta (key TEXT PRIMARY KEY, value TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS gateways (
            id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE,
            host TEXT NOT NULL, port INTEGER NOT NULL CHECK(port BETWEEN 1 AND 65535),
            enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
            created_utc TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS meters (
            id INTEGER PRIMARY KEY, gateway_id INTEGER NOT NULL REFERENCES gateways(id),
            slave INTEGER NOT NULL CHECK(slave BETWEEN 1 AND 247),
            tenant TEXT NOT NULL, location TEXT NOT NULL DEFAULT '',
            model TEXT NOT NULL CHECK(model IN ('ADL200','ADL400','ADL400-D')),
            tariff_rp REAL CHECK(tariff_rp >= 0),
            active INTEGER NOT NULL DEFAULT 1 CHECK(active IN (0,1)),
            verified_at TEXT, verified_lcd_kwh REAL, verified_probe_kwh REAL,
            created_utc TEXT NOT NULL,
            UNIQUE(gateway_id, slave)
        );
        CREATE TABLE IF NOT EXISTS readings (
            id INTEGER PRIMARY KEY,
            meter_id INTEGER NOT NULL REFERENCES meters(id),
            ts_utc TEXT NOT NULL, kwh REAL NOT NULL CHECK(kwh>=0),
            v_a REAL, v_b REAL, v_c REAL,
            i_a REAL, i_b REAL, i_c REAL, kw REAL, pf REAL,
            reading_level TEXT NOT NULL CHECK(reading_level IN ('energy','full')),
            raw_evidence TEXT NOT NULL,
            source TEXT NOT NULL DEFAULT 'USR-DR164',
            UNIQUE(meter_id,ts_utc)
        );
        CREATE INDEX IF NOT EXISTS idx_meter_ts ON readings(meter_id,ts_utc);
        CREATE TABLE IF NOT EXISTS poll_events (
            id INTEGER PRIMARY KEY, meter_id INTEGER NOT NULL REFERENCES meters(id),
            ts_utc TEXT NOT NULL, ok INTEGER NOT NULL CHECK(ok IN (0,1)),
            message TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_poll_events ON poll_events(meter_id, ts_utc);
        CREATE TRIGGER IF NOT EXISTS readings_no_update BEFORE UPDATE ON readings
            BEGIN SELECT RAISE(ABORT, 'Readings are append-only'); END;
        CREATE TRIGGER IF NOT EXISTS readings_no_delete BEFORE DELETE ON readings
            BEGIN SELECT RAISE(ABORT, 'Readings cannot be deleted'); END;
        """)
        if not exists:
            con.execute("INSERT INTO app_meta(key,value) VALUES ('signature',?)", (SIGNATURE,))
        con.commit()
    return path


@contextmanager
def connect():
    path = db_path()
    if not _check_existing(path):
        raise RuntimeError("Database belum dibuat. Jalankan: python -m gpro_dr164 init")
    with closing(sqlite3.connect(path, timeout=15)) as con:
        con.execute("PRAGMA foreign_keys=ON")
        con.execute("PRAGMA busy_timeout=15000")
        con.row_factory = sqlite3.Row
        with con:
            yield con


def add_gateway(name: str, host: str, port: int):
    if not (name.strip() and host.strip()):
        raise ValueError("Nama dan IP gateway wajib diisi")
    if not 1 <= int(port) <= 65535:
        raise ValueError("Port gateway tidak valid")
    with connect() as con:
        con.execute("INSERT INTO gateways(name,host,port,created_utc) VALUES (?,?,?,?)",
                    (name.strip(), host.strip(), int(port), _utcnow()))


def update_gateway(name: str, host: str, port: int):
    """Update Wi-Fi IP/port in place; meter IDs and all history stay unchanged."""
    if not name.strip() or not host.strip() or not 1 <= int(port) <= 65535:
        raise ValueError("Nama, IP, atau port gateway tidak valid")
    with connect() as con:
        cursor = con.execute("UPDATE gateways SET host=?,port=? WHERE name=?",
                             (host.strip(), int(port), name.strip()))
        if cursor.rowcount != 1:
            raise ValueError("Gateway belum terdaftar")


def gateways():
    with connect() as con:
        return [dict(x) for x in con.execute("SELECT * FROM gateways ORDER BY name")]


def add_meter(gateway_name: str, slave: int, tenant: str, location: str, model: str, tariff_rp=None):
    from .registers import PROFILES
    if model not in PROFILES or not 1 <= int(slave) <= 247:
        raise ValueError("Model/slave tidak valid")
    if not tenant.strip():
        raise ValueError("Nama tenant wajib diisi")
    if tariff_rp is not None and float(tariff_rp) < 0:
        raise ValueError("Tarif tidak valid")
    with connect() as con:
        gateway = con.execute("SELECT id FROM gateways WHERE name=?", (gateway_name,)).fetchone()
        if not gateway:
            raise ValueError("Gateway belum terdaftar")
        con.execute("""INSERT INTO meters
            (gateway_id,slave,tenant,location,model,tariff_rp,created_utc)
            VALUES(?,?,?,?,?,?,?)""",
            (gateway["id"], int(slave), tenant.strip(), location.strip(), model,
             float(tariff_rp) if tariff_rp is not None else None, _utcnow()))


def meters(active_only=False):
    suffix = "WHERE m.active=1 AND g.enabled=1" if active_only else ""
    with connect() as con:
        return [dict(x) for x in con.execute(f"""
            SELECT m.*,g.name AS gateway_name,g.host,g.port
            FROM meters m JOIN gateways g ON g.id=m.gateway_id
            {suffix} ORDER BY g.name,m.slave""")]


def get_meter(gateway_name: str, slave: int):
    with connect() as con:
        row = con.execute("""SELECT m.*,g.name AS gateway_name,g.host,g.port
            FROM meters m JOIN gateways g ON g.id=m.gateway_id
            WHERE g.name=? AND m.slave=?""", (gateway_name, int(slave))).fetchone()
        if not row:
            raise ValueError("Meter belum terdaftar pada gateway tersebut")
        return dict(row)


def confirm_verification(meter_id: int, lcd_kwh: float, measured_kwh: float):
    with connect() as con:
        con.execute("""UPDATE meters SET verified_at=?,verified_lcd_kwh=?,verified_probe_kwh=?
            WHERE id=? AND verified_at IS NULL""", (_utcnow(), lcd_kwh, measured_kwh, meter_id))
        if con.total_changes != 1:
            raise RuntimeError("Meter sudah diverifikasi atau ID tidak ditemukan")


def latest_reading(meter_id: int):
    with connect() as con:
        row = con.execute("SELECT * FROM readings WHERE meter_id=? ORDER BY ts_utc DESC LIMIT 1",
                          (meter_id,)).fetchone()
        return dict(row) if row else None


def add_reading(meter_id: int, result: dict, evidence: dict, level: str):
    from .registers import validate_reading
    validate_reading(result)
    with connect() as con:
        meter = con.execute("SELECT verified_at,active FROM meters WHERE id=?", (meter_id,)).fetchone()
        if not meter or not meter["active"] or meter["verified_at"] is None:
            raise RuntimeError("Pembacaan tidak tersimpan: meter belum aktif/terverifikasi")
        last = con.execute("SELECT kwh FROM readings WHERE meter_id=? ORDER BY ts_utc DESC LIMIT 1",
                           (meter_id,)).fetchone()
        if last and float(result["kwh"]) < float(last["kwh"]):
            raise RuntimeError("kWh turun dibanding histori; penggantian/reset meter perlu audit")
        col = ("meter_id","ts_utc","kwh","v_a","v_b","v_c","i_a","i_b","i_c", "kw","pf",
               "reading_level","raw_evidence")
        values = (meter_id,_utcnow(),*(result.get(x) for x in col[2:11]),level,
                  json.dumps(evidence, separators=(",",":")))
        con.execute(f"INSERT INTO readings ({','.join(col)}) VALUES ({','.join('?' for _ in col)})",
                    values)


def log_poll(meter_id: int, ok: bool, message: str):
    with connect() as con:
        con.execute("INSERT INTO poll_events (meter_id,ts_utc,ok,message) VALUES (?,?,?,?)",
                    (meter_id,_utcnow(),int(ok),str(message)[:700]))


def list_readings(meter_id: int | None = None, limit: int = 1000):
    with connect() as con:
        if meter_id is None:
            q = """SELECT r.*,m.tenant,g.name AS gateway_name,m.slave,m.tariff_rp
                FROM readings r JOIN meters m ON r.meter_id=m.id
                JOIN gateways g ON g.id=m.gateway_id
                ORDER BY r.ts_utc DESC LIMIT ?"""
            return [dict(r) for r in con.execute(q, (limit,))]
        q = "SELECT * FROM readings WHERE meter_id=? ORDER BY ts_utc DESC LIMIT ?"
        return [dict(r) for r in con.execute(q, (meter_id,limit))]


def latest_events():
    with connect() as con:
        return [dict(r) for r in con.execute("""SELECT e.* FROM poll_events e
          WHERE e.id=(SELECT MAX(e2.id) FROM poll_events e2 WHERE e2.meter_id=e.meter_id)""")]


def backup():
    source = db_path()
    if not _check_existing(source):
        raise RuntimeError("Database belum ada")
    folder = source.parent / "backups"
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / ("usr_dr164_" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S_%fZ") + ".sqlite3")
    with closing(sqlite3.connect(source)) as src, closing(sqlite3.connect(target)) as dst:
        src.backup(dst)
    _check_existing(target)
    return target
