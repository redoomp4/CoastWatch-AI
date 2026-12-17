"""Membuat notebook 01/02/02b/03 dari modul src/ (kompatibel lokal VS Code/Jupyter dan Google Colab)."""
from pathlib import Path
import nbformat as nbf

ROOT = Path(__file__).resolve().parents[1]

SETUP = """import os, sys, subprocess
from pathlib import Path

IN_COLAB = 'google.colab' in sys.modules
REPO_URL = 'https://github.com/redoomp4/CoastWatch-AI.git'
USE_GOOGLE_DRIVE = True  # Otomatis mount & simpan proyek + label di Google Drive saat di Colab

if IN_COLAB:
    for mod, pkg in [('rasterio', 'rasterio'), ('geopandas', 'geopandas'), ('pystac_client', 'pystac-client'),
                     ('planetary_computer', 'planetary-computer'), ('skimage', 'scikit-image')]:
        try:
            __import__(mod)
        except ImportError:
            subprocess.check_call([sys.executable, '-m', 'pip', 'install', '-q', pkg])
    if USE_GOOGLE_DRIVE:
        from google.colab import drive
        drive.mount('/content/drive')
        ROOT = Path('/content/drive/MyDrive/CoastWatch-AI')
    else:
        ROOT = Path('/content/CoastWatch-AI')
    if not (ROOT / 'src').exists():
        ROOT.parent.mkdir(parents=True, exist_ok=True)
        subprocess.check_call(['git', 'clone', REPO_URL, str(ROOT)])
    elif (ROOT / '.git').exists():
        try:
            subprocess.check_call(['git', '-C', str(ROOT), 'fetch', 'origin', 'main', '-q'])
            subprocess.check_call(['git', '-C', str(ROOT), 'checkout', 'origin/main', '--', 'src', 'tools', 'tests', 'requirements.txt'])
        except Exception as _e:
            print('Info sinkronisasi kode Git:', _e)
    for _m in [k for k in list(sys.modules) if k == 'src' or k.startswith('src.')]:
        sys.modules.pop(_m, None)
else:
    ROOT = Path.cwd().parent if Path.cwd().name == 'notebooks' else Path.cwd()

sys.path.insert(0, str(ROOT))
os.environ['COASTWATCH_ROOT'] = str(ROOT)
import warnings; warnings.filterwarnings('ignore')
import json, pandas as pd
from IPython.display import Image, display
from src import config as C
C.ensure_dirs()
print('IN_COLAB =', IN_COLAB, '| USE_GOOGLE_DRIVE =', USE_GOOGLE_DRIVE, '| ROOT =', C.ROOT)"""


def nb(cells):
    n = nbf.v4.new_notebook()
    n.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
    n.cells = [nbf.v4.new_markdown_cell(c[1]) if c[0] == "md" else nbf.v4.new_code_cell(c[1]) for c in cells]
    return n


