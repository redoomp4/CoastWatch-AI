"""Generator 1 Notebook Google Colab Master Berbasis Urutan 8 Tahap Pipeline Proposal B4.

Menghasilkan:
    notebooks/CoastWatch_AI_Pipeline_Lengkap_Colab.ipynb

Seluruh tahapan mengikuti urutan resmi Proposal & Rubrik Tugas Besar PCD:
    0. Setup 1-Klik Google Colab / Lokal
    1. Akuisisi Data (AOI, 4 Scene Landsat 8 & Sentinel-2, Pasang Surut IOC/BIG)
    2. Eksplorasi Data (True/False Color, Skala Reflektansi, Diagnosis Histogram NDWI=1,0)
    3. Prapemrosesan (DN -> SR, QA_PIXEL/SCL Masking, Alignment, Uji Median 3x3)
    4. Segmentasi (MNDWI > 0 vs Otsu, Morfologi 3x3, sea_mask)
    5. Ekstraksi Fitur (Fitur Wilayah & 8 Fitur Piksel)
    6. Representasi (Sobel/Canny/Morfologi, Kontur, Freeman Chain Code, Fourier Descriptor)
    7. Analisis & Diskusi (103 Transek NSM, Luas Valid-Bersama, Lintas Sensor r=0,9638)
    8. Poin Tambahan ML — Validasi Manusia (386 Label) & Random Forest Final (Acc 91,92%, F1-macro 0,8747)

Jalankan:
    .venv\\Scripts\\python.exe tools\\build_pipeline_colab.py
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_NB = ROOT / "notebooks" / "CoastWatch_AI_Pipeline_Lengkap_Colab.ipynb"


def md_cell(text: str) -> dict:
    lines = [ln + "\n" for ln in text.strip("\n").splitlines()]
    if lines:
        lines[-1] = lines[-1].rstrip("\n")
    return {"cell_type": "markdown", "metadata": {}, "source": lines}


def code_cell(code: str) -> dict:
    lines = [ln + "\n" for ln in code.strip("\n").splitlines()]
    if lines:
        lines[-1] = lines[-1].rstrip("\n")
    return {"cell_type": "code", "execution_count": None, "metadata": {}, "outputs": [], "source": lines}


def build_notebook() -> Path:
    cells = []

    # ------------------------------------------------------------------ HEADER
    cells.append(md_cell("""
# CoastWatch AI — Pipeline Lengkap Berbasis Tahapan PCD (Google Colab)

