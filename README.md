# GPro Wireless Energy Monitoring — USR-DR164 Edition

**Aplikasi BARU dan terpisah, dibuat dari nol khusus gateway Wi-Fi PUSR USR-DR164 dan kWh meter Acrel.**

Tidak membutuhkan **ESP32, MAX485 TTL, Arduino IDE, atau resistor pembagi tegangan**. Mendukung beberapa gateway dan beberapa meter dengan Slave ID berbeda per gateway.

**Status:** kode dan simulasi transport Modbus telah diuji secara offline; komunikasi dengan USR-DR164 fisik yang dipesan **belum diuji**. Untuk meter ADL400 Slave 39, peta register harus dibandingkan dengan manual dan LCD perangkat fisik sebelum dipakai untuk penagihan.

## Arsitektur

```
Acrel ADL200 / ADL400 / ADL400-D (Modbus RTU, terminal RS485)
                  │ kabel A/B pendek
                  ▼
            PUSR USR-DR164
              Wi-Fi STA
        Modbus TCP/RTU conversion
            Socket A TCP Server
                  │ Wi-Fi lokal
                  ▼
          Laptop Windows / mini PC
         Python Modbus TCP reader
                  │
                  ▼
       data/usr_dr164.sqlite3 (BARU)
                  │
                  ▼
       Dashboard Streamlit lokal
```

Peta perangkat: 1 gateway per kelompok RS485 yang berdekatan. Beberapa meter pada satu bus perlu alamat Modbus unik serta rancangan kabel, terminasi dan bias yang benar. Untuk meter tersebar berjauhan, gunakan gateway di dekat tiap kelompok tanpa menghubungkan bus RS485 antarlantai.

## Keamanan data

1. **Tidak ada kode yang menggunakan database lama `monitoring.db`.** Default: `data/usr_dr164.sqlite3` dalam folder baru. Jika berkas database lain diarahkan melalui variabel `GPRO_USR_DB`, kode **menolak** berkas yang tidak mempunyai identitas aplikasi USR-DR164. Nama `monitoring.db` dan `esp32_test.db` dilarang eksplisit.
2. Tabel `readings` bersifat **append-only** (SQL trigger memblokir UPDATE/DELETE). Menambahkan gateway atau meter tidak mengubah bacaan yang telah tersimpan.
3. Menjalankan **probe** tidak membuat/membaca SQLite. Hanya fungsi Modbus 03 yang diimplementasikan. Tidak ada perintah tulis ke register.
4. Kolektor **melewati meter belum diverifikasi** dan menolak bacaan kWh yang menurun (memerlukan audit reset/penggantian meter).
5. **Tidak ada data simulasi masuk database REAL.** Data di folder baru awalnya kosong.
6. Jangan membuat atau menyalin data historis lama ke proyek baru sebelum proses migrasi terpisah disetujui. Histori lama tetap ada di sistem asal.

## 1. Instalasi di Windows (PowerShell)

Ekstrak ZIP ke folder baru, misalnya `D:\GPro_USR_DR164\GPro_USR_DR164_Standalone`. **Jangan ekstrak menimpa folder monitoring lama.**

```powershell
cd 'D:\GPro_USR_DR164\GPro_USR_DR164_Standalone'
powershell -NoProfile -ExecutionPolicy Bypass -File .\SETUP_WINDOWS.ps1
```

Setup membuat `.venv`, memasang Streamlit + Pandas, menjalankan unit test, lalu membuat database USR-DR164 **kosong**. Memerlukan Python 3.10+ dan internet hanya ketika memasang dependency.

Jalankan dashboard:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\RUN_DASHBOARD.ps1
```

Lalu buka `http://127.0.0.1:8501`. Bila ada server Streamlit lain memakai 8501, hentikan server lama atau ubah port pada `RUN_DASHBOARD.ps1`.

## 2. Pemasangan gateway (teknisi)

**Daya harus diputus dan instalasi panel dikerjakan teknisi listrik kompeten**. Pin terminal menurut manual USR-DR164:

| USR-DR164 | Tujuan |
|---|---|
| 1 `DC+` | Positif adaptor DC sesuai label (manual: DC 5–36 V); 12 V DC opsi umum |
| 2 `DC−` | Negatif adaptor DC |
| 3 `RX/A` | Jalur komunikasi A meter ADL400 (terminal 21, konfirmasi label unit fisik) |
| 4 `TX/B` | Jalur komunikasi B meter ADL400 (terminal 22, konfirmasi label unit fisik) |
| 5 `GND` | Ground referensi sinyal sesuai rancangan teknisi; **BUKAN netral PLN** |

Jangan sambungkan terminal listrik `UA/UB/UC/UN` ke port RS485. Pastikan proteksi surge/ground loop dan isolasi galvanik karena tidak boleh diasumsikan tersedia hanya dari label industrial. Ganti kredensial default web gateway, gunakan Wi-Fi terlindung, dan **jangan port-forward TCP Server** ke internet.

