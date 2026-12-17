# Ringkasan Satu Pintu Hasil Final — CoastWatch AI

Folder ini merangkum **seluruh hasil final yang bersih dan siap pakai** (dipisahkan dari file sementara/eksploratif agar mudah dibaca ketua, tim, dan dosen).

---

## 1. Hasil Utama Pengolahan Citra Digital (`01_hasil_pcd/`)
- **Indeks & Ambang Utama:** **`MNDWI > 0`** (dipilih karena `NDWI` menumpuk 53–60% di angka `1,0` akibat `SR_B5/NIR < 0` LaSRC, sedangkan `Otsu` bergeser ke `0,27–0,32`).
- **Pesisir Alami (utara–tengah, 2016 → 2026):** mundur rata-rata **`−315,6 m`** (Landsat) / **`−689,8 m`** (Sentinel-2); kehilangan daratan bersih **`−36,45 ha`** (Landsat) hingga **`−83,87 ha`** (Sentinel-2 valid-bersama).
- **Zona Tanggul Laut / Tol Semarang–Demak (barat daya):** maju rata-rata **`+1.315,0 m`** (Landsat) / **`+1.134,9 m`** (Sentinel-2); tambah daratan **`+191,07` s/d `+210,51 ha`**.
- **Konsistensi Lintas Sensor (Landsat vs Sentinel-2):** korelasi Pearson **`r = 0,9638`**, kesesuaian arah **`88,73%`**, median selisih kontur **`~15,0 m`**.
- **Evaluasi Segmentasi Terhadap Seluruh 386 Titik Referensi Manusia:** tersimpan lengkap di [`01_hasil_pcd/segmentation_evaluation_386_human_points.csv`](01_hasil_pcd/segmentation_evaluation_386_human_points.csv) (Landsat 8 & Sentinel-2, gabungan dan per tahun).

---

## 2. Hasil Final Random Forest (`02_hasil_random_forest/`)
![Ringkasan Dashboard Random Forest Final](02_hasil_random_forest/rf_dashboard_ringkasan.png)

- **Dataset Referensi Manusia:** **386 label valid** (Thopan `#1–#67`, Alisha `#68–#134`, Ridho `#135–#200`; `14` baris `UNCERTAIN` dikecualikan secara jujur).
- **Pembagian Data Anti-Leakage:** **`287 TRAIN`** (`60` blok 1 km) / **`99 TEST`** (`25` blok 1 km independen, `0` tumpang tindih).
- **Status Generalisasi:** **`SEHAT (Generalisasi Baik)`** — `Train Acc 96,52%` vs `Test Acc 91,92%` (gap `4,6%`), `Train F1 0,9532` vs `Test F1 0,8747` (gap `0,0785`), `OOB Acc 82,93%`, `3-Fold Spatial CV 0,7659 ± 0,0270`.

### Perbandingan Metode pada Data Uji Independen (`n = 99`)
| Metode | Accuracy | Recall Daratan | F1-Daratan | F1-Perairan | **F1-macro** | **IoU-macro** |
|---|---:|---:|---:|---:|---:|---:|
| **Random Forest Final (8 fitur)** | **91,92%** | **84,21%** | **0,8000** | 0,9494 | **0,8747** | **0,7851** |
| `MNDWI > 0` | 91,92% | 57,89% | 0,7333 | 0,9524 | 0,8429 | 0,7440 |
| `MNDWI Otsu` | 90,91% | 84,21% | 0,7805 | 0,9427 | 0,8616 | 0,7658 |

### Evaluasi Random Forest Terpisah Per Tahun
| Tahun Uji | `n_test` | Accuracy | F1-Daratan | F1-Perairan | **F1-macro** | **IoU-macro** |
|---|---:|---:|---:|---:|---:|---:|
| **2016** | 48 | **93,75%** | 0,8421 | 0,9610 | **0,9016** | **0,8261** |
| **2026** | 51 | **90,20%** | 0,7619 | 0,9383 | **0,8501** | **0,7496** |