[![Open In Colab](https://colab.research.google.com/assets/colab-badge.svg)](https://colab.research.google.com/github/redoomp4/CoastWatch-AI/blob/main/notebooks/CoastWatch_AI_Pipeline_Lengkap_Colab.ipynb)

**Judul Akademik:** *Analisis Perubahan Garis Pantai Akibat Abrasi di Pesisir Demak Periode 2016–2026 Menggunakan Citra Satelit Landsat dan Metode Random Forest*  
**Studi Kasus:** Pesisir Desa Timbulsloko dan sekitarnya, Kecamatan Sayung, Kabupaten Demak, Jawa Tengah  
**Kelompok 4 — Kelas PCD B (Informatika ITK, Gasal 2026/2027):**
- **Thopan Rahman Hakim** (`11241084`) — Akuisisi, Eksplorasi, & Prapemrosesan · Label `#1–#67`
- **Alisha Zalfa Safitri** (`11241010`) — Segmentasi, Ekstraksi Garis Pantai, Representasi, & Pengukuran · Label `#68–#134`
- **Muhammad Ridho Alfarod** (`11241060`) — Validasi Manusia, Random Forest, & Evaluasi · Label `#135–#200`

**Dosen Pengampu:** Rizky Amelia, S.Si., M.Han.

---

### Ringkasan Eksekutif (Baca Cepat — Anti-Ambigu)

| Komponen Sistem | Apa yang Dikerjakan? | Hasil Utama Final (2016 vs 2026) |
| :--- | :--- | :--- |
| **1. Pipeline PCD (Tahap 1–7)** | **Mengukur perubahan garis pantai & luas daratan** (`MNDWI > 0` + morfologi `3×3` + kontur + `103` transek NSM) | Pesisir alami mundur **`−315,6 m`** (Landsat 30 m) / **`−689,8 m`** (Sentinel-2 10 m); rugi daratan **`−36,45` s/d `−83,87 ha`**. Zona tanggul tol maju **`+1.315 m`** (LS) / **`+1.135 m`** (S2). Korelasi lintas sensor **`r = 0,9638`**. |
| **2. Machine Learning — Random Forest (Tahap 8)** | **Klasifikasi biner piksel Daratan vs Perairan** (8 fitur spektral) sebagai **pembanding metode segmentasi** (*bukan* untuk menghitung meter abrasi) | Uji blok spasial independen (`n = 99`, 25 blok 1 km): **Accuracy `91,92%`**, **`F1-macro = 0,8747`**, **`IoU-macro = 0,7851`**, **`Recall Daratan = 84,21%`** (naik dari `57,89%` pada `MNDWI > 0`). Status **`SEHAT`** (tidak overfitting/underfitting). |

---

### Daftar Isi Pipeline (Sesuai Urutan Proposal & Rubrik PCD)
0. **Setup Environment 1-Klik (Google Colab / Lokal)**
1. **Tahap 1 — Akuisisi Data** (AOI `98,93 km²`, 4 Scene Landsat 8 & Sentinel-2, Pasang Surut IOC/BIG)
2. **Tahap 2 — Eksplorasi Data** (True/False Color, Histogram Reflektansi `SR_B2–SR_B7`, Temuan `NDWI = 1,0`)
3. **Tahap 3 — Prapemrosesan** (`DN → SR`, Masking `QA_PIXEL`/`SCL`, Penyamaan Grid, Uji Filter Median `3×3`)
4. **Tahap 4 — Segmentasi** (`MNDWI > 0` vs `Otsu`, Morfologi `3×3`, `sea_mask` Pemisah Tambak)
5. **Tahap 5 — Ekstraksi Fitur** (Fitur Wilayah `ha`/`m` & 8 Fitur Piksel untuk Random Forest)
6. **Tahap 6 — Representasi** (Sobel/Canny/Morfologi, Kontur, Freeman Chain Code 8-Arah, & Fourier Descriptor)
7. **Tahap 7 — Analisis & Diskusi** (103 Transek NSM, Perubahan Luas, Validasi Lintas Sensor `r = 0,9638`, Keterbatasan 2 Waktu)
8. **Tahap 8 (Poin Tambahan ML) — Validasi Manusia & Random Forest Final** (386 Label Valid, Holdout Spasial 1 km, Evaluasi Per Tahun, & Anti-Overfitting)
"""))

    # ------------------------------------------------------------------ TAHAP 0: SETUP
    cells.append(md_cell("""
## 0. Setup 1-Klik (Google Colab / Lokal)
Sel ini otomatis menyiapkan repository GitHub `CoastWatch-AI` dan library geospasial saat dijalankan di Google Colab.
- Set `RECOMPUTE_FROM_SCRATCH = False` *(default)* untuk membaca langsung hasil terverifikasi di repo secara instan (~10 detik untuk seluruh notebook — ideal untuk presentasi/demo).
- Set `RECOMPUTE_FROM_SCRATCH = True` jika ingin menjalankan ulang komputasi dari awal di runtime Colab.
"""))

    cells.append(code_cell("""
import json
import os
import subprocess
import sys
from pathlib import Path

IN_COLAB = "google.colab" in sys.modules
REPO_URL = "https://github.com/redoomp4/CoastWatch-AI.git"
USE_GOOGLE_DRIVE = False       # Ubah True jika ingin sinkron ke Google Drive
RECOMPUTE_FROM_SCRATCH = False # Ubah True jika ingin hitung ulang seluruh pipeline dari nol

if IN_COLAB:
    for mod, pkg in [
        ("rasterio", "rasterio"),
        ("geopandas", "geopandas"),
        ("skimage", "scikit-image"),
    ]:
        try:
            __import__(mod)
        except ImportError:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "-q", pkg])

    if USE_GOOGLE_DRIVE:
        from google.colab import drive
        drive.mount("/content/drive")
        PROJECT_ROOT = Path("/content/drive/MyDrive/CoastWatch-AI")
    else:
        PROJECT_ROOT = Path("/content/CoastWatch-AI")

    if not (PROJECT_ROOT / "src").exists():
        PROJECT_ROOT.parent.mkdir(parents=True, exist_ok=True)
        subprocess.check_call(["git", "clone", "--depth", "1", REPO_URL, str(PROJECT_ROOT)])
    elif (PROJECT_ROOT / ".git").exists():
        subprocess.run(["git", "-C", str(PROJECT_ROOT), "pull", "--ff-only"], check=False)
else:
    cwd = Path.cwd()
    PROJECT_ROOT = cwd.parent if cwd.name == "notebooks" else cwd

PROJECT_ROOT = PROJECT_ROOT.resolve()
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))
os.environ["COASTWATCH_ROOT"] = str(PROJECT_ROOT)

import pandas as pd
from IPython.display import Image as IPyImage, display

from src import config as C

def show_fig(rel_path: str, width: int = 860):
    p = PROJECT_ROOT / rel_path
    if not p.exists():
        print(f"[PERINGATAN] Gambar belum ditemukan: {p}")
        return
    display(IPyImage(filename=str(p), width=width))