Manual resmi: https://www.pusr.com/uploads/20260108/b3e69e40904adb82d6cb31cfbebbcc36.pdf

## 3. Konfigurasi USR-DR164 (web perangkat)

Unit baru menurut manual pabrikan biasanya memakai SSID `USR-DR164-xxxx` dan alamat konfigurasi `10.10.100.254` saat AP. **Periksa stiker dan manual unit yang diterima** (bisa berbeda menurut firmware), lalu segera ganti password awal.

| Pengaturan | Nilai awal untuk uji ADL400 Slave 39 |
|---|---|
| Wi-Fi Work Mode | STA ke hotspot/router yang sama dengan laptop; AP+STA bila dibutuhkan setup |
| Serial baud | **9600** |
| Serial data bits | **8** |
| Parity | **None** |
| Stop bits | **1** |
| `ModBUS Enabled` | **Protocol Conversion** (bukan OFF atau Multi Host Polling) |
| Socket | **Socket A** |
| Socket A Protocol | **TCP Server** |
| Socket A Port | **8899 hanya contoh**; pakai nilai yang benar-benar ditetapkan |
| Slave ID Acrel | **39**, di meter, bukan konfigurasi Wi-Fi |

Catat IP **STA/LAN** yang didapat dari router, misalnya `192.168.1.80` sebagai **contoh semata**. Jangan pakai `10.10.100.254` sebagai IP STA kecuali memang itu alamat LAN yang digunakan dalam jaringan uji.

## 4. Uji meter pertama — 100% READ-ONLY

Perintah berikut **tidak membuka SQLite**. Ganti IP/port sesuai perangkat:

```powershell
.\.venv\Scripts\python.exe -m gpro_dr164 probe --host 192.168.1.80 --port 8899 --slave 39 --model ADL400
```

Jika berhasil, keluaran berisi hasil register kWh `0x0000` (2 register), raw register dan status `saved: false`. Angka belum otomatis dianggap benar sampai cocok dengan LCD meter. Apabila gagal, pesan koneksi TCP / Slave ID / Modbus exception / respons terpotong membantu mengisolasi masalah.

Setelah pembacaan kWh benar, periksa metrik lain:

```powershell
.\.venv\Scripts\python.exe -m gpro_dr164 probe --host 192.168.1.80 --port 8899 --slave 39 --model ADL400 --level full
```

**Peta register dipakai sebagai kandidat dari pekerjaan ADL sebelumnya, bukan sertifikasi bahwa setiap firmware ADL400 Slave 39 sama**. Untuk ADL200 dan ADL400-D pilih model yang cocok. Pastikan CT/PT, skala tegangan, arus dan daya terhadap layar/manual meter yang sesungguhnya.

## 5. Daftarkan gateway dan meter

Lebih mudah lewat dashboard: tab **Gateway & Tenant**. Alternatif sepenuhnya PowerShell:

```powershell
.\.venv\Scripts\python.exe -m gpro_dr164 add-gateway --name "Panel-L1" --host 192.168.1.80 --port 8899
.\.venv\Scripts\python.exe -m gpro_dr164 add-meter --gateway "Panel-L1" --slave 39 --tenant "Tenant 01" --location "Lantai 1" --model ADL400
.\.venv\Scripts\python.exe -m gpro_dr164 list
```

Meter baru berada pada status **belum diverifikasi**. Kolektor tidak akan menyimpan data dari meter ini.

## 6. Verifikasi kWh terhadap LCD sebelum kolektor

Baca angka kWh fisik pada **meter Slave 39 yang sama**, lalu gunakan tab **Commissioning** di dashboard. Alternatif PowerShell, angka contoh *WAJIB diganti hasil LCD nyata*:

```powershell
.\.venv\Scripts\python.exe -m gpro_dr164 verify --gateway "Panel-L1" --slave 39 --lcd-kwh 123.45
```

Aplikasi membaca ulang Modbus dan menolak verifikasi bila selisih lebih dari 0,10 kWh. **Jangan menebak nilai LCD.** Nilai dalam dokumentasi contoh saja, bukan bacaan asli.

## 7. Backup, sekali polling, lalu polling otomatis

Jalankan dari folder proyek baru dan **hanya setelah verifikasi**:

```powershell
.\.venv\Scripts\python.exe -m gpro_dr164 backup
.\.venv\Scripts\python.exe -m gpro_dr164 poll-once --level energy
```