nb1 = nb([
    ("md", "# 01 - Akuisisi & Preprocessing (Anggota 1)\n"
           "CoastWatch AI — pesisir Timbulsloko, Demak (2016–2026). Kompatibel di lokal & Google Colab.\n\n"
           "**Kontribusi Anggota 1:** AOI GeoJSON, pencarian & verifikasi scene, metadata, cloud/shadow masking (`QA_PIXEL` & `SCL`), "
           "scaling Surface Reflectance, clipping AOI, dan ekspor GeoTIFF.\n\n"
           "Sumber data: Landsat 8 C2 L2 via Planetary Computer STAC (`src/stac_acquisition.py`, opsi GEE di `src/gee_acquisition.py`) "
           "dan Sentinel-2 L2A via Planetary Computer STAC (`src/sentinel2_acquisition.py`)."),
    ("code", SETUP),
    ("md", "## 1. Area Kajian (AOI Timbulsloko)\nKotak ~10 × 10 km (< batas brief 20 × 20 km), proyeksi meter `EPSG:32649`."),
    ("code", "import geopandas as gpd\n"
             "aoi = gpd.read_file(C.AOI_PATH)\n"
             "print('Status AOI:', aoi.iloc[0]['status'])\n"
             "print('Luas AOI (km2):', round(aoi.to_crs(C.TARGET_CRS).area.iloc[0] / 1e6, 2))\n"
             "aoi"),
    ("md", "## 2. Pencarian & Pemilihan Scene Landsat 8\n"
           "Set `RUN_ACQUISITION = True` untuk mengulang query + unduh (butuh internet). "
           "Fraksi awan dihitung **pada AOI** dari `QA_PIXEL`, bukan hanya `CLOUD_COVER` satu scene."),
    ("code", "RUN_ACQUISITION = False\n"
             "if RUN_ACQUISITION or not all(C.raw_path(y).exists() for y in C.YEARS):\n"
             "    from src import stac_acquisition\n"
             "    stac_acquisition.main()\n"
             "cand = pd.read_csv(C.CANDIDATES_CSV)\n"
             "cand[['year', 'stac_item_id', 'DATE_ACQUIRED', 'CLOUD_COVER', 'AOI_CLEAR_FRACTION']].head(15)"),
    ("code", "meta = pd.read_csv(C.METADATA_CSV)\nmeta.T"),
    ("md", "## 3. Preprocessing Landsat 8 (Masking, Scaling, Clipping, Alignment)\n"
           "- `QA_PIXEL` bit 0 fill, 1 dilated cloud, 2 cirrus, 3 cloud, 4 cloud shadow -> `NaN`\n"
           "- `SR = DN × 0.0000275 - 0.2`; reflektansi > 1 -> `NaN`\n"
           "- Clip ke AOI pada grid asli `EPSG:32649`, 30 m (`333 × 333` piksel)"),
    ("code", "from src import preprocessing, figures as F\n"
             "stats, align = preprocessing.run()\n"
             "print('Alignment:', align)\n"
             "stats.T"),
    ("code", "display(Image(str(F.fig_rgb_pair())))"),
    ("md", "## 4. Dataset & Validasi Sentinel-2 L2A (Tahap 5–6)\n"
           "Sentinel-2A (2016-09-01, baseline `02.12`, offset `0`) & Sentinel-2B (2026-09-04, baseline `05.12`, offset `-1000`). "
           "Harmonisasi `EPSG:32749 → EPSG:32649` dilakukan dengan translasi northing `-10.000.000 m` tanpa resampling."),
    ("code", "from src import sentinel2_config as S2, sentinel2_validation as S2V\n"
             "s2_meta = pd.read_csv(S2.S2_METADATA_CSV)\n"
             "display(s2_meta[['year', 'sensor', 'date_acquired', 'processing_baseline', 'boa_add_offset', 'aoi_clear_fraction_scl', 'coastal_300m_clear_fraction']])\n"
             "s2_chk = pd.read_csv(S2.S2_METRICS_DIR / 's2_validation_checks.csv') if (S2.S2_METRICS_DIR / 's2_validation_checks.csv').exists() else S2V.run()\n"
             "print('Validasi Sentinel-2:', s2_chk.status.value_counts().to_dict())\n"
             "display(Image(str(S2.S2_FIGURES_DIR / 's2_01_rgb_2016_2026.png')))\n"
             "display(Image(str(S2.S2_FIGURES_DIR / 's2_03_scl_valid_mask.png')))"),
])

