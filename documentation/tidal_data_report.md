# Laporan Data Pasang Surut dan Interpretasi — CoastWatch AI

**Tanggal:** 2026-12-03  
**Acuan:** Keputusan Pemilik Proyek (§A.5) dan Tahap 5 (§F)  

---

## 1. Sumber Data Resmi dan Identitas Stasiun

| Atribut | Nilai Aktual |
|---|---|
| **Sumber data** | UNESCO/IOC Sea Level Station Monitoring Facility (`https://www.ioc-sealevelmonitoring.org/station.php?code=sema`) — operator lokal **Badan Informasi Geospasial (BIG)** Indonesia / jaringan Ina-Sealevel |
| **Kode stasiun** | `sema` (WMO/GTS ID: `SZID53`, Kode OT12: `ID-SEMA-12`, Semarang, Indonesia) |
| **Koordinat stasiun** | `Lat: -6,9479°`, `Lon: 110,42012°` (`EPSG:32649`: `435.943,5 m E; -768.028,6 m N`) |
| **Jarak dari AOI** | **2,21 km** sebelah barat sudut barat daya AOI (`110,44° BT; -6,95° LS`) dan **11,55 km** dari pusat Desa Timbulsloko (`110,5125° BT; -6,8989° LS`) |
| **Sensor tersedia** | `prs` (pressure), `pr2` (secondary pressure), `rad` (radar), `bat` (tegangan baterai) |
| **Interval pengamatan** | 1 menit (`rate = 1`, `samples = 30` per pesan GTS) |
| **Zona waktu** | **UTC** (`2016-09-04 02:48:20 UTC` dan `2026-08-31 02:47:57 UTC`, setara ~09:48 WIB) |
| **Datum vertikal** | **Datum sensor lokal tidak terkalibrasi ke MSL/LWS lintas tahun** — metadata stasiun IOC mencatat `"status_description": "Re-Installation, same location, but elevated"` (`SysStartTime: 2022-04-25`) serta wilayah Semarang mengalami *land subsidence* |

---

## 2. Nilai Pengamatan Aktual dan Interpolasi Linier

- **Metode:** Pengambilan data JSON 24 jam penuh (`00:00:00`–`23:59:59 UTC`) dari API resmi IOC (`service.php?query=data&code=sema`) dan interpolasi linier pada dua titik waktu tepat di antara jam akuisisi Landsat 8 (`02:48:00` dan `02:49:00 UTC` untuk 2016; serta `02:32:00` dan `02:48:00 UTC` / titik terdekat pada `2026-08-31`).

| Tanggal Akuisisi | Jam Akuisisi UTC | Sensor | Jumlah Sampel Bersih / Hari | Min Harian (m) | Maks Harian (m) | Rata-rata Harian (m) | Rentang Harian (m) | Nilai Terinterpolasi (m) | Posisi Relatif thd Rata-rata Harian | Persentase Rentang Harian |
|---|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| **2016-09-04** | `02:48:20 UTC` | **`prs`** (utama) | 1.440 | 0,502 | 1,173 | 0,857 | 0,671 | **1,0677** | **+0,211 m** | **84,3%** (fase pasang tinggi) |
| 2016-09-04 | `02:48:20 UTC` | `pr2` | 1.420 | 0,678 | 1,395 | 1,087 | 0,717 | 1,3010 | +0,214 m | 86,9% |
| 2016-09-04 | `02:48:20 UTC` | `rad` | 1.432 | 0,945 | 7,165 | 6,791 | 6,220 | 7,0770 | +0,286 m | 98,6% (*dropout* singkat di 09:05) |
| **2026-08-31** | `02:47:57 UTC` | **`prs`** (utama) | 1.316 | 1,076 | 1,732 | 1,373 | 0,656 | **1,6820** | **+0,309 m** | **92,4%** (fase pasang tinggi) |
| 2026-08-31 | `02:47:57 UTC` | `pr2` | 1.282 | -4,024 | 1,236 | -3,941 | 5,260 | -3,9460 | -0,005 m | **Tidak valid** (sensor macet/anomali di `-3,95 m`) |
| 2026-08-31 | `02:47:57 UTC` | `rad` | 421 | -3,996 | 5,130 | 4,164 | 9,126 | 5,0550 | +0,891 m | Parsial (hanya 421 sampel & *spike* `-3,996 m`) |

**Bukti pengamatan sekitar jam akuisisi (sensor `prs`):**
- **2016-09-04 UTC:** `02:47 -> 1,0740 m`, `02:48 -> 1,0740 m`, `02:49 -> 1,0550 m` -> interpolasi `02:48:20 UTC` = **`1,0677 m`** (air sedang surut perlahan setelah puncak pasang `1,173 m` pukul `01:00 UTC`).
- **2026-08-31 UTC:** `02:32 -> 1,6810 m`, `02:48 -> 1,6820 m`, `02:49 -> 1,6790 m` -> interpolasi `02:47:57 UTC` = **`1,6820 m`** (puncak pasang `1,732 m` terjadi pukul `00:52 UTC`, jeda data 02:33–02:47 UTC, tepat di `02:48:00 UTC` pembacaan kembali normal).

---

## 3. Status Pemeriksaan & Keterbatasan Data

| Pemeriksaan | Metode | Hasil Aktual | Status |
|---|---|---|---|
| **Ketersediaan data pengamatan resmi kedua tanggal** | Kueri API IOC `sema` (operator BIG) | Data observasi aktual berinterval 1 menit tersedia untuk kedua tanggal (`2016-09-04` dan `2026-08-31`). | `PASS` |
| **Perbandingan fase pasang surut kedua citra** | Analisis kurva harian sensor `prs` | Kedua citra terekam pada **fase pasang tinggi** yang sebanding (~2 jam pasca-puncak pasang: `+0,211 m` / `84,3%` rentang pada 2016 vs `+0,309 m` / `92,4%` rentang pada 2026; beda relatif terhadap rata-rata harian ~**+0,098 m**). | `PASS` |
| **Kalibrasi datum vertikal absolut antar-tahun (2016 vs 2026) untuk koreksi posisi garis pantai** | Evaluasi metadata IOC `sema` & SRGI BIG | **Tidak tersedia di API IOC:** Stasiun mengalami re-instalasi dan peningkatan elevasi pada `2022-04-25` serta berada di zona penurunan muka tanah Semarang. Selisih nilai mentah `1,6820 - 1,0677 = +0,614 m` **TIDAK** boleh dianggap kenaikan muka air absolut antar-tahun tanpa tabel offset datum BIG/SRGI. | `BLOCKED` (untuk koreksi elevasi absolut; **tidak ada koreksi garis pantai yang diterapkan**) |

---

## 4. Kesimpulan Interpretasi Pasang Surut
1. **Tidak mengoreksi garis pantai:** Sesuai aturan proyek, posisi garis pantai **tidak dikoreksi** dengan asumsi kemiringan pantai atau offset sensor yang belum terkalibrasi datum.
2. **Dampak terhadap kesimpulan abrasi:** Fakta bahwa kedua citra terekam pada fase pasang tinggi yang berdekatan (~84% vs ~92% rentang pasang surut harian) mengurangi risiko perbedaan muka air ekstrem (pasang tertinggi vs surut terendah), namun pergeseran garis pantai skala puluhan meter tetap memiliki komponen ketidakpastian akibat dinamika pasang surut lokal dan tidak tersedianya elevasi terikat datum MSL/LWS lintas tahun.