print(f"Lingkungan   : {'Google Colab' if IN_COLAB else 'Lokal'}")
print(f"Project Root : {PROJECT_ROOT}")
print(f"Target CRS   : {C.TARGET_CRS} | Resolusi Landsat: {C.PIXEL_SIZE_M} m")
"""))

    # ------------------------------------------------------------------ TAHAP 1: AKUISISI
    cells.append(md_cell("""
---
## 1. Akuisisi Data *(AOI, 4 Scene Landsat 8 & Sentinel-2, dan Pasang Surut)*

- **Area Kajian (AOI):** `aoi/timbulsloko.geojson` — kotak ~`10 × 10 km` (`98,93 km²`, `110,44°–110,53° BT`, `6,86°–6,95° LS`, `333 × 333` piksel Landsat pada `EPSG:32649`).
- **2 Titik Waktu Perekaman (2016 & 2026):** Musim kemarau sama, jam akuisisi Landsat nyaris identik (`09:48:19 WIB` vs `09:47:56 WIB`, **selisih hanya 23 detik**), dan terverifikasi pada **fase pasang tinggi yang sebanding** (`84,3%` vs `92,4%` rentang harian) di Stasiun IOC/BIG Semarang (`2,21 km` dari AOI).
- **Pembanding Resolusi Tinggi:** Sentinel-2 L2A (`10 m` & `20 m`) dengan selisih hanya `3–4 hari` dari Landsat (tidak dicampur mentah dengan Landsat).
"""))

    cells.append(code_cell("""
# 1.1 Metadata 4 Scene Citra Satelit (Lampiran A)
meta_ls = pd.read_csv(C.METADATA_CSV)
meta_s2 = pd.read_csv(C.DOC_DIR / "sentinel2_metadata.csv")

print("=== LANDSAT 8 OLI C2 L2 (UTAMA, 30 M) ===")
display(meta_ls[["year", "product_id", "date_acquired", "scene_center_time_utc", "cloud_cover_scene_pct", "aoi_clear_fraction_qa", "tide_condition"]])

print("\\n=== SENTINEL-2 L2A (PEMBANDING, 10/20 M) ===")
display(meta_s2[["year", "sensor", "product_id", "date_acquired", "datetime_utc", "cloud_cover_scene_pct", "aoi_clear_fraction_scl", "coastal_300m_clear_fraction"]])

# 1.2 Citra Komposit Asli Sentinel-2 10 m pada AOI Timbulsloko (2016 vs 2026)
show_fig("outputs/sentinel2/figures/s2_01_rgb_2016_2026.png", width=900)
"""))

    # ------------------------------------------------------------------ TAHAP 2: EKSPLORASI
    cells.append(md_cell("""
---
## 2. Eksplorasi Data *(True/False Color, Skala Reflektansi & Temuan Kritis `NDWI = 1,0`)*

Pada tahap eksplorasi diperiksa komposit warna asli (*True Color* `B4-B3-B2`), warna semu (*False Color* `SWIR1-NIR-Red`), persentase awan AOI, serta distribusi reflektansi tiap kanal (`SR_B2–SR_B7`).

**Temuan Kritis Asistensi ke-2:**
- Algoritma koreksi atmosfer **LaSRC** pada Landsat 8 C2 L2 menghasilkan nilai **`SR_B5 (NIR) < 0`** pada **60,04% piksel valid (2016)** dan **53,05% (2026)** di atas laut gelap.
- Akibatnya, `(Green - NIR) / (Green + NIR)` melebihi `1,0` dan terjepit oleh `clip(-1, 1)` tepat di **`NDWI = 1,000`**!
- Sebaliknya, `SR_B6 (SWIR1) < 0` hanya terjadi pada **`0,24%` (2016)** dan **`0,02%` (2026)**, sehingga histogram **`MNDWI` bersih** dan ditetapkan sebagai indeks air utama.
"""))

    cells.append(code_cell("""
if RECOMPUTE_FROM_SCRATCH:
    from src import asis2_diagnostics
    asis2_diagnostics.run()

audit_df = pd.read_csv(C.METRICS_DIR / "asis2_reflectance_and_histogram_audit.csv")
print("=== AUDIT SKALA REFLEKTANSI & PENYEBAB TUMPUKAN HISTOGRAM NDWI = 1,0 ===")
display(audit_df[["year", "valid_pixels", "SR_B5_neg_pct", "ndwi_eq_1_pct", "SR_B6_neg_pct", "mndwi_eq_1_pct", "ndwi_otsu", "mndwi_otsu"]])

show_fig("outputs/figures/asis2_02_true_vs_false_color.png", width=860)
show_fig("outputs/figures/asis2_01_sr_reflectance_histograms.png", width=880)
"""))

    # ------------------------------------------------------------------ TAHAP 3: PRAPEMROSESAN
    cells.append(md_cell("""
---
## 3. Prapemrosesan *(Konversi DN → SR, Masking Awan, Alignment Grid & Uji Median `3×3`)*

