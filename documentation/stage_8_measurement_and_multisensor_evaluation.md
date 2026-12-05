# Laporan Tahap 8 — Pengukuran Transek, Perubahan Luas, dan Evaluasi Lintas Sensor (Landsat 8 vs Sentinel-2)

> **Tanggal:** 2026-12-05  
> **Modul:** `src/stage8.py`, `src/measurement.py`, `tests/stage8_test.py`  
> **Validasi:** **46/46 PASS** (`outputs/metrics/stage8_validation_checks.csv`) | Uji unit: `tests/stage8_test.py` **LULUS**

---

## 1. Ringkasan Eksekutif

Tahap 8 melengkapi seluruh pengukuran pergeseran garis pantai (*Net Shoreline Movement* / NSM dan *End Point Rate* / EPR pada 103 transek `T000–T102`) serta perubahan luas daratan–perairan (`2016–2026`) pada citra **Sentinel-2 (grid 10 m, resolusi efektif MNDWI 20 m)** menggunakan baseline lepas pantai dan zona yang **identik** dengan Landsat 8 Tahap 1–4. Dengan selesainya Tahap 8, **seluruh 8 ketentuan tugas Pengolahan Citra Digital (PCD)** berstatus **PASS**.

| Indikator Utama (2016–2026) | Landsat 8 (30 m) | Sentinel-2 (grid 10 m, ef. 20 m) | Konsistensi Lintas Sensor |
|---|---:|---:|---|
| Jumlah transek terukur (`n/103`) | `83 / 103` | **`82 / 103`** (`47 ok + 40 ok_cirrus_lepas_pantai` di 2016) | `71` transek berpasangan (`r = 0,9638`) |
| NSM median seluruh AOI (m) | `+352,5` | **`+49,8`** | Median selisih `(S2 − LS)` = **`+0,5 m`** |
| NSM rata-rata **Pesisir Alami** (m) | `-315,6` (`-31,56 m/thn`) | **`-689,8`** (`-68,98 m/thn`) | Pasangan alami (`n=34`): LS `-548,5 m` vs S2 `-537,9 m` |
| NSM rata-rata **Zona Tanggul Laut Tol** (m) | `+1315,0` (`+131,50 m/thn`) | **`+1134,9`** (`+113,49 m/thn`) | Pasangan tol (`n=37`): LS `+1308,3 m` vs S2 `+1175,4 m` |
| Kesesuaian arah maju/mundur | — | — | **`88,73%`** (`MAE = 176,1 m`, 19 transek `> 90 m`) |
| Luas valid-bersama 4-citra (ha) | `8714,55` | **`8714,55`** | Agreement transisi `water/clean_water`: **`95,73%`** |
| Darat→Air valid-bersama (`water/clean_water`) | `189,39 ha` | **`249,17 ha`** | Pesisir alami: LS `-38,70 ha` vs S2 `-83,87 ha` (net) |
| Air→Darat valid-bersama (`water/clean_water`) | `341,76 ha` | **`336,42 ha`** | Zona tanggul tol: LS `+191,07 ha` vs S2 `+171,12 ha` (net) |

---

## 2. Metodologi Penanganan Cirrus Laut Lepas pada Transek Sentinel-2

Citra Sentinel-2A tanggal `2016-09-01` memiliki *cirrus* tipis di laut lepas barat laut (`8,72%` AOI), namun zona pesisir `300 m` bersih (`97,94%`). Jika digunakan aturan Landsat murni (menolak seluruh sinar transek bila ada `NoData` di mana saja dari baseline ke pantai), hanya `47` transek 2016 yang berstatus `ok` dan 40+ transek terblokir awan jauh di tengah laut.

Untuk menjaga ketelitian tanpa menerima awan dekat pantai, fungsi `stage8.s2_first_shoreline_distance(...)` memisahkan dua kasus secara eksplisit:
1. **`ok` (`47` di 2016; `93` di 2026):** tidak ada `NoData` (`255`) dan tidak ada daratan (`0`) sepanjang koridor dari baseline hingga `vec_dist − px_tol`.
2. **`ok_cirrus_lepas_pantai` (`40` di 2016; `1` di 2026):** `NoData` hanya muncul jauh di laut lepas (`> 500 m` di luar kontur pantai), sedangkan koridor **`500 m` tepat di depan garis pantai bersih 100% berupa laut terbuka (`sea_class == 1`)**. Kondisi ini juga menangani genangan laut jernih (`MNDWI ~ +0,57`, `SCL = 6`) yang sempat terputus oleh cincin awan di tengah laut lepas.
3. **`nodata_dekat_pantai` (`9` di 2016; `2` di 2026):** `NoData` berada dalam jarak `< 500 m` di depan garis pantai → **ditolak sebagai `NaN`**.

---

## 3. Sensitivitas Transek Sentinel-2 vs Landsat 8 (`s2_transect_sensitivity_2016_2026.csv`)

