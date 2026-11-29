"""PowerShell-friendly command line setup and safe staged commissioning."""
from __future__ import annotations
import argparse
import json
import math
import socket
import sys
import time

from . import storage
from .collector import exclusive_collector, poll_once
from .protocol import ModbusTCP
from .registers import PROFILES, read_profile


def probe(host: str, port: int, slave: int, model: str, level="energy"):
    with ModbusTCP(host, port, timeout=4.0) as client:
        data, evidence = read_profile(client, slave, model, level=level)
    return {"gateway": "USR-DR164", "device": model, "slave": slave,
            "mode": "READ_ONLY_NO_DB", "metrics": data, "raw_registers": evidence,
            "saved": False}


def make_parser():
    p = argparse.ArgumentParser(description="GPro USR-DR164 Monitoring (khusus Wi-Fi gateway)")
    sub = p.add_subparsers(dest="command", required=True)
    sub.add_parser("init", help="Buat DB baru terisolasi; tidak membuka monitoring.db lama")
    add = sub.add_parser("add-gateway", help="Daftarkan gateway baru")
    add.add_argument("--name", required=True)
    add.add_argument("--host", required=True)
    add.add_argument("--port", type=int, required=True)
    update = sub.add_parser("update-gateway", help="Ubah IP/port tanpa kehilangan histori tenant")
    update.add_argument("--name", required=True)
    update.add_argument("--host", required=True)
    update.add_argument("--port", type=int, required=True)
    meter = sub.add_parser("add-meter", help="Daftarkan meter (awal belum diverifikasi)")
    meter.add_argument("--gateway", required=True)
    meter.add_argument("--slave", type=int, required=True)
    meter.add_argument("--tenant", required=True)
    meter.add_argument("--location", default="")
    meter.add_argument("--model", choices=PROFILES, default="ADL400")
    meter.add_argument("--tariff", type=float, default=None, help="Rp/kWh; opsional, hanya estimasi")
    test = sub.add_parser("probe", help="Baca register langsung tanpa database")
    test.add_argument("--host", required=True)
    test.add_argument("--port", type=int, required=True)
    test.add_argument("--slave", type=int, default=39)
    test.add_argument("--model", choices=PROFILES, default="ADL400")
    test.add_argument("--level", choices=("energy", "full"), default="energy")
    verify = sub.add_parser("verify", help="Cocokkan pembacaan dengan kWh LCD sebelum menyimpan REAL")
    verify.add_argument("--gateway", required=True)
    verify.add_argument("--slave", type=int, required=True)
    verify.add_argument("--lcd-kwh", type=float, required=True)
    verify.add_argument("--tolerance", type=float, default=0.10)
    for cmd in ("poll-once", "poll-loop"):
        c = sub.add_parser(cmd, help="Poll meter terverifikasi dan simpan REAL")
        c.add_argument("--level", choices=("energy", "full"), default="energy")
        if cmd == "poll-loop":
            c.add_argument("--interval", type=int, default=60, help="Detik; minimal 15")
    sub.add_parser("list", help="Tampilkan daftar gateway & meter")
    sub.add_parser("backup", help="Online backup database baru secara konsisten")
    return p


def main(argv=None):
    parser = make_parser()
    a = parser.parse_args(argv)
    try:
        if a.command == "probe":
            print(json.dumps(probe(a.host, a.port, a.slave, a.model, a.level), indent=2))
            print("[READ-ONLY] Tidak ada SQLite atau data historis yang disentuh")
            return 0
        if a.command == "init":
            print("Database USR-DR164:", storage.initialize())
            return 0
        if a.command == "add-gateway":
            storage.add_gateway(a.name, a.host, a.port)
            print("[OK] Gateway didaftarkan:", a.name)
            return 0
        if a.command == "update-gateway":
            storage.update_gateway(a.name, a.host, a.port)
            print("[OK] Alamat gateway diperbarui tanpa mengubah meter/histori")
            return 0
        if a.command == "add-meter":
            storage.add_meter(a.gateway, a.slave, a.tenant, a.location, a.model, a.tariff)
            print("[OK] Meter didaftarkan sebagai BELUM TERVERIFIKASI")
            return 0
        if a.command == "verify":
            if not math.isfinite(a.lcd_kwh) or a.lcd_kwh < 0 or not 0 <= a.tolerance <= 5:
                parser.error("LCD kWh/tolerance tidak valid")
            m = storage.get_meter(a.gateway, a.slave)
            if m["verified_at"] is not None:
                raise ValueError("Meter sudah diverifikasi; tidak bisa ditandai ulang tanpa audit")
            data = probe(m["host"], m["port"], m["slave"], m["model"])
            actual = data["metrics"]["kwh"]
            diff = abs(actual - a.lcd_kwh)
            if diff > a.tolerance:
                raise ValueError(f"LCD={a.lcd_kwh}, Modbus={actual}, beda={diff:.4f} kWh; tidak diterima")
            storage.confirm_verification(m["id"], a.lcd_kwh, actual)
            print(f"[VERIFIED] {m['tenant']} slave={m['slave']}: Modbus={actual}; LCD={a.lcd_kwh}")
            print("Validasi ini tidak otomatis membuktikan CT/PT dan skala billing benar.")
            return 0
        if a.command == "list":
            print(json.dumps({"gateways": storage.gateways(), "meters": storage.meters()}, indent=2))
            return 0
        if a.command == "backup":
            print("[BACKUP]", storage.backup())
            return 0
        if a.command in ("poll-once", "poll-loop"):
            if a.command == "poll-loop" and a.interval < 15:
                parser.error("Interval polling minimal 15 detik")
            with exclusive_collector():
                while True:
                    ok, failed, skipped = poll_once(a.level)
                    print(f"[SUMMARY] REAL={ok} FAILED={failed} SKIPPED_UNVERIFIED={skipped}", flush=True)
                    if a.command == "poll-once":
                        return 2 if failed else 0
                    time.sleep(a.interval)
    except (ValueError, RuntimeError, OSError, socket.error) as exc:
        print(f"[BLOCKED] {exc}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        print("\n[STOP] Kolektor dihentikan")
        return 130
    return 0


if __name__ == "__main__":
    sys.exit(main())
