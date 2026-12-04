# Laporan Perbaikan Tiga Temuan FAIL — CoastWatch AI

**Tanggal:** 2026-12-03  
**Acuan:** `documentation/independent_validation_report.md` (temuan `FAIL 4.3`, `FAIL 4.4`, `FAIL 5.4`)  

---

## Ringkasan Status Perbaikan

| ID Temuan | Deskripsi Singkat | File Diubah | Status |
|---|---|---|---|
| **FAIL 4.3** | Inkonsistensi jarak transek vs vektor garis pantai | `src/shoreline.py`, `src/measurement.py`, `src/stage2.py` | **PASS** |
| **FAIL 4.4** | Bug klasifikasi zona pada `T029` (NaN) & evaluasi `T038/T039/T043` | `src/measurement.py`, `src/stage2.py` | **PASS** (terkait batas DRAFT -> lihat `zone_validation_report.md`) |
| **FAIL 5.4** | Kesalahan visualisasi arsiran zona & NaN diplot sebagai 0 | `src/figures.py`, `outputs/figures/07_transect_distance_2016_2026.png` | **PASS** |

---

## 1. Perbaikan FAIL 4.3 — Inkonsistensi Jarak Transek

### File yang Diperiksa & Diubah
- [src/shoreline.py](file:///D:/Kuliah/SEMESTER%205/PCD/PROJECT/CoastWatch-AI/src/shoreline.py)
- [src/measurement.py](file:///D:/Kuliah/SEMESTER%205/PCD/PROJECT/CoastWatch-AI/src/measurement.py)
- [src/stage2.py](file:///D:/Kuliah/SEMESTER%205/PCD/PROJECT/CoastWatch-AI/src/stage2.py)
- `outputs/shoreline/shoreline_{2016,2026}.geojson`, `outputs/shoreline/transects_2016_2026.geojson`, `outputs/metrics/transect_distances_2016_2026.csv`

### Penyebab Sebelum Perbaikan
1. `first_land_distance()` di `src/measurement.py` tidak memotong vektor `shoreline_*.geojson`, melainkan menelusuri raster `sea_class` setiap `5 m` hingga piksel `0` pertama.
2. `extract_shoreline()` di `src/shoreline.py` menerapkan `ndimage.binary_dilation(~valid, iterations=1)` (menghapus titik kontur sah berjarak 1 piksel dari awan, seperti pada `T016` dan `T068`) serta membuang segmen `< 300 m` (membuang pulau/pematang kecil seperti `4×5` piksel pada `T011` serta `45` segmen garis pantai 2026 yang terpecah awan).
3. Akibatnya, terdapat **13 transek** dengan selisih > 50 m antara tabel transek dan perpotongan vektor garis pantai (hingga `1.262 m` pada `T011`, `905 m` pada `T052`, `643 m` pada `T076`, dan tanpa perpotongan vektor pada `T016` & `T068`).

### Perubahan yang Dilakukan
1. **`src/shoreline.py`:**
   - Mengganti `binary_dilation(~valid, 1)` dengan `_edge_is_valid()` yang hanya membuang titik kontur iso-0,5 apabila salah satu dari **dua piksel tepat di seberang tepi piksel** bernilai NoData (`255`) atau di tepi raster.
   - Menurunkan `MIN_LINE_LENGTH_M` dari `300` menjadi `60` m (~2 piksel) karena noise `< 10` piksel (`0,9 ha`) telah dibersihkan di `segmentation.py`, sehingga pulau valid dan segmen yang terputus awan tetap dipertahankan.
2. **`src/measurement.py` & `src/stage2.py`:**
   - Mengganti pengukuran raster per `5 m` dengan `first_shoreline_distance()` yang menghitung **perpotongan geometris langsung** antara sinar transek dan vektor `shoreline_{year}.geojson` (`t.geometry.intersection(shore_union)`), tetap memeriksa NoData (`255`) di sepanjang sinar transek sebelum kontur tercapai.

### Hasil Aktual & Bukti Pengujian
- **Perintah pengujian:**
  ```bash
  python -m src.stage2
  python -c "import geopandas as gpd; from shapely.geometry import Point; ..."
  ```
- **Output pengujian aktual:**
  - `shoreline_2016.geojson`: `35` segmen, total `73.720,3 m`.
  - `shoreline_2026.geojson`: `61` segmen, total `41.260,6 m`.
  - Jarak maksimum dari seluruh titik *hit* transek ke geometri vektor `shoreline_*.geojson`: **`0,0483 m` (2016, n=98)** dan **`0,0496 m` (2026, n=85)** — murni galat pembulatan 1 desimal (`< 5 cm`), turun dari selisih sebelumnya hingga `1.262 m`.
  - `T016` (2026): `2.699,2 m` (kini tepat di atas garis vektor). `T052` (2026): `5.877,8 m` (selisih terhadap vektor turun dari `905 m` menjadi `0,0 m`). `T068` (2026): `3.263,9 m` (kini tepat di atas garis vektor). `T011` (2016): `4.247,1 m` (konsisten dengan vektor utama `shoreline_2016.geojson` setelah kontur chamfered melewati sudut piksel pulau kecil).
- **Status:** `PASS`

---

## 2. Perbaikan FAIL 4.4 — Bug Klasifikasi Zona Transek

### File yang Diperiksa & Diubah
- [src/measurement.py](file:///D:/Kuliah/SEMESTER%205/PCD/PROJECT/CoastWatch-AI/src/measurement.py) (`_assign_zone`, `_is_offshore_detached`, `measure_transects`, `area_change`, `zone_raster_mask`)
- [src/stage2.py](file:///D:/Kuliah/SEMESTER%205/PCD/PROJECT/CoastWatch-AI/src/stage2.py)
- `outputs/metrics/transect_distances_2016_2026.csv`, `outputs/metrics/area_change_2016_2026.csv`, `outputs/metrics/stage2_summary.json`

### Penyebab Sebelum Perbaikan
1. Penetapan zona sebelumnya default ke `"pesisir_alami"` setiap kali `dist_baseline_2026_m` bernilai `NaN`, sehingga **`T029`** (yang berada tepat di tengah koridor tol antara `T028` dan `T030`, tertutup awan di 2026) tercatat sebagai `pesisir_alami`.
2. **`T038`, `T039`, `T043`** memiliki NSM negatif (`-754,6 m`, `-788,3 m`, `-1.473,2 m`) di dalam zona `tanggul_laut_tol` tanpa penandaan konteks bahwa posisi 2016 mereka menyentuh **pulau lepas pantai** di luar zona tol sedangkan posisi 2026 berada di badan tanggul/tol.
3. `area_change_2016_2026.csv` sebelumnya belum memisahkan luas perubahan per zona.

### Perubahan yang Dilakukan
1. Menambahkan `_assign_zone()` yang murni geografis dan **terpisah dari tanda NSM**: memeriksa posisi `2026`, lalu titik perjumpaan NoData (`nd1`) saat awan menghalangi, lalu posisi `2016` terhadap poligon zona.
2. Menambahkan pemeriksaan objektif `_is_offshore_detached()` serta kolom `offshore_island_2016`, `offshore_island_2026`, dan `change_context` (membedakan `konstruksi_tanggul_tol`, `pulau_2016_ke_tanggul_2026`, `hilang_pulau_lepas_pantai`, `muncul_pematang_lepas_pantai`, `pesisir_kontinu`).
3. Menambahkan perhitungan luas perubahan mask `water` per zona (`water_tanggul_laut_tol` dan `water_pesisir_alami`) ke `area_change_2016_2026.csv` dan `stage2_summary.json`.

### Hasil Aktual & Bukti Pengujian
- `T029` kini berstatus `zone = "tanggul_laut_tol"` (konsisten dengan `T000–T044`, total `45` transek zona tol, `58` transek `pesisir_alami`).
- `T038`, `T039`, dan `T043` tetap berada di `tanggul_laut_tol` secara geografis (karena pantai 2026 adalah badan tol) dan kini berlabel eksplisit `offshore_island_2016 = True`, `change_context = "pulau_2016_ke_tanggul_2026"`.
- Luas perubahan per zona terhitung: `water_tanggul_laut_tol` = `16,56 ha` darat→air / `227,07 ha` air→darat (`+210,51 ha` bersih); `water_pesisir_alami` = `179,10 ha` darat→air / `142,65 ha` air→darat (`-36,45 ha` bersih).
- **Status:** `PASS` (revisi batas `zona_tanggul_tol_DRAFT` tetap berstatus `NEEDS HUMAN VALIDATION` — lihat `zone_validation_report.md`).

---

## 3. Perbaikan FAIL 5.4 — Kesalahan Visualisasi pada `07_transect_distance_2016_2026.png`

### File yang Diperiksa & Diubah
- [src/figures.py](file:///D:/Kuliah/SEMESTER%205/PCD/PROJECT/CoastWatch-AI/src/figures.py) (`fig_transects`, `fig_change_summary_chart`, `fig_zone_baseline_validation`)
- `outputs/figures/07_transect_distance_2016_2026.png`, `08_summary_charts_2016_2026.png`, `09_zone_baseline_validation.png`

### Perubahan yang Dilakukan
1. Mengganti arsiran tunggal `min..max` menjadi arsiran per segmen kontigu yang benar-benar memiliki `zone == "tanggul_laut_tol"` pada CSV.
2. Menghapus `.fillna(0)` pada bar plot: transek valid digambar terpisah untuk mundur (`< 0`, merah), maju (`> 0`, hijau), dan stabil (`== 0`, titik biru tua `T097`), sementara **20 transek `NaN` (`tidak terukur`)** digambar dengan tanda silang abu-abu (`×`) dan legenda tersendiri.
3. Menambahkan panel perbandingan luas perubahan Global vs Pesisir Alami vs Zona Tol di `08_summary_charts_2016_2026.png` serta peta validasi baru `09_zone_baseline_validation.png`.

### Hasil Aktual & Bukti Pengujian
- **Perintah pengujian:** `python -m src.figures` dan inspeksi gambar langsung terhadap `07_transect_distance_2016_2026.png`, `08_summary_charts_2016_2026.png`, `09_zone_baseline_validation.png`.
- **Output pengujian aktual:** Seluruh 14 figur tersimpan tanpa error; jumlah pada legenda (`n=23` mundur, `n=59` maju, `n=1` stabil 0 m, `n=20` tidak terukur, total `103`) cocok 100% dengan `stage2_summary.json` dan `transect_distances_2016_2026.csv`.
- **Status:** `PASS`