1. **Konversi DN → Surface Reflectance:** `SR = DN × 0,0000275 − 0,2` (Landsat); `BOA_ADD_OFFSET = −1000` diterapkan tepat satu kali pada Sentinel-2 baseline `05.12`.
2. **Masking Awan & Bayangan:** Bit `0–4` pada `QA_PIXEL` (Landsat) dan kelas `{0,1,3,8,9,10}` pada `SCL` (Sentinel-2) diubah menjadi `NoData` (`NaN` / `255`). Meskipun awan 1 scene Landsat 2016 mencapai `39,71%`, di dalam AOI hanya terdapat **15 piksel awan (`0,01%`)** sehingga **`99,95%`** valid (dan **`97,36%`** valid pada 2026).
3. **Penyamaan Grid:** Seluruh raster antar-tahun disejajarkan tepat pada grid `333 × 333` piksel (`EPSG:32649`).
4. **Uji Opsional Filter Median `3×3`:** Kesesuaian `99,20%` (2016) & `99,21%` (2026) terhadap `MNDWI > 0` tanpa median; filter median sedikit menghaluskan pematang tambak 1 piksel (`+61–63 ha`), sehingga pipeline utama mempertahankan pembersihan morfologi terkontrol pasca-thresholding.
"""))

    cells.append(code_cell("""
from src import preprocessing

if RECOMPUTE_FROM_SCRATCH:
    preprocessing.run()

prep_stats = pd.read_csv(C.METRICS_DIR / "preprocessing_stats.csv")
align_info = preprocessing.check_alignment()
med_df = pd.read_csv(C.METRICS_DIR / "asis2_median_filter_sensitivity.csv")

print("=== STATISTIK PRAPEMROSESAN LANDSAT 8 ===")
display(prep_stats[["year", "pixels_in_aoi", "masked_cloud", "masked_dilated_cloud", "masked_cloud_shadow", "valid_pixels", "valid_fraction"]])
print("Status Alignment Grid Antar-Tahun:", align_info)

print("\\n=== UJI SENSITIVITAS FILTER MEDIAN 3x3 SEBELUM THRESHOLDING ===")
display(med_df)
show_fig("outputs/figures/asis2_04_median_filter_comparison.png", width=900)
"""))

    # ------------------------------------------------------------------ TAHAP 4: SEGMENTASI
    cells.append(md_cell("""
---
## 4. Segmentasi Daratan & Perairan *(`MNDWI > 0` vs `Otsu`, Morfologi `3×3` & `sea_mask`)*

- **Mengapa `MNDWI > 0` dipilih dibanding `Otsu`?** Karena ~80% AOI berupa laut terbuka, metode **Otsu** tertarik ke puncak perairan (`0,2695` di 2016; `0,3164` di 2026) sehingga memotong air pantai keruh menjadi daratan. Ambang tetap **`0,0`** berada dekat lembah histogram dan bermakna fisika langsung (`Green > SWIR1`).
- **Pembersihan Morfologi & `sea_mask`:** Operasi *opening–closing* `3×3`, penghapusan objek kecil (`< 10 px ≈ 0,90 ha`), serta pelabelan komponen terhubung terbesar (`sea_mask`) untuk memisahkan kolam tambak tertutup dari laut terbuka.
- **Kesesuaian Segmentasi Lintas Sensor (`MNDWI > 0`):** **`97,48%` (2016)** dan **`98,35%` (2026)** antara Sentinel-2 dan Landsat 8.
"""))

    cells.append(code_cell("""
if RECOMPUTE_FROM_SCRATCH:
    from src import stage2
    stage2.run()

seg_df = pd.read_csv(C.METRICS_DIR / "segmentation_thresholds.csv")
print("=== PERBANDINGAN AMBANG & LUAS SEGMENTASI (NDWI vs MNDWI, OTSU vs AMBANG 0) ===")
display(seg_df)

show_fig("outputs/figures/asis2_03_histogram_diagnosis_ndwi_mndwi.png", width=880)
show_fig("outputs/figures/04_mask_MNDWI_zero.png", width=860)
show_fig("outputs/sentinel2/figures/s2_07_threshold_morphology_sea.png", width=880)
"""))

    # ------------------------------------------------------------------ TAHAP 5: EKSTRAKSI FITUR
    cells.append(md_cell("""
---
## 5. Ekstraksi Fitur *(Fitur Wilayah & 8 Fitur Piksel untuk Random Forest)*

1. **Fitur Per Wilayah:** Luas daratan & perairan (hektare) serta panjang kontur garis pantai (meter) untuk Landsat 8 dan Sentinel-2.
2. **8 Fitur Per Piksel untuk Machine Learning:** 6 kanal reflektansi terkalibrasi (`SR_B2` Blue, `SR_B3` Green, `SR_B4` Red, `SR_B5` NIR, `SR_B6` SWIR1, `SR_B7` SWIR2) ditambah 2 indeks air (`NDWI` dan `MNDWI`) — seluruh 200 titik kandidat valid (`0` NaN pada kedua tahun).
"""))

    cells.append(code_cell("""