nb2 = nb([
    ("md", "# 02 - Indeks Air, Segmentasi, Garis Pantai, Deteksi Tepi, Chain Code & Fourier (Anggota 2 + Tahap 7)\n"
           "Menjalankan pipeline PCD penuh pada Landsat 8 (`30 m`) dan Sentinel-2 (`10 m` / `MNDWI` ef. `20 m`) dari modul `src/` yang sama.\n\n"
           "- `NDWI = (Green - NIR) / (Green + NIR)` (McFeeters, 1996)\n"
           "- `MNDWI = (Green - SWIR1) / (Green + SWIR1)` (Xu, 2006)\n"
           "- Metode segmentasi utama: **`MNDWI > 0`** + morfologi + `sea_mask`."),
    ("code", SETUP),
    ("md", "## 1. Pipeline Landsat 8 (Indeks, Segmentasi, Garis Pantai, Transek, Luas)"),
    ("code", "from src import preprocessing, stage2, figures as F\n"
             "print(preprocessing.check_alignment())\n"
             "seg, agree, summary = stage2.run()\n"
             "seg"),
    ("code", "display(Image(str(F.fig_indices())))\ndisplay(Image(str(F.fig_histograms(seg))))\nagree"),
    ("md", "## 2. Visualisasi Segmentasi, Garis Pantai & Pengukuran Transek Landsat"),
    ("code", "display(Image(str(F.fig_before_after_comparison())))\n"
             "display(Image(str(F.fig_shorelines())))\n"
             "display(Image(str(F.fig_transects())))\n"
             "pd.DataFrame(summary['transects']).T"),
    ("code", "display(Image(str(F.fig_change(kind='water'))))\n"
             "display(Image(str(F.fig_change_summary_chart())))\n"
             "pd.read_csv(C.METRICS_DIR / 'area_change_2016_2026.csv')"),
    ("md", "## 3. Tahap 7 — Segmentasi Final Sentinel-2, Deteksi Tepi, Kontur, Chain Code & Fourier Descriptor\n"
           "Menampilkan/memverifikasi hasil `src.stage7` pada Landsat 8 dan Sentinel-2 (2016 vs 2026)."),
    ("code", "from src import sentinel2_config as S2, stage7\n"
             "s7_chk_path = C.METRICS_DIR / 'stage7_validation_checks.csv'\n"
             "if not s7_chk_path.exists():\n"
             "    stage7.run()\n"
             "s7_chk = pd.read_csv(s7_chk_path)\n"
             "print('Validasi Tahap 7:', s7_chk.status.value_counts().to_dict())\n"
             "display(pd.read_csv(S2.S2_METRICS_DIR / 's2_segmentation_thresholds.csv')[['year', 'index', 'method', 'threshold', 'common_sea_ha', 'agree_landsat_same_water_all']])\n"
             "display(pd.read_csv(C.METRICS_DIR / 'edge_detection_evaluation.csv'))\n"
             "display(pd.read_csv(C.METRICS_DIR / 'chain_code_summary.csv'))\n"
             "display(pd.read_csv(C.METRICS_DIR / 'fourier_descriptors_summary.csv'))"),
    ("code", "for fp in [\n"
             "    S2.S2_FIGURES_DIR / 's2_07_threshold_morphology_sea.png',\n"
             "    C.FIGURES_DIR / 'stage7' / '03_edge_vs_contour_overlay.png',\n"
             "    C.FIGURES_DIR / 'stage7' / '04_shoreline_contours_landsat_vs_s2.png',\n"
             "    C.FIGURES_DIR / 'stage7' / '05_chain_code_representation.png',\n"
             "    C.FIGURES_DIR / 'stage7' / '06_fourier_descriptors_reconstruction.png',\n"
             "    C.FIGURES_DIR / 'stage7' / '07_fourier_spectra_and_rmse.png',\n"
             "]:\n"
             "    display(Image(str(fp)))"),
    ("md", "## 4. Tahap 8 — Pengukuran Transek Sentinel-2, Perubahan Luas & Evaluasi Lintas Sensor\n"
           "Membandingkan 103 transek `T000–T102` dan luas valid-bersama 4-citra antara Landsat 8 (`30 m`) dan Sentinel-2 (`10 m` / ef. `20 m`)."),
    ("code", "from src import stage8\n"
             "s8_chk_path = C.METRICS_DIR / 'stage8_validation_checks.csv'\n"
             "if not s8_chk_path.exists():\n"
             "    stage8.run()\n"
             "s8_chk = pd.read_csv(s8_chk_path)\n"
             "s8_sum = json.loads((C.METRICS_DIR / 'stage8_summary.json').read_text(encoding='utf-8'))\n"
             "print('Validasi Tahap 8:', s8_chk.status.value_counts().to_dict())\n"
             "print('Perbandingan transek LS vs S2:', json.dumps(s8_sum['multisensor_transect_comparison'], indent=2))\n"
             "display(pd.read_csv(S2.S2_METRICS_DIR / 's2_transect_sensitivity_2016_2026.csv'))\n"
             "display(pd.read_csv(C.METRICS_DIR / 'multisensor_area_comparison_2016_2026.csv'))\n"
             "display(pd.read_csv(C.METRICS_DIR / 'stage8_uncertainty_budget.csv'))"),
    ("code", "for fp in [\n"
             "    C.FIGURES_DIR / 'stage8' / '01_s2_transects_and_nsm_2016_2026.png',\n"
             "    C.FIGURES_DIR / 'stage8' / '02_s2_change_map_2016_2026.png',\n"
             "    C.FIGURES_DIR / 'stage8' / '03_landsat_vs_sentinel2_transects.png',\n"
             "    C.FIGURES_DIR / 'stage8' / '04_landsat_vs_sentinel2_area_change.png',\n"
             "]:\n"
             "    display(Image(str(fp)))"),
    ("md", "## 5. Interpretasi & Keterbatasan\n"
           "- Pesisir alami Timbulsloko mengalami kemunduran bersih rata-rata (`-315,6 m` Landsat; `-689,8 m` S2) akibat kombinasi penurunan muka tanah, rob, abrasi, dan dinamika tambak (bukan abrasi tunggal).\n"
           "- Penambahan daratan di barat daya (`+1315,0 m` Landsat; `+1134,9 m` S2) didominasi konstruksi tanggul laut / jalan tol Semarang–Demak.\n"
           "- Ketidakpastian posisi garis pantai ~±1 piksel (30 m Landsat; efektif 20 m MNDWI Sentinel-2) serta belum ada kalibrasi datum pasang surut."),
])

