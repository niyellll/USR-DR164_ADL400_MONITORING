"""Verified REAL readings only; no simulators, no ESP32 dependency."""
from __future__ import annotations
from collections import defaultdict
from contextlib import contextmanager
from pathlib import Path
from . import storage
from .protocol import ModbusTCP
from .registers import read_profile


@contextmanager
def exclusive_collector():
    """Cross-platform process lock; prevents two collectors writing for one DB."""
    path = storage.db_path().parent / "usr_dr164_collector.lock"
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a+b") as stream:
        stream.seek(0)
        if not stream.read(1):
            stream.seek(0)
            stream.write(b"0")
            stream.flush()
        stream.seek(0)
        import os
        if os.name == "nt":
            import msvcrt
            try:
                msvcrt.locking(stream.fileno(), msvcrt.LK_NBLCK, 1)
            except OSError as exc:
                raise RuntimeError("Kolektor lain sedang berjalan; hentikan proses lama") from exc
            try:
                yield
            finally:
                stream.seek(0)
                msvcrt.locking(stream.fileno(), msvcrt.LK_UNLCK, 1)
        else:
            import fcntl
            try:
                fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                raise RuntimeError("Kolektor lain sedang berjalan; hentikan proses lama") from exc
            try:
                yield
            finally:
                fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def poll_once(level="energy"):
    active = storage.meters(active_only=True)
    by_gateway = defaultdict(list)
    for meter in active:
        by_gateway[meter["gateway_id"]].append(meter)
    success = fail = skipped = 0
    for _, group in by_gateway.items():
        enabled = [m for m in group if m["verified_at"] is not None]
        for m in group:
            if m["verified_at"] is None:
                skipped += 1
                print(f"[SKIP] {m['tenant']} slave={m['slave']} belum terverifikasi LCD")
        if not enabled:
            continue
        try:
            with ModbusTCP(group[0]["host"], group[0]["port"], timeout=4.0) as client:
                for m in enabled:
                    try:
                        result, evidence = read_profile(client, m["slave"], m["model"], level)
                        storage.add_reading(m["id"], result, evidence, level)
                        storage.log_poll(m["id"], True, "REAL tersimpan")
                        success += 1
                        print(f"[REAL] {m['tenant']} slave={m['slave']} kWh={result['kwh']}", flush=True)
                    except Exception as exc:
                        fail += 1
                        storage.log_poll(m["id"], False, str(exc))
                        print(f"[ERROR] {m['tenant']} slave={m['slave']}: {exc}", flush=True)
        except Exception as exc:
            for m in enabled:
                fail += 1
                storage.log_poll(m["id"], False, f"Gateway {group[0]['gateway_name']}: {exc}")
                print(f"[OFFLINE] {m['tenant']} gateway={group[0]['gateway_name']}: {exc}", flush=True)
    return success, fail, skipped