contour_comp = pd.read_csv(C.METRICS_DIR / "shoreline_contour_comparison.csv")
feat_stats = pd.read_csv(C.METRICS_DIR / "member3_feature_stats.csv")

print("=== FITUR WILAYAH: RINGKASAN KONTUR GARIS PANTAI LINTAS SENSOR ===")
display(contour_comp)

print("\\n=== AUDIT 8 FITUR PIKSEL (SR_B2..SR_B7, NDWI, MNDWI) ===")
display(feat_stats)
"""))

    # ------------------------------------------------------------------ TAHAP 6: REPRESENTASI
    cells.append(md_cell("""
---
## 6. Representasi Garis Pantai *(Deteksi Tepi, Kontur, Freeman Chain Code & Fourier Descriptor)*

- **Deteksi Tepi:** Membandingkan **Sobel**, **Canny**, dan **Batas Morfologi 4-tetangga** (`0` tepi palsu pada lubang `NoData`). Sobel/Canny mendeteksi tepi tambak di dalam daratan (presisi rendah), sedangkan batas morfologi pada `sea_mask` memberi garis pantai terluar yang bersih.
- **Freeman Chain Code 8-Arah:** Representasi *lossless* dengan **galat rekonstruksi `0` piksel** di seluruh sensor dan tahun.
- **Complex Fourier Descriptor (`N = 512`):** **`> 98,9%`** energi bentuk tertangkap pada **`K ≤ 10`** harmonik dan mencapai **`RMSE = 0,000 m`** pada `K = 256`.
"""))

    cells.append(code_cell("""
edge_df = pd.read_csv(C.METRICS_DIR / "edge_detection_evaluation.csv")
cc_df = pd.read_csv(C.METRICS_DIR / "chain_code_summary.csv")
fd_df = pd.read_csv(C.METRICS_DIR / "fourier_descriptors_summary.csv")

print("=== EVALUASI DETEKSI TEPI (SOBEL, CANNY, BATAS MORFOLOGI) ===")
display(edge_df)

print("\\n=== RINGKASAN FREEMAN CHAIN CODE 8-ARAH (LOSSLESS) ===")
display(cc_df)

print("\\n=== RINGKASAN FOURIER DESCRIPTOR (N=512) ===")
display(fd_df)

show_fig("outputs/figures/stage7/04_shoreline_contours_landsat_vs_s2.png", width=860)
show_fig("outputs/figures/stage7/05_chain_code_representation.png", width=860)
show_fig("outputs/figures/stage7/07_fourier_spectra_and_rmse.png", width=860)
"""))

    # ------------------------------------------------------------------ TAHAP 7: ANALISIS & DISKUSI
    cells.append(md_cell("""
---
## 7. Analisis & Diskusi *(103 Transek NSM, Perubahan Luas & Validasi Lintas Sensor)*

- **Pemisahan Konteks Geografis:** Analisis memisahkan **Segmen Pesisir Alami** (utara–tengah) dari **Zona Tanggul Laut / Tol Semarang–Demak** (barat daya) agar kemajuan garis pantai buatan tidak menutupi mundurnya pesisir alami.
- **Perubahan Bersih Kumulatif 2016 → 2026 *(tanpa klaim laju tahunan karena 2 titik waktu)*:**
  - **Pesisir Alami:** mundur rata-rata **`−315,6 m`** (Landsat) / **`−689,8 m`** (Sentinel-2); rugi daratan bersih **`−36,45 ha`** (Landsat) hingga **`−83,87 ha`** (Sentinel-2 valid-bersama).
  - **Zona Tanggul / Tol:** maju rata-rata **`+1.315,0 m`** (Landsat) / **`+1.134,9 m`** (Sentinel-2); tambah daratan **`+191,07` s/d `+210,51 ha`**.
- **Konsistensi Lintas Sensor (`71` transek berpasangan, grid seragam `10 m`):** Korelasi Pearson **`r = 0,9638`**, kesesuaian arah maju/mundur **`88,73%`**, median selisih `ΔNSM (S2−LS)` hanya **`+0,5 m`**.