nb2b = nb([
    ("md", "# 02b - Alat Bantu Pelabelan Visual Anggota 3 (Lokal & Google Colab)\n"
           "Notebook ini dipakai oleh **Anggota 3 (Muhammad Ridho)** dan tim untuk melakukan pelabelan visual "
           "Land (`0`) vs Water (`1`) pada **200 titik kandidat** untuk tahun **2016 dan 2026**.\n\n"
           "**Aturan wajib:** Jangan menampilkan mask NDWI/MNDWI saat melabeli, dan jangan pernah menyalin rekomendasi AI menjadi label manusia secara otomatis."),
    ("code", SETUP),
    ("md", "## 0. Paket Bukti Validasi Manusia (Tahap 9 — 5 Zona Meragukan)\n"
           "AI menyiapkan 5 hotspot pemeriksaan agar validator tidak harus memeriksa seluruh piksel AOI secara acak."),
    ("code", "from src import stage9_evidence as S9\n"
             "s9_chk_path = C.METRICS_DIR / 'stage9_doubtful_zones_checklist.csv'\n"
             "s9_fig_path = C.FIGURES_DIR / 'stage9' / '01_human_validation_evidence_pack.png'\n"
             "if not s9_chk_path.exists() or not s9_fig_path.exists():\n"
             "    S9.run()\n"
             "display(pd.read_csv(s9_chk_path)[['zone_id', 'title', 'n_items_flagged', 'human_action']])\n"
             "display(Image(str(s9_fig_path)))"),
    ("md", "## 1. Jalankan UI Verifikasi Interaktif (Otomatis Aktif di Google Colab)\n"
           "Di Google Colab (`IN_COLAB == True`), server UI otomatis menyala saat sel dijalankan. Jika iframe memblokir cookie browser, klik tautan `proxyPort` yang tercetak untuk membukanya di tab baru."),
    ("code", "LAUNCH_WEB_UI = IN_COLAB  # Otomatis True di Google Colab; ubah ke True di lokal jika ingin membuka dari sel ini\n"
             "from src import verification_app as VA\n"
             "if LAUNCH_WEB_UI:\n"
             "    VA.start_background_server(port=8765, colab_iframe=True, height=820)\n"
             "else:\n"
             "    print('Mode lokal: ubah LAUNCH_WEB_UI = True di atas, atau jalankan di terminal: python -m src.verification_app')"),
    ("md", "## 2. Inspeksi Zoom Citra Asli Per Titik (Landsat 30 m & Sentinel-2 10 m)\n"
           "Ubah `START_ID` dan `BATCH_SIZE` untuk memeriksa citra asli 2016 dan 2026 tanpa bocoran mask indeks air."),
    ("code", "from src import classification as CL, sentinel2_config as S2\n"
             "import numpy as np, rasterio, matplotlib.pyplot as plt\n\n"
             "lab = pd.read_csv(CL.LABELS_CSV)\n"
             "print('Total kandidat:', len(lab), '| Terisi 2016:', int(lab.label_2016.notna().sum()), '| Terisi 2026:', int(lab.label_2026.notna().sum()))\n\n"
             "START_ID = 1\n"
             "BATCH_SIZE = 2\n"
             "HALF_WIN_M = 750\n\n"
             "def show_point_zoom(point_ids):\n"
             "    sub = lab[lab.point_id.isin(point_ids)]\n"
             "    ls_map, s2_map = {}, {}\n"
             "    for y in C.YEARS:\n"
             "        with rasterio.open(C.preprocessed_path(y)) as s:\n"
             "            ls_map[y] = (s.read(), s.transform)\n"
             "        s2_p = S2.preprocessed_10m_path(y)\n"
             "        if s2_p.exists():\n"
             "            with rasterio.open(s2_p) as s:\n"
             "                s2_map[y] = (s.read(), s.transform)\n"
             "    for _, r in sub.iterrows():\n"
             "        fig, axs = plt.subplots(2, 3, figsize=(14, 8))\n"
             "        for row_i, y in enumerate(C.YEARS):\n"
             "            sr, tr = ls_map[y]\n"
             "            panels = [((2, 1, 0), sr, tr, f'Landsat {y} RGB (30 m)'), ((4, 3, 2), sr, tr, f'Landsat {y} SWIR1-NIR-Red')]\n"
             "            if y in s2_map:\n"
             "                sr2, tr2 = s2_map[y]\n"
             "                panels.append(((2, 1, 0), sr2, tr2, f'Sentinel-2 {y} RGB (10 m)'))\n"
             "            for col_i, (bands, arr, t_arr, ttl) in enumerate(panels):\n"
             "                img = np.dstack([arr[b] for b in bands])\n"
             "                lo, hi = np.nanpercentile(img, (2, 98))\n"
             "                img = np.nan_to_num(np.clip((img - lo) / (hi - lo), 0, 1), nan=1)\n"
             "                ext = [t_arr.c, t_arr.c + t_arr.a * arr.shape[2], t_arr.f + t_arr.e * arr.shape[1], t_arr.f]\n"
             "                axs[row_i, col_i].imshow(img, extent=ext)\n"
             "                axs[row_i, col_i].scatter([r.x], [r.y], s=80, facecolor='none', edgecolor='yellow', lw=1.8)\n"
             "                axs[row_i, col_i].set_xlim(r.x - HALF_WIN_M, r.x + HALF_WIN_M)\n"
             "                axs[row_i, col_i].set_ylim(r.y - HALF_WIN_M, r.y + HALF_WIN_M)\n"
             "                axs[row_i, col_i].set_title(f'ID {int(r.point_id)} ({r.strata}) - {ttl}', fontsize=9)\n"
             "                axs[row_i, col_i].tick_params(labelsize=7)\n"
             "        fig.suptitle(f'point_id={int(r.point_id)} | UTM=({r.x:.1f}, {r.y:.1f}) | label_2016={r.label_2016}, label_2026={r.label_2026}', fontsize=10)\n"
             "        plt.tight_layout(); plt.show()\n\n"
             "show_point_zoom(list(range(START_ID, START_ID + BATCH_SIZE)))"),
    ("md", "## 3. Alternatif Simpan 1 Keputusan dari Python & Backup ke Google Drive\n"
           "Gunakan hanya setelah Anda menginspeksi citra secara visual (bukan otomatis)."),
    ("code", "# Contoh (uncomment setelah inspeksi visual):\n"
             "# VA.record_human_decision(point_id=1, year=2016, decision='WATER', reviewer='Muhammad Ridho', confidence='tinggi')\n"
             "val = CL.validate_labels(pd.read_csv(CL.LABELS_CSV))\n"
             "print(json.dumps(val, indent=2, default=float))\n\n"
             "if IN_COLAB and USE_GOOGLE_DRIVE:\n"
             "    from src import colab_setup\n"
             "    print('Backup Drive:', colab_setup.sync_to_drive(C.ROOT, subdirs=('dataset/labels',)))"),
])

