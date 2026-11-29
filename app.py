"""Streamlit dashboard dedicated to USR-DR164; never opens the old monitoring.db."""
from __future__ import annotations
from datetime import datetime, timedelta, timezone

import pandas as pd
import streamlit as st

from gpro_dr164 import storage
from gpro_dr164.protocol import ModbusTCP
from gpro_dr164.registers import PROFILES, read_profile
from ui_theme import apply_theme, render_header, render_sidebar_brand

st.set_page_config(page_title="USR-DR164 | Monitoring Energi", page_icon="⚡", layout="wide", initial_sidebar_state="expanded")
apply_theme()

try:
    storage.initialize()  # Creates ONLY data/usr_dr164.sqlite3, with an ownership signature.
except Exception as exc:
    st.error(f"Database ditolak untuk melindungi histori: {exc}")
    st.stop()


def fmt_rp(v):
    return "Rp " + f"{v:,.0f}".replace(",", ".")


def state_of(m, last, events):
    if m["verified_at"] is None:
        return "Belum diverifikasi"
    ev = events.get(m["id"])
    if not last:
        return "Belum ada data"
    dt = datetime.fromisoformat(last["ts_utc"])
    if (datetime.now(timezone.utc) - dt).total_seconds() > 180:
        return "Offline / tidak ada data baru"
    if ev and not ev["ok"]:
        return "Gangguan komunikasi"
    return "Online"


def with_wib(df):
    if not df.empty:
        df = df.copy()
        df["Waktu WIB"] = pd.to_datetime(df["ts_utc"], utc=True).dt.tz_convert("Asia/Jakarta")
    return df


def consumption(rows, period_start):
    """Only measured change within the period; does NOT reconstruct missing boundary."""
    selected = [r for r in rows if datetime.fromisoformat(r["ts_utc"]) >= period_start]
    selected.sort(key=lambda r: r["ts_utc"])
    if len(selected) < 2:
        return None
    diff = float(selected[-1]["kwh"]) - float(selected[0]["kwh"])
    return diff if diff >= 0 else None


def preview(host, port, slave, model, level="energy"):
    with ModbusTCP(host, int(port), timeout=4) as client:
        return read_profile(client, int(slave), model, level)

render_header()
render_sidebar_brand()
page = st.sidebar.radio(
    "Navigasi",
    ["Ringkasan", "Riwayat & Grafik", "Gateway & Tenant", "Commissioning", "Panduan Operasional"],
)
st.sidebar.divider()
st.sidebar.caption("SUMBER DATA · USR-DR164")
with st.sidebar.expander("Lokasi database", expanded=False):
    st.code(str(storage.db_path()), language="text")
st.sidebar.warning(
    "Estimasi biaya belum dapat digunakan sebagai tagihan resmi sebelum verifikasi meter dan tarif."
)

meters = storage.meters()
all_readings = storage.list_readings(limit=50000)
per_meter = {}
for r in all_readings:
    per_meter.setdefault(r["meter_id"], []).append(r)
last_map = {key: sorted(val, key=lambda x: x["ts_utc"])[-1] for key, val in per_meter.items()}
events = {e["meter_id"]: e for e in storage.latest_events()}