Bila bacaan masuk akal dan riwayat di dashboard terisi benar, buka PowerShell kedua:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\RUN_COLLECTOR.ps1
```

Kolektor baca kWh asli setiap **60 detik**, dan dapat dihentikan dengan `Ctrl+C`. Program memakai file lock agar **tidak ada dua kolektor yang merekam bersamaan**. Untuk menambah kolom tegangan, arus, kW, PF, ubah pada `RUN_COLLECTOR.ps1` opsi `--level energy` menjadi `--level full` hanya jika seluruh mapping register sudah diverifikasi.

Jika alamat Wi-Fi gateway berubah setelah restart/hotspot berganti, gunakan menu
**Gateway & Tenant → Ubah IP/port gateway**, atau:

```powershell
.\.venv\Scripts\python.exe -m gpro_dr164 update-gateway --name "Panel-L1" --host 192.168.1.81 --port 8899
```

Update IP ini tidak mengganti meter, tidak menghapus riwayat dan tidak mengubah hasil verifikasi.

**Dashboard tidak perlu dibuka terus** untuk collector, tetapi laptop/server yang menjalankan kolektor harus tetap hidup dan berada dalam jangkauan Wi-Fi gateway.

## 8. Dashboard

- **Ringkasan:** status online, tenant, koneksi gateway, kWh terbaru, konsumsi terukur hari ini.
- **Riwayat & Grafik:** grafik kWh kumulatif, daftar pembacaan nyata, ekspor CSV, perkiraan biaya jika tarif dimasukkan.
- **Gateway & Tenant:** daftar dan tambah gateway dan meter, model ADL200 / ADL400 / ADL400-D.
- **Commissioning:** baca register read-only dan verifikasi terhadap LCD.
- **Panduan Operasional:** instruksi singkat untuk teknisi/operator.

Tarif adalah **estimasi** dengan rumus `selisih kWh terukur × tarif Rp/kWh`; tidak termasuk PPJ, administrasi, TOU/WBP/LWBP, faktor CT/PT yang belum divalidasi, atau alokasi waktu yang tidak terukur. Jika bacaan awal periode tidak ada, angka hari/bulan **bukan konsumsi periode penuh**.

## 9. Tes otomatis & backup

```powershell
.\.venv\Scripts\python.exe -m unittest discover -s tests -v
.\.venv\Scripts\python.exe -m gpro_dr164 backup
```

Backup konsisten tersimpan di folder `data/backups/`. **Jangan hapus folder data** saat memperbarui perangkat lunak.

## Batasan yang masih terbuka

- Koneksi fisik USR-DR164 ke ADL400 Slave 39 belum bisa dibuktikan sampai alat tiba dan disetel benar.
- Tidak ada fitur remote cloud, multi-user authentication, atau billing komersial final di versi ini. Aplikasi Streamlit dibatasi `127.0.0.1` secara default dan hanya untuk laptop lokal; tidak aman diekspos langsung ke internet.
- Dukungan 100 tenant membutuhkan pengujian jumlah gateway, stabilitas Wi-Fi, beban polling, jaringan RS485 dan isolasi panel secara bertahap.
- Tidak ada migrasi histori sistem lama ke sistem baru; ini sengaja agar data historis tidak terkontaminasi.

## Pembaruan tampilan dashboard (November 2026)

- Judul **tab browser** adalah `USR-DR164 | Monitoring Energi`, tanpa GPro.
- Sidebar kini **gelap, berkontras tinggi**, dengan menu aktif yang jelas.
- Header ringkas **Monitoring Energi Tenant**, panel metrik senada, layout responsif.
- Folder `.streamlit/config.toml` menyetel tema dark konsisten.
- Repository GitHub disusun ulang dengan folder `gpro_dr164/` dan `tests/`;
  ini diperlukan agar `python -m gpro_dr164` dan setup dari `git clone`
  bekerja (unggahan awal sempat meletakkan modul di root).

### Memasang pembaruan UI pada aplikasi lokal yang sudah memiliki database

**Jangan menimpa atau menghapus folder `data` yang lama.** Jalankan setelah
menghentikan server dashboard dengan Ctrl+C. Dari PowerShell:

```powershell
git clone https://github.com/niyellll/USR-DR164_ADL400_MONITORING.git D:\USR_DR164_UI_Update
$source = 'D:\USR_DR164_UI_Update'
$target = 'D:\GPro_USR_DR164\GPro_USR_DR164_Standalone'
Copy-Item "$source\app.py" "$target\app.py" -Force
Copy-Item "$source\ui_theme.py" "$target\ui_theme.py" -Force
New-Item -ItemType Directory -Force "$target\.streamlit" | Out-Null
Copy-Item "$source\.streamlit\config.toml" "$target\.streamlit\config.toml" -Force
Set-Location -LiteralPath $target
powershell -NoProfile -ExecutionPolicy Bypass -File .\RUN_DASHBOARD.ps1
```

Perintah ini menyalin **hanya 3 berkas tampilan**, tidak menyentuh
`data/usr_dr164.sqlite3` maupun perangkat/tenant. Jika dashboard masih
terbuka di browser setelah restart, tekan `Ctrl+Shift+R` untuk refresh penuh.

Setelah mengunduh repo baru ke folder terpisah, jalankan
`SETUP_WINDOWS.ps1` hanya di folder baru tersebut. Folder data dari aplikasi
lama **tidak otomatis ikut**; jangan gunakan versi clone baru untuk membaca
riwayat sebelumnya tanpa merencanakan migrasi.