> **Cara Membaca Hasil Analisis (Anti-Ambigu):**
> 1. **Kenapa Pesisir Alami dipisah dari Zona Tanggul/Tol?** Jika digabung, majunya daratan buatan di tol (`+1.315 m`) menutupi mundurnya pesisir alami Timbulsloko (`−315,6 m`).
> 2. **Kenapa besar meter Landsat (`−315,6 m`) dan Sentinel-2 (`−689,8 m`) berbeda walau korelasi `r = 0,9638`?** Keduanya sepakat **arah perubahannya** (`88,73%` searah); perbedaan besar terjadi karena resolusi piksel `10 m` Sentinel-2 lebih tajam menangkap pematang tambak dan daratan sempit dibanding piksel `30 m` Landsat.
> 3. **Kenapa disebut perubahan bersih kumulatif (bukan laju per tahun)?** Karena penelitian memakai 2 titik waktu (`2016` dan `2026`), sehingga tidak mengklaim laju abrasi tahunan maupun penyebab tunggal abrasi.
"""))

    cells.append(code_cell("""
area_df = pd.read_csv(C.METRICS_DIR / "area_change_2016_2026.csv")
s2_sum = json.loads((C.METRICS_DIR / "stage2_summary.json").read_text(encoding="utf-8"))
s8_sum = json.loads((C.METRICS_DIR / "stage8_summary.json").read_text(encoding="utf-8"))

transect_summary = pd.DataFrame([
    {"Sensor": "Landsat 8 (30 m)", "Segmen": "Pesisir Alami", "Terukur": s2_sum["transects"]["pesisir_alami"]["n_measured"],
     "Rerata NSM (m)": s2_sum["transects"]["pesisir_alami"]["mean_m"], "Median NSM (m)": s2_sum["transects"]["pesisir_alami"]["median_m"],
     "Mundur (n)": s2_sum["transects"]["pesisir_alami"]["n_retreat"], "Maju (n)": s2_sum["transects"]["pesisir_alami"]["n_advance"]},
    {"Sensor": "Landsat 8 (30 m)", "Segmen": "Zona Tanggul/Tol", "Terukur": s2_sum["transects"]["tanggul_laut_tol"]["n_measured"],
     "Rerata NSM (m)": s2_sum["transects"]["tanggul_laut_tol"]["mean_m"], "Median NSM (m)": s2_sum["transects"]["tanggul_laut_tol"]["median_m"],
     "Mundur (n)": s2_sum["transects"]["tanggul_laut_tol"]["n_retreat"], "Maju (n)": s2_sum["transects"]["tanggul_laut_tol"]["n_advance"]},
    {"Sensor": "Sentinel-2 (10 m)", "Segmen": "Pesisir Alami", "Terukur": s8_sum["s2_transects"]["pesisir_alami"]["n_measured"],
     "Rerata NSM (m)": s8_sum["s2_transects"]["pesisir_alami"]["mean_m"], "Median NSM (m)": s8_sum["s2_transects"]["pesisir_alami"]["median_m"],
     "Mundur (n)": s8_sum["s2_transects"]["pesisir_alami"]["n_retreat"], "Maju (n)": s8_sum["s2_transects"]["pesisir_alami"]["n_advance"]},
    {"Sensor": "Sentinel-2 (10 m)", "Segmen": "Zona Tanggul/Tol", "Terukur": s8_sum["s2_transects"]["tanggul_laut_tol"]["n_measured"],
     "Rerata NSM (m)": s8_sum["s2_transects"]["tanggul_laut_tol"]["mean_m"], "Median NSM (m)": s8_sum["s2_transects"]["tanggul_laut_tol"]["median_m"],
     "Mundur (n)": s8_sum["s2_transects"]["tanggul_laut_tol"]["n_retreat"], "Maju (n)": s8_sum["s2_transects"]["tanggul_laut_tol"]["n_advance"]},
])

print("=== RINGKASAN PERGESERAN BERSIH GARIS PANTAI (NSM, METER) 2016 -> 2026 ===")
display(transect_summary)

print("\\n=== ESTIMASI PERUBAHAN LUAS DARATAN & PERAIRAN (HEKTARE, AREA VALID-BERSAMA) ===")
display(area_df)

seg386_df = pd.read_csv(C.METRICS_DIR / "segmentation_evaluation_386_human_points.csv")
print("\\n=== EVALUASI SEGMENTASI PCD TERHADAP SELURUH 386 TITIK REFERENSI MANUSIA (GABUNGAN 2016+2026) ===")
display(seg386_df.loc[seg386_df["scope"] == "Gabungan 2016+2026", ["sensor", "method", "n_valid", "accuracy", "precision_daratan", "recall_daratan", "f1_macro", "iou_macro"]])
print("\\n=== EVALUASI SEGMENTASI PCD PER TAHUN (2016 & 2026, 386 TITIK MANUSIA) ===")
display(seg386_df.loc[seg386_df["scope"] != "Gabungan 2016+2026", ["scope", "sensor", "method", "n_valid", "accuracy", "f1_macro", "iou_macro"]])

show_fig("outputs/figures/05_shoreline_2016_2026.png", width=780)
show_fig("outputs/figures/07_transect_distance_2016_2026.png", width=880)
show_fig("outputs/figures/stage8/03_landsat_vs_sentinel2_transects.png", width=880)
show_fig("outputs/figures/stage8/04_landsat_vs_sentinel2_area_change.png", width=880)
"""))

    # ------------------------------------------------------------------ TAHAP 8: RANDOM FOREST FINAL
    cells.append(md_cell("""