if page == "Ringkasan":
    st.subheader("Ringkasan Sistem")
    st.markdown('<p class="section-intro">Pantau status gateway, tenant, dan pembacaan energi terbaru dalam satu tampilan.</p>', unsafe_allow_html=True)
    active = [m for m in meters if m["active"]]
    verified = [m for m in active if m["verified_at"]]
    online = [m for m in active if state_of(m, last_map.get(m["id"]), events) == "Online"]
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Tenant / Meter", len(meters))
    c2.metric("Aktif", len(active))
    c3.metric("Terverifikasi", len(verified))
    c4.metric("Online", len(online))
    if not meters:
        st.info("Database baru masih kosong. Buka 'Gateway & Tenant' untuk mendaftarkan gateway dan meter. Tidak ada data simulasi yang disisipkan.")
    else:
        display = []
        wib_now = datetime.now(timezone(timedelta(hours=7)))
        start_wib = wib_now.replace(hour=0, minute=0, second=0, microsecond=0).astimezone(timezone.utc)
        for m in meters:
            last = last_map.get(m["id"])
            delta = consumption(per_meter.get(m["id"], []), start_wib)
            display.append({"Tenant": m["tenant"], "Lokasi": m["location"],
                            "Gateway": m["gateway_name"], "Slave": m["slave"],
                            "Model": m["model"], "Koneksi": state_of(m, last, events),
                            "kWh terakhir": last["kwh"] if last else None,
                            "Terukur hari ini (kWh)": round(delta, 3) if delta is not None else None,
                            "Perkiraan biaya sejak bacaan pertama hari ini":
                            fmt_rp(delta * m["tariff_rp"]) if delta is not None and m["tariff_rp"] is not None else "—"})
        st.dataframe(pd.DataFrame(display), width="stretch", hide_index=True)
        st.caption("Konsumsi harian dihitung hanya dari selisih bacaan pertama dan terakhir hari ini (WIB). Tanpa bacaan di awal hari, angka bukan total penggunaan penuh satu hari.")

