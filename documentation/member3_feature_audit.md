# Audit Feature Stack & Dataset — Anggota 3

Dihasilkan otomatis oleh `python -m src.member3_audit`. Audit ini memeriksa integritas teknis; bukan validasi ground truth label.

**Status:** `PASS`

## Ringkasan pemeriksaan
| Pemeriksaan | Hasil | Detail |
|---|---|---|
| `input_files_exist` | PASS | Semua input wajib ada. |
| `grid_2016_2026_identical` | PASS | Grid preprocessed: ('EPSG:32649', (30.0, 0.0, 438105.0, 0.0, -30.0, -758295.0), 333, 333). |
| `crs_epsg32649` | PASS | CRS: ['EPSG:32649', 'EPSG:32649'] (target EPSG:32649). |
| `pixel_size_30m` | PASS | Pixel size: [(30.0, 30.0), (30.0, 30.0)]. |
| `raw_preprocessed_grid_same` | PASS | Transform/ukuran/CRS raw dan preprocessed identik (tidak ada resampling). |
| `feature_stack_shape_2016` | PASS | Shape (8, 333, 333), dtype float32. |
| `feature_stack_order_2016` | PASS | Urutan fitur: ['SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B6', 'SR_B7', 'NDWI', 'MNDWI']. |
| `feature_stack_finite_2016` | PASS | Piksel valid (minimal satu kanal finite): 109901. |
| `feature_stack_all8_valid_2016` | PASS | Piksel dengan 8 fitur valid: 109901. |
| `feature_stack_nan_consistent_2016` | PASS | Masker NaN identik di 8 kanal. |
| `feature_stack_no_inf_2016` | PASS | Jumlah Inf: 0. |
| `feature_stack_shape_2026` | PASS | Shape (8, 333, 333), dtype float32. |
| `feature_stack_order_2026` | PASS | Urutan fitur: ['SR_B2', 'SR_B3', 'SR_B4', 'SR_B5', 'SR_B6', 'SR_B7', 'NDWI', 'MNDWI']. |
| `feature_stack_finite_2026` | PASS | Piksel valid (minimal satu kanal finite): 107060. |
| `feature_stack_all8_valid_2026` | PASS | Piksel dengan 8 fitur valid: 107060. |
| `feature_stack_nan_consistent_2026` | PASS | Masker NaN identik di 8 kanal. |
| `feature_stack_no_inf_2026` | PASS | Jumlah Inf: 0. |
| `valid_mask_matches_features_2016` | PASS | Valid mask 109901 vs 8-fit valid 109901; selisih 0 piksel. |
| `index_nan_outside_valid_2016_NDWI` | PASS | NaN indeks di luar valid mask: 0 piksel. |
| `index_nan_outside_valid_2016_MNDWI` | PASS | NaN indeks di luar valid mask: 0 piksel. |
| `valid_mask_matches_features_2026` | PASS | Valid mask 107060 vs 8-fit valid 107060; selisih 0 piksel. |
| `index_nan_outside_valid_2026_NDWI` | PASS | NaN indeks di luar valid mask: 0 piksel. |
| `index_nan_outside_valid_2026_MNDWI` | PASS | NaN indeks di luar valid mask: 0 piksel. |
| `qa_masked_pixels_not_valid_2016` | PASS | Piksel valid yang masih terkena bit QA: 0. |
| `qa_masked_pixels_not_valid_2026` | PASS | Piksel valid yang masih terkena bit QA: 0. |
| `index_recompute_2016_NDWI` | PASS | Max |recomputed-saved| = 0.0; piksel dibandingkan = 109901. |
| `index_recompute_2016_MNDWI` | PASS | Max |recomputed-saved| = 0.0; piksel dibandingkan = 109901. |
| `index_recompute_2026_NDWI` | PASS | Max |recomputed-saved| = 0.0; piksel dibandingkan = 107060. |
| `index_recompute_2026_MNDWI` | PASS | Max |recomputed-saved| = 0.0; piksel dibandingkan = 107060. |
| `candidate_points_200` | PASS | Jumlah titik kandidat: 200. |
| `candidate_ids_unique` | PASS | Duplikasi point_id: 0. |
| `candidate_xy_unique` | PASS | Duplikasi (x,y): 0. |
| `all_candidate_points_valid_2016` | PASS | Titik valid 200/200. |
| `all_candidate_points_valid_2026` | PASS | Titik valid 200/200. |
| `spatial_blocks_1km` | PASS | Jumlah blok spasial 1 km: 85. |

## Masalah

- Tidak ada masalah pemblokir.

## Peringatan

- Tidak ada peringatan.

## Bukti angka

```json
{
  "feature_stack_valid_pixels": {
    "2016": 109901,
    "2026": 107060
  },
  "feature_order": [
    "SR_B2",
    "SR_B3",
    "SR_B4",
    "SR_B5",
    "SR_B6",
    "SR_B7",
    "NDWI",
    "MNDWI"
  ],
  "index_saturation": {
    "2016": {
      "NDWI": {
        "n_valid": 109901,
        "fraction_at_minus1": 0.0001,
        "fraction_at_plus1": 0.6015,
        "min": -1.0,
        "max": 1.0
      },
      "MNDWI": {
        "n_valid": 109901,
        "fraction_at_minus1": 0.0001,
        "fraction_at_plus1": 0.0027,
        "min": -1.0,
        "max": 1.0
      }
    },
    "2026": {
      "NDWI": {
        "n_valid": 107060,
        "fraction_at_minus1": 0.0,
        "fraction_at_plus1": 0.5322,
        "min": -1.0,
        "max": 1.0
      },
      "MNDWI": {
        "n_valid": 107060,
        "fraction_at_minus1": 0.0,
        "fraction_at_plus1": 0.0002,
        "min": -1.0,
        "max": 1.0
      }
    }
  },
  "qa_masking": {
    "2016": {
      "pixels_in_aoi": 109958,
      "masked_fill": 0,
      "masked_dilated_cloud": 0,
      "masked_cirrus": 0,
      "masked_cloud": 17,
      "masked_cloud_shadow": 0,
      "valid_pixels": 109901,
      "valid_fraction_of_raster": 0.9911
    },
    "2026": {
      "pixels_in_aoi": 109958,
      "masked_fill": 0,
      "masked_dilated_cloud": 1486,
      "masked_cirrus": 0,
      "masked_cloud": 583,
      "masked_cloud_shadow": 1566,
      "valid_pixels": 107060,
      "valid_fraction_of_raster": 0.9655
    }
  }
}
```