---
## 8. Poin Tambahan Machine Learning — Validasi Manusia & Random Forest Final *(Anggota 3: Muhammad Ridho)*

- **Verifikasi Manusia (*Blind Review*):** Seluruh **400 baris** (200 titik × 2 tahun) telah diverifikasi manual oleh ketiga anggota (**Thopan `#1–#67`**, **Alisha `#68–#134`**, **Ridho `#135–#200`**) melalui `src/verification_app.py`, menghasilkan **`386` label valid (`85` Daratan, `301` Perairan)** di **85/85 blok 1 km** dan `14` baris `UNCERTAIN` yang dikecualikan secara jujur.
- **4 Lapis Pengaman Kualitas Model:**
  1. **Anti-Data Leakage:** Split per wilayah blok spasial `1 km × 1 km` (`287 TRAIN` di `60` blok vs `99 TEST` di `25` blok independen, `0` tumpang tindih).
  2. **Latih Gabungan 2016+2026 → Uji Per Tahun (`2016` & `2026`):** Satu model belajar variasi lintas tahun lalu diuji konsistensinya pada masing-masing tahun.
  3. **Anti-Class Imbalance (~80% Perairan):** `class_weight="balanced"` + evaluasi menggunakan **`IoU`, `F1-Daratan`, `F1-Perairan`, `F1-macro`, Precision, Recall, & Accuracy**.
  4. **Anti-Overfitting & Underfitting:** Regularisasi `max_depth=12, min_samples_leaf=2, max_features="sqrt", oob_score=True`, 3-Fold Spatial CV, dan deteksi otomatis *train–test F1 gap*.

> **Catatan Anti-Ambigu Membaca Hasil Random Forest:**
> - **Peran Random Forest:** Mengklasifikasikan piksel menjadi **Daratan (`0`)** atau **Perairan (`1`)** untuk dibandingkan dengan metode ambang PCD — *bukan* menghitung meter abrasi dan *bukan* regresi.
> - **Mengapa `NDWI` terlihat tinggi di tabel titik uji tetapi TIDAK dipilih sebagai baseline?** Karena 80% sampel uji berupa perairan (`80` Perairan vs `19` Daratan), dan di laut gelap nilai `NDWI` menumpuk di `1,0` akibat `NIR < 0` (koreksi atmosfer LaSRC). Pada peta penuh, `NDWI` tidak stabil sehingga **baseline resmi PCD adalah `MNDWI > 0` dan `MNDWI Otsu`** — dan terhadap keduanya, **Random Forest menang jelas** (terutama `Recall Daratan`: `57,89% → 84,21%`).
"""))

    cells.append(code_cell("""
from src import classification

val_report = classification.validate_labels(pd.read_csv(classification.LABELS_CSV))
print(f"Status Validasi Label Manusia: {val_report['status']} | Total Valid: {val_report['total_labels_filled']} | Blok 1 km: {val_report['spatial_blocks_1km']}")

if RECOMPUTE_FROM_SCRATCH:
    rf_eval = classification.train_and_evaluate(holdout_plan=classification.DEFAULT_HOLDOUT_PLAN)
else:
    rf_eval = json.loads((C.METRICS_DIR / "rf_evaluation.json").read_text(encoding="utf-8"))

comp_df = pd.read_csv(C.METRICS_DIR / "rf_method_comparison.csv")
per_year_df = pd.read_csv(C.METRICS_DIR / "rf_per_year_test_comparison.csv")

m_rf = rf_eval["metrics_rf_test"]
diag = rf_eval["generalization_diagnostics"]
mndwi0_row = comp_df.loc[comp_df["method"] == "MNDWI > 0"].iloc[0]
rf_2016 = per_year_df.loc[(per_year_df["year"] == 2016) & (per_year_df["method"].str.startswith("Random Forest"))].iloc[0]
rf_2026 = per_year_df.loc[(per_year_df["year"] == 2026) & (per_year_df["method"].str.startswith("Random Forest"))].iloc[0]

print("\\n=== RINGKASAN EKSEKUTIF RANDOM FOREST FINAL (UJI INDEPENDEN 25 BLOK 1 KM, n = 99) ===")
print(f"  Accuracy          : {m_rf['accuracy']*100:.2f}%  |  F1-macro : {m_rf['f1_macro']:.4f}  |  IoU-macro : {m_rf['iou_macro']:.4f}")
print(f"  Kelas Daratan     : Recall {m_rf['recall_daratan']*100:.2f}% (naik dari {mndwi0_row['recall_daratan']*100:.2f}% pada MNDWI > 0) | F1-Daratan : {m_rf['f1_daratan']:.4f}")
print(f"  Uji Per Tahun     : 2016 Acc {rf_2016['accuracy']*100:.2f}% (F1 {rf_2016['f1_macro']:.4f})  |  2026 Acc {rf_2026['accuracy']*100:.2f}% (F1 {rf_2026['f1_macro']:.4f})")
print(f"  Diagnosis Model   : {diag['fit_diagnosis']} (Train Acc {diag['train_accuracy']*100:.2f}% vs Test Acc {diag['test_accuracy']*100:.2f}%, F1 gap {diag['train_test_f1_macro_gap']:.4f})")