nb3 = nb([
    ("md", "# 03 - Random Forest Daratan/Perairan (Anggota 3: Muhammad Ridho)\n"
           "**Peran Anggota 3:**\n"
           "1. **Audit dataset label** (200 titik kandidat, stack 8 fitur, 85 blok spasial 1 km)\n"
           "2. **Pelabelan visual Land/Water** (2016 & 2026 di `dataset/labels/reference_points.csv`)\n"
           "3. **Training Random Forest** (split spasial / holdout plan bebas leakage)\n"
           "4. **Evaluasi & perbandingan** (confusion matrix, accuracy, precision, recall, F1-score vs `MNDWI > 0` & `Otsu`)\n\n"
           "**Batas metodologi:** Random Forest **hanya** mengklasifikasikan daratan (`0`) vs perairan (`1`); model bukan detektor abrasi langsung."),
    ("code", SETUP),
    ("md", "## Bagian 1 — Audit Dataset Label & Feature Stack (`src.member3_audit`)"),
    ("code", "from src import classification as CL, member3_audit as M3A\n"
             "audit = M3A.audit()\n"
             "print('Status audit fitur Anggota 3:', audit['status'])\n"
             "print('Fitur:', audit['feature_order'])\n"
             "print('Piksel valid 8-kanal:', audit['feature_stack_valid_pixels'])\n"
             "plan = CL.load_holdout_plan(CL.DEFAULT_HOLDOUT_PLAN)\n"
             "print('Holdout plan:', plan.split_role.value_counts().to_dict(), '| Blok TEST:', plan.loc[plan.split_role == 'TEST', 'block_1km'].nunique())"),
    ("md", "## Bagian 2 — Pemeriksaan Kecukupan Label Manusia (`reference_points.csv`)\n"
           "Jika status `BLOCKED`, lengkapi label visual terlebih dahulu melalui `notebooks/02b_labeling_interaktif.ipynb` atau `python -m src.verification_app`."),
    ("code", "lab = pd.read_csv(CL.LABELS_CSV)\n"
             "val = CL.validate_labels(lab)\n"
             "print(json.dumps(val, indent=2, default=float))"),
    ("md", "## Bagian 3 — Training Random Forest Final (Holdout Spasial 1 km)\n"
           "Memakai `CL.DEFAULT_HOLDOUT_PLAN` (`verification_plan.csv`) agar 25 blok uji (106 baris) terpisah spasial dari data latih."),
    ("code", "res = CL.train_and_evaluate(holdout_plan=CL.DEFAULT_HOLDOUT_PLAN)\n"
             "print(json.dumps({k: v for k, v in res.items() if k != 'classification_report'}, indent=2, default=float))"),
    ("md", "## Bagian 4 — Evaluasi Confusion Matrix, Feature Importance & Perbandingan dengan MNDWI serta Otsu\n"
           "Jika training final berstatus `DONE`, tampilkan seluruh metrik, peta prediksi, dan tabel perbandingan metode."),
    ("code", "if res['status'] == 'DONE':\n"
             "    display(Image(str(C.FIGURES_DIR / '11_rf_dashboard_ringkasan.png')))\n"
             "    display(Image(str(C.METRICS_DIR / 'rf_confusion_matrix.png')))\n"
             "    display(Image(str(C.METRICS_DIR / 'rf_feature_importance.png')))\n"
             "    display(Image(str(C.FIGURES_DIR / '10_rf_prediction_comparison.png')))\n"
             "    display(pd.read_csv(C.METRICS_DIR / 'rf_method_comparison.csv'))\n"
             "    display(pd.read_csv(C.METRICS_DIR / 'rf_per_year_test_comparison.csv'))\n"
             "    display(pd.read_csv(C.METRICS_DIR / 'rf_raster_comparison.csv'))\n"
             "    if IN_COLAB and USE_GOOGLE_DRIVE:\n"
             "        from src import colab_setup\n"
             "        colab_setup.sync_to_drive(C.ROOT, subdirs=('dataset/labels', 'outputs'))\n"
             "else:\n"
             "    print('BLOCKED — lengkapi label manusia terlebih dahulu di 02b_labeling_interaktif.ipynb atau verification_app.')"),
    ("md", "## Lampiran Eksploratif (PROVISIONAL — Bukan Hasil Penelitian Final)\n"
           "Bagian di bawah hanya menampilkan hasil eksperimen eksploratif berbasis rekomendasi AI (`AI_PROVISIONAL`) untuk audit teknis pipeline dan verifikasi QA."),
    ("code", "from src import exploratory_rf as ER\n"
             "exp_dir = C.METRICS_DIR / 'EXPLORATORY_PROVISIONAL'\n"
             "summary_path = exp_dir / 'summary.json'\n"
             "if summary_path.exists():\n"
             "    summary = json.loads(summary_path.read_text(encoding='utf-8'))\n"
             "    p = summary['primary_experiment']\n"
             "    print('Status:', p['status'], '| not_final:', p['not_final'])\n"
             "    print('Sampel:', p['n_samples'], '| train/test:', p['n_train'], '/', p['n_test'])\n"
             "    display(pd.read_csv(exp_dir / 'method_comparison_test.csv').query(\"scope == 'all'\")[['method', 'n', 'accuracy', 'balanced_accuracy', 'f1_macro', 'mcc']])\n"
             "qa = ER.validate_outputs()\n"
             "print('QA eksploratif:', qa['status'], f\"{qa['n_pass']}/{qa['n_checks']} pass\")"),
])

