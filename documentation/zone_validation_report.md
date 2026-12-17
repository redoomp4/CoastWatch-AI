# Laporan Validasi Zona Pesisir, Baseline, dan Transek — CoastWatch AI

> [!IMPORTANT]
> **STATUS TERKINI — SUDAH FINAL DI BRANCH `main`:**  
> Dokumen di bawah ini adalah arsip catatan validasi zona tanggal **2026-12-03**. Baseline lepas pantai dan batas zona tanggul laut/tol telah disetujui tim Kelompok 4 PCD B dan difinalisasi ke [`aoi/baseline_offshore.geojson`](../aoi/baseline_offshore.geojson) serta [`aoi/zona_tanggul_tol.geojson`](../aoi/zona_tanggul_tol.geojson).

**Tanggal:** 2026-12-03  
**Acuan:** Keputusan Pemilik Proyek (§A.2, §A.3) dan Tahap 3 (§D)  
**Visualisasi Pendukung:** [05_shoreline_2016_2026.png](file:///D:/Kuliah/SEMESTER%205/PCD/PROJECT/CoastWatch-AI/outputs/figures/05_shoreline_2016_2026.png), [07_transect_distance_2016_2026.png](file:///D:/Kuliah/SEMESTER%205/PCD/PROJECT/CoastWatch-AI/outputs/figures/07_transect_distance_2016_2026.png), [09_zone_baseline_validation.png](file:///D:/Kuliah/SEMESTER%205/PCD/PROJECT/CoastWatch-AI/outputs/figures/09_zone_baseline_validation.png)

> **Status Dokumen:** Baik `aoi/baseline_offshore_DRAFT.geojson` maupun `aoi/zona_tanggul_tol_DRAFT.geojson` **tetap berstatus `DRAFT`** dan tidak diubah menjadi `FINAL` sebelum disetujui oleh pemilik proyek / tim / dosen.

---

## 1. Evaluasi Baseline dan Seluruh 103 Transek

| Komponen | Hasil Pemeriksaan | Status |
|---|---|---|
| **`aoi/baseline_offshore_DRAFT.geojson`** | Garis lurus `10.282,5 m` (`(438200, -765000)` ke `(446000, -758300)`, azimut `49,34°`). Seluruh titik sepanjang baseline berada di laut terbuka (`sea = 1`) pada 2016 & 2026; seluruh `103` transek (`T000–T102`, spasi `100 m`, panjang `7.000 m`) tegak lurus sempurna ke tenggara. | `NEEDS HUMAN VALIDATION` |
| **`aoi/zona_tanggul_tol_DRAFT.geojson`** | Kotak besar `[438105, -768300, 444600, -764900]` (`22,083 km²`). Terlalu lebar ke utara (`y = -764900` menyentuh jalur transek `T045–T049`) dan terpotong terlalu dini di timur (`x = 444600` memotong segmen tanggul yang tertutup awan pada `T045–T047`). | `NEEDS HUMAN VALIDATION` |
| **Konsistensi zona aktual pasca-perbaikan (`src/measurement.py`)** | `T029` kini terklasifikasi `tanggul_laut_tol` (tidak lagi jatuh ke `pesisir_alami` karena awan). Penentuan zona murni geografis dan **tidak memakai tanda NSM**. Total saat ini: **45 transek** (`T000–T044`) `tanggul_laut_tol`, **58 transek** (`T045–T102`) `pesisir_alami`. | `PASS` (berdasarkan poligon DRAFT saat ini) |

---

## 2. Evaluasi Konteks Geografis Transek & Nilai Ekstrem

| Kelompok Transek | Zona Saat Ini (DRAFT) | Jumlah (Terukur / Tak Terukur) | Rentang NSM (m) | Bukti Geografis & Spektral |
|---|---|---:|---|---|
| **T000–T037, T040–T042** | `tanggul_laut_tol` | 38 / 1 (`T029` awan) | `+39,6` s/d `+2.978,4` | Badan tanggul laut / jalan tol Semarang–Demak yang terbangun di atas perairan 2016 (`(443200, -765150)`: `MNDWI` 2016 = `0,993` air → 2026 = `-0,215` daratan/konstruksi). |
| **T038, T039, T043** | `tanggul_laut_tol` | 3 / 0 | `-754,6`, `-788,3`, `-1.473,2` | **Bukan kemunduran tanggul:** garis pantai 2026 terletak pada badan tanggul/tol (`y ≈ -765.077..-765.346`), namun pada 2016 sinar transek menyentuh **pulau lepas pantai** di utara tanggul (`y ≈ -764.231..-764.508`, di luar koridor tol) yang kemudian hilang di 2026. Ditandai `change_context = pulau_2016_ke_tanggul_2026`. |
| **T044** | `tanggul_laut_tol` | 0 / 1 (`nodata`) | `NaN` | Sinar transek bertemu awan pada `(444349, -765407)` tepat di ujung timur poligon `zona_tanggul_tol_DRAFT` di atas segmen konstruksi tol. |
| **T045–T047** | `pesisir_alami` | 0 / 3 (`nodata`) | `NaN` | Pada citra RGB 2026 (`01_rgb_2016_2026.png` & `09_zone_baseline_validation.png`), segmen lanjutan tanggul/tol mengarah ke tenggara tepat di bawah awan pada `x ≈ 444.600–445.600`, di luar batas timur kotak `zona_tanggul_tol_DRAFT` (`x = 444.600`). |
| **T048–T055** | `pesisir_alami` | 7 / 1 (`T054` awan) | `-2.626,3` s/d `-3.875,7` | **Valid secara fisik (bukan bug geometri):** Hilangnya pulau mangrove/tambak lepas pantai di sekitar `(443670, -763848)` (2016: `NIR=0,206, MNDWI=-0,096` darat → 2026: `NIR=-0,001, MNDWI=0,740` air) menyebabkan titik *hit* 2026 mundur ke daratan utama di selatan. Ditandai `hilang_pulau_lepas_pantai`. |
| **T056–T060** | `pesisir_alami` | 0 / 5 | `NaN` | Menghadap teluk/laut terbuka di depan tambak (`tidak ada daratan` dalam 7 km atau terhalang awan di `T059`). |
| **T061–T086** | `pesisir_alami` | 19 / 7 | `-671,3` s/d `+514,1` | Pesisir alami Bedono–Timbulsloko (perubahan sedang: dominan mundur lokal dan sedikit akresi lokal di sekitar tambak/mangrove; 7 transek terblokir awan timur 2026). |
| **T087–T095, T100–T102** | `pesisir_alami` | 11 / 1 (`T100` tepi AOI 2016) | `+490,6` s/d `+1.502,8` | **Valid secara spektral:** Muncul punggungan mangrove/lumpur/pematang baru di laut dangkal sekitar `(445960, -760068)` (`MNDWI` 2016 = `0,385..0,765` air → 2026 = `-0,046..-0,102` darat), memajukan garis pantai terluar ~`0,5–1,5 km` ke laut. |
| **T096–T099** | `pesisir_alami` | 4 / 0 | `0,0` s/d `+299,7` | Termasuk `T097` yang stabil tepat `0,0 m`. |

---

## 3. Tabel Rekomendasi Perubahan Batas & Klasifikasi Zona (Untuk Persetujuan Manusia)

Berdasarkan bukti geografis pada `09_zone_baseline_validation.png` (garis hijau putus-titik), kami merekomendasikan revisi batas poligon tanggul/tol dari kotak besar `[438105, -768300, 444600, -764900]` menjadi koridor miring yang mengikuti badan tanggul laut/tol dan kolam retensi di belakangnya:
- **Koordinat poligon rekomendasi (`EPSG:32649`):** `[(438105, -768285), (438105, -767200), (441500, -765450), (443400, -764920), (444500, -765250), (446000, -766600), (446000, -768285), (438105, -768285)]`.

| ID Transek | Zona Saat Ini (`DRAFT`) | Rekomendasi Zona | Alasan Geografis |
|---|---|---|---|
| **T000–T028, T030–T037, T040–T042** | `tanggul_laut_tol` | Tetap `tanggul_laut_tol` | Garis pantai 2026 berada langsung pada badan tanggul laut / jalan tol Semarang–Demak. |
| **T029** | `tanggul_laut_tol` (sudah diperbaiki dari bug lama) | Tetap `tanggul_laut_tol` | Terletak tepat di tengah koridor tanggul/tol (terhalang awan kecil pada 2026). |
| **T038, T039, T043** | `tanggul_laut_tol` | Tetap `tanggul_laut_tol` **dengan sub-label wajib `pulau_2016_ke_tanggul_2026`** (atau dikecualikan dari mean/median konstruksi tol) | Pantai 2026 adalah badan tol, namun NSM negatifnya (`-755` s/d `-1.473 m`) terjadi karena hilangnya pulau 2016 di lepas pantai, bukan kemunduran tanggul. |
| **T044–T047** | `T044`: `tanggul_laut_tol`; `T045–T047`: `pesisir_alami` | Rekomendasi **semua `T044–T047` masuk `tanggul_laut_tol`** (status `tidak terukur` karena awan) | Pada citra RGB 2026, badan konstruksi tanggul/tol berlanjut ke tenggara tepat di bawah awan di `x ≈ 444.200–445.600` sebelum menyatu dengan daratan Sayung. |
| **T048–T102** | `pesisir_alami` | Tetap `pesisir_alami` | Seluruh badan pantai 2026 berada di luar struktur tanggul/tol. Untuk `T048–T055` dan `T087–T095`, laporkan statistik dengan & tanpa pulau/pematang lepas pantai (`change_context`). |

---

## 4. Ringkasan Statistik NSM & Luas Perubahan Saat Ini (`stage2_summary.json`)

| Kelompok | Total Transek | Terukur / Tak Terukur | Median NSM (m) | Rata-rata NSM (m) | Min / Maks (m) | Mundur / Maju / Stabil |
|---|---:|---|---:|---:|---|---|
| **Seluruh AOI (`semua`)** | 103 | `83 / 20` | `+352,5` | `+509,6` | `-3.875,7 / +2.978,4` | `23 / 59 / 1` |
| **Pesisir Alami (`DRAFT`)** | 58 | `41 / 17` | `0,0` | `-315,6` | `-3.875,7 / +1.502,8` | `20 / 20 / 1` |
| **Zona Tanggul/Tol (`DRAFT`)** | 45 | `42 / 3` | `+1.664,9` | `+1.315,0` | `-1.473,2 / +2.978,4` | `3 / 39 / 0` |

**Luas perubahan (mask `water`, `MNDWI > 0`):**
- **Global (area valid `9.630,45 ha`):** Daratan→Perairan = `195,66 ha`, Perairan→Daratan = `369,72 ha` (bersih `+174,06 ha`).
- **Pesisir Alami (luar zona tol DRAFT, `7.538,85 ha`):** Daratan→Perairan = **`179,10 ha`** (91,5% dari total kehilangan daratan), Perairan→Daratan = `142,65 ha` (bersih **`-36,45 ha`**).
- **Zona Tanggul/Tol (DRAFT, `2.091,60 ha`):** Daratan→Perairan = `16,56 ha`, Perairan→Daratan = **`227,07 ha`** (61,4% dari total penambahan daratan; bersih **`+210,51 ha`**).

---

## 5. Daftar Keputusan yang Membutuhkan Persetujuan Pemilik Proyek / Dosen
1. Apakah batas `aoi/timbulsloko.geojson`, `aoi/baseline_offshore_DRAFT.geojson`, dan `aoi/zona_tanggul_tol_DRAFT.geojson` disetujui apa adanya, atau direvisi ke koridor rekomendasi (`09_zone_baseline_validation.png`) sehingga `T045–T047` ikut masuk zona tanggul/tol dan status `DRAFT` dapat diresmikan?
2. Apakah `T038, T039, T043` (yang berujung pada tol 2026 tetapi menyentuh pulau 2016) tetap dihitung dalam statistik NSM zona tol, atau dipisahkan pada pelaporan median/mean konstruksi tol?
3. Apakah nilai ekstrem alami `T048–T055` (`-2,6` s/d `-3,9 km`, hilangnya pulau sisa) dan `T087–T095` (`+0,49` s/d `+1,50 km`, munculnya pematang/mangrove baru) disajikan dalam statistik utama `pesisir_alami` (keduanya saat ini dipertahankan sebagai nilai fisik valid) atau juga disajikan sub-tabel *kontinu-mainland-only*?