print("\\n=== DIAGNOSTIK ANTI-OVERFITTING / GENERALISASI ===")
display(pd.DataFrame([diag]))

print("\\n=== PERBANDINGAN METODE PADA DATA UJI INDEPENDEN (n = 99, 25 BLOK 1 KM) ===")
print("Catatan: Baseline resmi PCD adalah MNDWI > 0 & MNDWI Otsu (NDWI ditolak pada peta penuh karena NIR < 0 -> spike 1,0).")
display(comp_df[["method", "accuracy", "precision_daratan", "recall_daratan", "f1_daratan", "f1_perairan", "f1_macro", "iou_macro"]].round(4))

print("\\n=== EVALUASI TERPISAH PER TAHUN (2016 & 2026) ===")
display(per_year_df[["year", "method", "n_test", "accuracy", "f1_daratan", "f1_perairan", "f1_macro", "iou_macro"]].round(4))

show_fig("outputs/figures/11_rf_dashboard_ringkasan.png", width=940)
show_fig("outputs/figures/stage9/01_human_validation_evidence_pack.png", width=880)
show_fig("outputs/figures/10_rf_prediction_comparison.png", width=920)
"""))

    # ------------------------------------------------------------------ KESIMPULAN
    cells.append(md_cell("""
---
## Ringkasan Kesimpulan & Keterbatasan Ilmiah

1. **`MNDWI > 0` Paling Andal untuk Pipeline PCD:** Menghindari tumpukan artifisial `NDWI = 1,0` (`53–60%` piksel akibat `NIR < 0` LaSRC) dan pergeseran `Otsu` (`0,27–0,32`) di AOI dominan perairan, dengan kesesuaian `97,5%–98,4%` terhadap Sentinel-2.
2. **Dua Rezim Pesisir Demak (2016 → 2026):** Pesisir alami mundur rata-rata **`−315,6 m`** (Landsat) / **`−689,8 m`** (Sentinel-2) dengan kehilangan daratan bersih **`−36,45` s/d `−83,87 ha`**, kontras dengan kemajuan buatan di zona tanggul laut/tol (**`+1.315 m`** LS / **`+1.135 m`** S2). Korelasi lintas sensor mencapai **`r = 0,9638`**.
3. **Random Forest Final Unggul pada Kelas Minoritas Daratan:** Pada uji blok spasial independen (`n = 99`), Random Forest mencapai **Accuracy `91,92%`**, **`F1-macro = 0,8747`**, **`IoU-macro = 0,7851`**, serta meningkatkan **`Recall Daratan`** dari `57,89%` (`MNDWI > 0`) menjadi **`84,21%`** (`F1-Daratan = 0,8000`) dengan status generalisasi **`SEHAT`**.
4. **Keterbatasan yang Diakui Jujur:** Hilangnya daratan di Demak bersifat **multifaktorial** (abrasi gelombang, rob/pasang surut, penurunan muka tanah ~6 cm/thn, dan konversi tambak); penelitian 2 titik waktu tidak mengklaim laju tahunan; dan Random Forest hanya mengklasifikasikan daratan/perairan per piksel, bukan bukti kausal tunggal abrasi.

*Atribusi Data Resmi: Landsat imagery courtesy of the U.S. Geological Survey. Contains modified Copernicus Sentinel data 2016, 2026 (via Microsoft Planetary Computer). Data pasang surut: UNESCO/IOC & Badan Informasi Geospasial (BIG) Stasiun Semarang (`sema`).*
"""))

    nb = {
        "cells": cells,
        "metadata": {
            "colab": {
                "name": "CoastWatch_AI_Pipeline_Lengkap_Colab.ipynb",
                "provenance": [],
            },
            "kernelspec": {
                "display_name": "Python 3",
                "language": "python",
                "name": "python3",
            },
            "language_info": {
                "name": "python",
                "version": "3.11.0",
            },
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    OUT_NB.parent.mkdir(parents=True, exist_ok=True)
    OUT_NB.write_text(json.dumps(nb, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    return OUT_NB


if __name__ == "__main__":
    p = build_notebook()
    data = json.loads(p.read_text(encoding="utf-8"))
    print(f"NOTEBOOK_BUILT: {p} | cells={len(data['cells'])}")