nb4 = nb([
    ("md", "# 04 - Ringkasan Akhir, Validasi End-to-End & Presentasi (Tahap 1–12)\n"
           "Notebook sintesis untuk memverifikasi seluruh tahapan proyek **CoastWatch AI** dari akuisisi hingga laporan akhir "
           "pada repository yang sama (lokal & Google Colab).\n\n"
           "**Dokumen laporan & dek presentasi:**\n"
           "- `documentation/stage_8_measurement_and_multisensor_evaluation.md`\n"
           "- `documentation/stage_9_human_validation_pack.md`\n"
           "- `documentation/stage_11_final_report.md`\n"
           "- `documentation/stage_11_presentation_outline.md`"),
    ("code", SETUP),
    ("md", "## Bagian 1 — Audit Kesehatan Seluruh Pipeline (Tahap 1–10)"),
    ("code", "from src import (\n"
             "    sentinel2_config as S2,\n"
             "    sentinel2_validation as S2V,\n"
             "    stage7,\n"
             "    stage8,\n"
             "    stage9_evidence as S9,\n"
             "    member3_audit as M3A,\n"
             "    classification as CL,\n"
             "    verification_app as VA,\n"
             "    exploratory_rf as ER,\n"
             ")\n\n"
             "s2_chk = pd.read_csv(S2.S2_METRICS_DIR / 's2_validation_checks.csv') if (S2.S2_METRICS_DIR / 's2_validation_checks.csv').exists() else S2V.run()\n"
             "s7_chk = pd.read_csv(C.METRICS_DIR / 'stage7_validation_checks.csv') if (C.METRICS_DIR / 'stage7_validation_checks.csv').exists() else stage7.run_validation_checks()\n"
             "s8_chk = pd.read_csv(C.METRICS_DIR / 'stage8_validation_checks.csv') if (C.METRICS_DIR / 'stage8_validation_checks.csv').exists() else pd.DataFrame(stage8.run()['checks'], index=[0])\n"
             "s9_sum = json.loads((C.METRICS_DIR / 'stage9_summary.json').read_text(encoding='utf-8')) if (C.METRICS_DIR / 'stage9_summary.json').exists() else S9.run()\n"
             "m3_aud = M3A.audit()\n"
             "rf_val = CL.validate_labels(pd.read_csv(CL.LABELS_CSV))\n"
             "qa_exp = ER.validate_outputs()\n"
             "store = VA.VerificationStore()\n"
             "try:\n"
             "    vh = store.health()\n"
             "finally:\n"
             "    store.close()\n\n"
             "status_tbl = pd.DataFrame([\n"
             "    {'Tahap': 'Tahap 5–6 (Sentinel-2)', 'Status': 'PASS' if (s2_chk.status == 'FAIL').sum() == 0 else 'FAIL', 'Detail': f\"{(s2_chk.status == 'PASS').sum()}/{len(s2_chk)} cek\"},\n"
             "    {'Tahap': 'Tahap 7 (Edge, Chain Code, Fourier)', 'Status': 'PASS' if (s7_chk.status == 'FAIL').sum() == 0 else 'FAIL', 'Detail': f\"{(s7_chk.status == 'PASS').sum()}/{len(s7_chk)} cek\"},\n"
             "    {'Tahap': 'Tahap 8 (Transek & Luas Multi-Sensor)', 'Status': 'PASS' if (s8_chk.status == 'FAIL').sum() == 0 else 'FAIL', 'Detail': f\"{(s8_chk.status == 'PASS').sum()}/{len(s8_chk)} cek\"},\n"
             "    {'Tahap': 'Tahap 9 (Bukti & Aplikasi Verifikasi)', 'Status': vh['status'], 'Detail': f\"UI {vh['n_pass']}/{vh['n_checks']} | Terisi {rf_val['total_labels_filled']} label\"},\n"
             "    {'Tahap': 'Tahap 10 (Audit Fitur & RF Final)', 'Status': rf_val['status'], 'Detail': f\"Audit fitur={m3_aud['status']} | QA eksploratif={qa_exp['n_pass']}/{qa_exp['n_checks']}\"},\n"
             "])\n"
             "display(status_tbl)"),
    ("md", "## Bagian 2 — Tabel Kuantitatif Akhir Lintas Sensor (Landsat 8 vs Sentinel-2, 2016–2026)"),
    ("code", "s8_sum = json.loads((C.METRICS_DIR / 'stage8_summary.json').read_text(encoding='utf-8'))\n"
             "print('Ringkasan Transek Multi-Sensor:', json.dumps(s8_sum['multisensor_transect_comparison'], indent=2))\n"
             "display(pd.read_csv(S2.S2_METRICS_DIR / 's2_transect_sensitivity_2016_2026.csv'))\n"
             "display(pd.read_csv(C.METRICS_DIR / 'multisensor_area_comparison_2016_2026.csv'))\n"
             "display(pd.read_csv(C.METRICS_DIR / 'chain_code_summary.csv'))\n"
             "display(pd.read_csv(C.METRICS_DIR / 'fourier_descriptors_summary.csv')[['sensor', 'year', 'target', 'energy_ratio_K5', 'energy_ratio_K10', 'energy_ratio_K20']])\n"
             "display(pd.read_csv(C.METRICS_DIR / 'stage8_uncertainty_budget.csv'))"),
    ("md", "## Bagian 3 — Galeri Peta & Grafik Utama (Laporan & Presentasi Tahap 11)"),
    ("code", "for fp in [\n"
             "    C.FIGURES_DIR / 'stage7' / '04_shoreline_contours_landsat_vs_s2.png',\n"
             "    C.FIGURES_DIR / 'stage8' / '01_s2_transects_and_nsm_2016_2026.png',\n"
             "    C.FIGURES_DIR / 'stage8' / '03_landsat_vs_sentinel2_transects.png',\n"
             "    C.FIGURES_DIR / 'stage8' / '04_landsat_vs_sentinel2_area_change.png',\n"
             "    C.FIGURES_DIR / 'stage9' / '01_human_validation_evidence_pack.png',\n"
             "]:\n"
             "    display(Image(str(fp)))"),
    ("md", "## Bagian 4 — Status Pelatihan Random Forest Final (Anggota 3) & Keluaran Laporan"),
    ("code", "eval_path = C.METRICS_DIR / 'rf_evaluation.json'\n"
             "if eval_path.exists():\n"
             "    ev = json.loads(eval_path.read_text(encoding='utf-8'))\n"
             "    print('RF Final DONE! Metrik Uji:', json.dumps(ev.get('metrics_rf_test', {}), indent=2))\n"
             "    if (C.METRICS_DIR / 'rf_method_comparison.csv').exists():\n"
             "        display(pd.read_csv(C.METRICS_DIR / 'rf_method_comparison.csv'))\n"
             "    if (C.FIGURES_DIR / '11_rf_dashboard_ringkasan.png').exists():\n"
             "        display(Image(str(C.FIGURES_DIR / '11_rf_dashboard_ringkasan.png')))\n"
             "    if (C.FIGURES_DIR / '10_rf_prediction_comparison.png').exists():\n"
             "        display(Image(str(C.FIGURES_DIR / '10_rf_prediction_comparison.png')))\n"
             "else:\n"
             "    print('RF Final masih BLOCKED — lengkapi label di 02b_labeling_interaktif.ipynb lalu jalankan 03_random_forest_training.ipynb.')\n"
             "    print('Kekurangan label saat ini:', rf_val['blocking_problems'])\n\n"
             "for doc in ['stage_8_measurement_and_multisensor_evaluation.md', 'stage_9_human_validation_pack.md', 'stage_11_final_report.md', 'stage_11_presentation_outline.md']:\n"
             "    p = C.ROOT / 'documentation' / doc\n"
             "    print('Laporan tersedia:', doc, '|', p.exists(), '| bytes:', p.stat().st_size if p.exists() else 0)"),
])

for name, n in [
    ("01_acquisition_preprocessing", nb1),
    ("02_segmentation_shoreline", nb2),
    ("02b_labeling_interaktif", nb2b),
    ("03_random_forest_training", nb3),
    ("04_ringkasan_akhir_tahap1_12", nb4),
]:
    nbf.write(n, ROOT / "notebooks" / f"{name}.ipynb")
    print("ditulis", name)