| Varian | Zona | `n` terukur | Mean NSM (m) | Median NSM (m) | EPR rata-rata (m/thn) |
|---|---|---:|---:|---:|---:|
| **`S2_MNDWI_10m_primary`** | semua | **82** | **+178,0** | **+49,8** | **+17,80** |
| `S2_MNDWI_10m_primary` | `pesisir_alami` | 43 | −689,8 | −105,5 | −68,98 |
| `S2_MNDWI_10m_primary` | `tanggul_laut_tol` | 39 | +1134,9 | +1450,1 | +113,49 |
| `S2_MNDWI_10m_strict_ok` | semua (hanya alami bebas cirrus) | 42 | −610,2 | −105,5 | −61,02 |
| `S2_MNDWI_20m_native` | semua | 79 | +237,4 | +88,8 | +23,74 |
| `S2_MNDWI_20m_native` | `pesisir_alami` | 40 | −690,6 | −97,2 | −69,06 |
| `S2_MNDWI_20m_native` | `tanggul_laut_tol` | 39 | +1189,1 | +1508,4 | +118,91 |
| `S2_NDWI_10m` | semua | 91 | +282,8 | −7,1 | +28,28 |
| `Landsat8_MNDWI_30m` | semua | 83 | +509,6 | +352,5 | +50,96 |
| `Landsat8_MNDWI_30m` | `pesisir_alami` | 41 | −315,6 | 0,0 | −31,56 |
| `Landsat8_MNDWI_30m` | `tanggul_laut_tol` | 42 | +1315,0 | +1664,9 | +131,50 |

**Temuan penting:** pada kedua sensor (`Landsat 8`, `S2 10 m`, `S2 20 m native`, maupun `S2 NDWI 10 m`), pola spasialnya konsisten 100%: **pesisir alami Timbulsloko mengalami kemunduran bersih rata-rata (`-289` s/d `-691 m`)**, sedangkan **koridor barat daya mengalami kemajuan garis pantai rata-rata (`+1117` s/d `+1315 m`)** akibat pembangunan **tanggul laut / jalan tol Semarang–Demak**.

---

## 4. Perbandingan Perubahan Luas Valid-Bersama 4-Citra (`multisensor_area_comparison_2016_2026.csv`)

Untuk membandingkan Landsat 8 dan Sentinel-2 secara adil di area yang sama-sama valid pada keempat tanggal citra (`8714,55 ha` total; `6861,22 ha` pesisir alami; `1853,33 ha` zona tanggul tol):

| Keluarga Mask | Cakupan Valid-Bersama | Sensor | Darat→Air (ha) | Air→Darat (ha) | Perubahan Bersih Darat (ha) | Agreement Transisi (%) |
|---|---|---|---:|---:|---:|---:|
| **`water` vs `clean_water`** | Seluruh AOI (`8714,55 ha`) | Landsat 8 | 189,39 | 341,76 | +152,37 | **95,73%** |
| **`water` vs `clean_water`** | Seluruh AOI (`8714,55 ha`) | Sentinel-2 | 249,17 | 336,42 | +87,25 | **95,73%** |
| `water` vs `clean_water` | Pesisir Alami (`6861,22 ha`) | Landsat 8 | 175,19 | 136,49 | **−38,70** | **96,25%** |
| `water` vs `clean_water` | Pesisir Alami (`6861,22 ha`) | Sentinel-2 | 219,28 | 135,41 | **−83,87** | **96,25%** |
| `water` vs `clean_water` | Zona Tol (`1853,33 ha`) | Landsat 8 | 14,20 | 205,27 | +191,07 | **93,80%** |
| `water` vs `clean_water` | Zona Tol (`1853,33 ha`) | Sentinel-2 | 29,89 | 201,01 | +171,12 | **93,80%** |
| `sea` | Zona Tol (`1853,33 ha`) | Landsat 8 | 1,17 | 854,11 | +852,94 | **71,72%** |
| `sea` | Zona Tol (`1853,33 ha`) | Sentinel-2 | 36,02 | 403,25 | +367,23 | **71,72%** |

Perbedaan besar pada `sea_mask` zona tol (`71,72%` vs `93,80%` pada `clean_water`) terjadi karena **pada Sentinel-2 celah air kanal timur di balik tanggul tol masih terbuka** sehingga perairan di dalam kolam selatan tetap terhitung sebagai `sea`, sedangkan pada piksel `30 m` Landsat kanal sempit tersebut menyatu menutup kolam.

---

## 5. Anggaran Ketidakpastian (`stage8_uncertainty_budget.csv`)

1. **Diskretisasi spasial:** Landsat `±30 m` per tanggal (`~±42 m` teoretis antar-2 tanggal); Sentinel-2 grid `10 m` dengan resolusi efektif MNDWI `±20 m`.
2. **Selisih tanggal akuisisi:** `3` hari di 2016 (`2016-09-01` vs `2016-09-04`); `4` hari di 2026 (`2026-08-31` vs `2026-09-04`).
3. **Pasang surut BIG `sema` (Semarang):** kedua citra Landsat berada pada fase pasang tinggi yang sebanding (`1,0677 m` / `84,3%` rentang harian pada 2016 vs `1,6820 m` / `92,4%` rentang harian pada 2026; selisih relatif harian `+0,098 m`), namun koreksi elevasi absolut tidak diterapkan karena stasiun mengalami re-instalasi pada `2022-04-25` tanpa tabel offset datum MSL/LWS (`documentation/tidal_data_report.md`).

---

## 6. Keluaran & Visualisasi Tahap 8
- Raster perubahan S2: `outputs/sentinel2/masks/s2_change_2016_2026_MNDWI_{clean_water,sea}.tif`
- Transek & metrik S2: `outputs/sentinel2/shoreline/s2_transects_2016_2026.geojson`, `outputs/sentinel2/metrics/s2_{transect_distances,area_change,transect_sensitivity}_2016_2026.csv`
- Evaluasi lintas sensor: `outputs/metrics/multisensor_{transect,area}_comparison_2016_2026.csv`, `stage8_uncertainty_budget.csv`, `stage8_validation_checks.csv`, `stage8_summary.json`
- Figur: `outputs/figures/stage8/01_s2_transects_and_nsm_2016_2026.png` s/d `04_landsat_vs_sentinel2_area_change.png`.