elif page == "Gateway & Tenant":
    st.subheader("Gateway & Tenant")
    st.markdown('<p class="section-intro">Kelola perangkat RS485 Wi-Fi dan identitas meter. Perubahan IP gateway tidak menghapus histori.</p>', unsafe_allow_html=True)
    col_gw, col_meter = st.columns(2)
    with col_gw:
        with st.form("add_gateway"):
            st.markdown("**Tambahkan USR-DR164**")
            name = st.text_input("Nama gateway", placeholder="Panel Lt 1")
            host = st.text_input("IP gateway Wi-Fi", placeholder="192.168.1.80")
            port = st.number_input("TCP Server Socket A", min_value=1, max_value=65535, value=8899)
            if st.form_submit_button("Simpan gateway"):
                try:
                    storage.add_gateway(name, host, int(port))
                    st.success("Gateway berhasil didaftarkan")
                    st.rerun()
                except Exception as exc:
                    st.error(str(exc))
    with col_meter:
        gateways = storage.gateways()
        if not gateways:
            st.info("Daftarkan gateway sebelum menambah meter.")
        else:
            with st.form("add_meter"):
                st.markdown("**Tambahkan Acrel / Tenant**")
                g_name = st.selectbox("Gateway", [g["name"] for g in gateways])
                slave = st.number_input("Modbus Slave ID", 1, 247, 39)
                tenant = st.text_input("Nama tenant", placeholder="Tenant 01")
                location = st.text_input("Lokasi", placeholder="Lantai 1")
                model = st.selectbox("Model meter", list(PROFILES), index=1)
                with_tariff = st.checkbox("Isi tarif perkiraan (opsional)")
                tariff = st.number_input("Rp/kWh perkiraan", min_value=0.0, value=1444.70, step=50.0, disabled=not with_tariff)
                if st.form_submit_button("Simpan meter (belum terverifikasi)"):
                    try:
                        storage.add_meter(g_name, int(slave), tenant, location, model, tariff if with_tariff else None)
                        st.success("Meter ditambahkan. Verifikasi LCD sebelum kolektor aktif.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
    st.divider()
    existing_gateways = storage.gateways()
    if existing_gateways:
        with st.expander("Ubah IP/port gateway ketika hotspot/router berganti"):
            with st.form("update_gateway"):
                gname = st.selectbox("Gateway yang diperbarui", [g["name"] for g in existing_gateways])
                existing = next(g for g in existing_gateways if g["name"] == gname)
                newhost = st.text_input("IP Wi-Fi baru", value=existing["host"])
                newport = st.number_input("Port TCP Server baru", min_value=1, max_value=65535, value=int(existing["port"]), key="newport")
                if st.form_submit_button("Simpan IP/Port baru (histori tetap)"):
                    try:
                        storage.update_gateway(gname, newhost, int(newport))
                        st.success("Alamat diperbarui. Nomor meter dan bacaan historis tidak berubah.")
                        st.rerun()
                    except Exception as exc:
                        st.error(str(exc))
    st.divider()
    st.markdown("**Inventaris terdaftar**")
    if meters:
        st.dataframe(pd.DataFrame([{k: m[k] for k in ("tenant", "gateway_name", "host", "port", "slave", "model", "location", "verified_at", "tariff_rp")} for m in meters]), width="stretch", hide_index=True)
    else:
        st.caption("Belum ada meter yang terdaftar.")

elif page == "Commissioning":
    st.subheader("Commissioning Meter")
    st.markdown('<p class="section-intro">Verifikasi pembacaan kWh terhadap layar meter sebelum mengaktifkan kolektor.</p>', unsafe_allow_html=True)
    st.warning("Probe tidak menyimpan pembacaan ke SQLite. Nilai harus dibandingkan dengan LCD meter fisik sebelum ditandai terverifikasi.")
    if not meters:
        st.info("Tambahkan gateway dan meter terlebih dahulu.")
    else:
        choices = {f"{m['gateway_name']} / {m['tenant']} / Slave {m['slave']}": m for m in meters}
        selection = st.selectbox("Meter yang diuji", list(choices))
        m = choices[selection]
        st.code(f"{m['host']}:{m['port']}  ·  Slave {m['slave']}  ·  {m['model']}")
        level = st.radio("Jenis pembacaan", ["energy", "full"], horizontal=True, format_func=lambda x: "kWh saja" if x == "energy" else "Semua register")
        if st.button("Baca register dari USR-DR164", type="primary"):
            try:
                data, evidence = preview(m["host"], m["port"], m["slave"], m["model"], level)
                st.session_state["probe_result"] = {"meter_id": m["id"], "data": data, "evidence": evidence}
            except Exception as exc:
                st.session_state.pop("probe_result", None)
                st.error(f"Gateway/meter belum merespons valid: {exc}")
        result = st.session_state.get("probe_result")
        if result and result["meter_id"] == m["id"]:
            st.success("Respons valid menurut protokol. Belum otomatis membuktikan register dan skala benar.")
            st.json({"kwh": result["data"]["kwh"], "fields": result["data"], "raw_registers": result["evidence"]})
        if m["verified_at"]:
            st.success("Meter telah diverifikasi secara manual terhadap LCD.")
        else:
            st.markdown("**Aktivasi meter berdasarkan pembandingan LCD**")
            st.caption("Ketik kWh yang terlihat di layar meter. Aplikasi akan membaca ulang kWh secara langsung, membandingkan selisih ≤0,10 kWh, lalu menyimpan tanda verifikasi. Tidak menyimpan bacaan historis.")
            lcd = st.number_input("kWh pada LCD meter", min_value=0.0, format="%.2f")
            confirm = st.checkbox("Saya telah memeriksa nilai LCD pada meter fisik yang sama dan memastikan model/rasio CT/PT sesuai")
            if st.button("Verifikasi & izinkan kolektor", disabled=not confirm):
                try:
                    data, _ = preview(m["host"], m["port"], m["slave"], m["model"])
                    actual = data["kwh"]
                    if abs(actual - lcd) > 0.10:
                        st.error(f"DITOLAK: Modbus {actual} kWh berbeda dengan LCD {lcd} kWh")
                    else:
                        storage.confirm_verification(m["id"], lcd, actual)
                        st.success(f"Meter terverifikasi: {actual} kWh. Kolektor sekarang boleh membaca dan menyimpan.")
                        st.rerun()
                except Exception as exc:
                    st.error(f"Gagal verifikasi: {exc}")

elif page == "Riwayat & Grafik":
    st.subheader("Riwayat & Grafik")
    st.markdown('<p class="section-intro">Data tersimpan hanya berasal dari meter yang sudah diverifikasi.</p>', unsafe_allow_html=True)
    if not meters:
        st.info("Belum ada meter.")
    else:
        label_map = {f"{m['gateway_name']} · {m['tenant']} · ID {m['slave']}": m for m in meters}
        chosen = st.selectbox("Pilih tenant", list(label_map))
        m = label_map[chosen]
        readings = list(reversed(per_meter.get(m["id"], [])))
        if not readings:
            st.info("Belum ada pembacaan REAL. Jalankan kolektor setelah verifikasi meter.")
        else:
            df = with_wib(pd.DataFrame(readings))
            st.metric("kWh paling baru", f"{df.iloc[-1]['kwh']:,.2f}")
            plot = df.set_index("Waktu WIB")[["kwh"]]
            st.line_chart(plot, width="stretch")
            now_wib = datetime.now(timezone(timedelta(hours=7)))
            starts = {"Hari ini": now_wib.replace(hour=0, minute=0, second=0, microsecond=0),
                      "Bulan ini": now_wib.replace(day=1, hour=0, minute=0, second=0, microsecond=0)}
            for label, start in starts.items():
                delta = consumption(readings, start.astimezone(timezone.utc))
                cost = fmt_rp(delta * m["tariff_rp"]) if delta is not None and m["tariff_rp"] is not None else "—"
                st.write(f"**{label}:** konsumsi tercatat = {f'{delta:.3f} kWh' if delta is not None else 'data belum cukup'}; estimasi biaya = {cost}")
            st.caption("Tidak ada backfill atau interpolasi bacaan yang hilang. Total periode penuh tidak dapat dijamin bila bacaan awal periode tidak tersedia.")
            columns = ["Waktu WIB", "kwh", "kw", "v_a", "v_b", "v_c", "i_a", "i_b", "i_c", "pf", "reading_level"]
            st.dataframe(df[columns].sort_values("Waktu WIB", ascending=False), width="stretch", hide_index=True)
            st.download_button("Unduh CSV hasil asli", df[columns].to_csv(index=False).encode("utf-8-sig"), file_name=f"USR_DR164_meter_{m['id']}.csv", mime="text/csv")

else:
    st.subheader("Panduan Operasional")
    st.markdown('<p class="section-intro">Urutan konfigurasi dan pengujian gateway USR-DR164.</p>', unsafe_allow_html=True)
    st.markdown("""**1. Atur gateway fisik:** Wi-Fi STA, **Socket A TCP Server**, `ModBUS Enabled = Protocol Conversion`, serial `9600 / 8N1` dan ID meter `39`. IP dan port harus sesuai konfigurasi sebenarnya. Tidak perlu ESP32 atau MAX485.

**2. Daftarkan gateway dan meter** melalui tab *Gateway & Tenant*.

**3. Buka tab Commissioning** untuk membaca kWh tanpa menyimpan, lalu bandingkan dengan angka pada LCD meter yang sama. Jika sudah cocok, tandai verifikasi.

**4. Simpan backup database baru** dan mulai kolektor di PowerShell kedua:""")
    st.code("python -m gpro_dr164 backup\npython -m gpro_dr164 poll-once\npython -m gpro_dr164 poll-loop --interval 60", language="powershell")
    st.info("Kolektor hanya menyimpan pembacaan meter yang sudah terverifikasi. Untuk menghentikan polling: Ctrl+C.")
    st.markdown("**Keselamatan:** teknisi listrik memeriksa wiring terminal RS485, catu DC, isolasi, grounding dan proteksi surge. Jangan hubungkan terminal netral/fasa listrik ke port RS485. Modbus TCP tidak boleh diekspos ke internet publik.")
    st.markdown("**Penagihan:** jangan gunakan angka estimasi sebelum register map, CT/PT, identitas tenant dan kontinuitas energi disahkan. Semua histori SQLite baru bersifat append-only.")
    st.caption("Panduan lebih lengkap terdapat di README.md dalam paket proyek.")
