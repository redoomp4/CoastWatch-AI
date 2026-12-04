"""Tahap 7: representasi kontur garis pantai dengan Freeman Chain Code 8-arah dan Fourier Descriptor kompleks.

Menangani dua representasi kontur wajib PCD pada Landsat 8 (30 m) dan Sentinel-2 (grid 10 m):
1. Freeman Chain Code 8-arah dari pelacakan batas diskret Moore-Neighbor pada antarmuka laut-daratan
   yang valid (bebas NoData/tepi raster), lengkap dengan first-difference, shape number, dan verifikasi
   rekonstruksi lossless (galat piksel = 0).
2. Fourier Descriptor kompleks (z = x + iy, FFT, invariansi translasi/skala/rotasi/titik-awal, serta
   rekonstruksi low-pass pada berbagai orde harmonik K).

Penggunaan:
    python -m src.contour_representations
"""
from __future__ import annotations

import json
import math

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio
from scipy import ndimage
from skimage import measure

from . import config as C
from . import sentinel2_config as S2
from . import shoreline

NODATA_U8 = 255
CONTOURS_DIR = C.OUTPUTS_DIR / "contours"

# Konvensi Freeman 8-arah pada koordinat piksel (dr, dc) dengan r ke selatan, c ke timur
FREEMAN_DIRS: dict[int, tuple[int, int]] = {
    0: (0, 1),    # Timur (E)
    1: (-1, 1),   # Timur Laut (NE)
    2: (-1, 0),   # Utara (N)
    3: (-1, -1),  # Barat Laut (NW)
    4: (0, -1),   # Barat (W)
    5: (1, -1),   # Barat Daya (SW)
    6: (1, 0),    # Selatan (S)
    7: (1, 1),    # Tenggara (SE)
}
DELTA_TO_CODE: dict[tuple[int, int], int] = {v: k for k, v in FREEMAN_DIRS.items()}
FREEMAN_NAMES: dict[int, str] = {
    0: "E", 1: "NE", 2: "N", 3: "NW", 4: "W", 5: "SW", 6: "S", 7: "SE",
}
# Urutan 8-tetangga searah jarum jam (setiap langkah berturut-turut bertetangga 4-arah)
CW_RING: list[tuple[int, int]] = [
    (0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1),
]
CW_INDEX: dict[tuple[int, int], int] = {d: i for i, d in enumerate(CW_RING)}

FOURIER_N_POINTS = 512
FOURIER_K_LIST = [1, 2, 3, 5, 10, 20, 32, 64, 128, 256]


# =============================================================================
# 1. FREEMAN 8-DIRECTIONAL CHAIN CODE
# =============================================================================
def _moore_neighbor_loops(sea_mask: np.ndarray) -> list[list[tuple[int, int]]]:
    """Lacak seluruh loop batas 8-terhubung piksel non-laut yang mengapit mask laut (`sea_mask`).

    Dengan mem-pad `sea_mask` 1 piksel bernilai False, setiap pasangan berarah (piksel_non_laut,
    piksel_laut_4tetangga) berada tepat di satu orbit siklus tertutup dalam pemindaian searah
    jarum jam Moore-Neighbor. Mengembalikan daftar koordinat (r, c) pada indeks raster asli.
    """
    H, W = sea_mask.shape
    sea_pad = np.pad(sea_mask.astype(bool), 1, mode="constant", constant_values=False)
    bg_pad = ~sea_pad

    visited_edges: set[tuple[int, int, int, int]] = set()
    loops: list[list[tuple[int, int]]] = []

    # Cari semua piksel bg_pad yang bertetangga 4-arah dengan sea_pad
    cardinals = [(0, 1), (1, 0), (0, -1), (-1, 0)]
    rs, cs = np.where(bg_pad & ndimage.binary_dilation(sea_pad, structure=ndimage.generate_binary_structure(2, 1)))

    for r0, c0 in zip(rs.tolist(), cs.tolist()):
        for dr, dc in cardinals:
            sr0, sc0 = r0 + dr, c0 + dc
            if not (0 <= sr0 < H + 2 and 0 <= sc0 < W + 2) or not sea_pad[sr0, sc0]:
                continue
            start_state = (r0, c0, sr0, sc0)
            if start_state in visited_edges:
                continue

            loop_pad: list[tuple[int, int]] = []
            cur_r, cur_c, bt_r, bt_c = start_state
            while True:
                state = (cur_r, cur_c, bt_r, bt_c)
                if state in visited_edges:
                    break
                visited_edges.add(state)
                loop_pad.append((cur_r - 1, cur_c - 1))

                idx0 = CW_INDEX[(bt_r - cur_r, bt_c - cur_c)]
                prev_r, prev_c = bt_r, bt_c
                found = False
                for step in range(1, 9):
                    ndr, ndc = CW_RING[(idx0 + step) % 8]
                    nr, nc = cur_r + ndr, cur_c + ndc
                    if 0 <= nr < H + 2 and 0 <= nc < W + 2 and bg_pad[nr, nc]:
                        cur_r, cur_c = nr, nc
                        bt_r, bt_c = prev_r, prev_c
                        found = True
                        break
                    prev_r, prev_c = nr, nc
                if not found:
                    break
            if len(loop_pad) >= 2:
                loops.append(loop_pad)
    return loops


def _is_valid_coastal_pixel(r: int, c: int, sea_class: np.ndarray) -> bool:
    H, W = sea_class.shape
    if not (0 < r < H - 1 and 0 < c < W - 1):
        return False
    if sea_class[r, c] != 0:
        return False
    return bool(
        sea_class[r - 1, c] != NODATA_U8
        and sea_class[r + 1, c] != NODATA_U8
        and sea_class[r, c - 1] != NODATA_U8
        and sea_class[r, c + 1] != NODATA_U8
    )


def _split_valid_pixel_chains(loop: list[tuple[int, int]], sea_class: np.ndarray) -> list[tuple[list[tuple[int, int]], bool]]:
    """Pisahkan loop tertutup menjadi segmen valid bebas NoData; pertahankan loop tertutup jika 100% valid."""
    flags = [_is_valid_coastal_pixel(r, c, sea_class) for r, c in loop]
    if all(flags):
        # Tutup loop dengan mengulang titik awal agar kode rantai penuh
        closed = list(loop) + [loop[0]]
        return [(closed, True)]
    if not any(flags):
        return []

    first_bad = flags.index(False)
    rot_pts = loop[first_bad:] + loop[:first_bad]
    rot_flags = flags[first_bad:] + flags[:first_bad]

    chains: list[tuple[list[tuple[int, int]], bool]] = []
    start = None
    for i, ok in enumerate(rot_flags + [False]):
        if ok and start is None:
            start = i
        elif not ok and start is not None:
            seg = rot_pts[start:i]
            if len(seg) >= 2:
                chains.append((seg, False))
            start = None
    return chains


def encode_chain_code(coords_rc: list[tuple[int, int]]) -> list[int]:
    """Konversi urutan piksel 8-terhubung (r, c) menjadi Freeman Chain Code 8-arah (0..7)."""
    codes: list[int] = []
    for (r0, c0), (r1, c1) in zip(coords_rc[:-1], coords_rc[1:]):
        dr, dc = r1 - r0, c1 - c0
        if (dr, dc) == (0, 0):
            continue
        if (dr, dc) not in DELTA_TO_CODE:
            raise ValueError(f"Langkah tidak 8-terhubung: dr={dr}, dc={dc}")
        codes.append(DELTA_TO_CODE[(dr, dc)])
    return codes


def reconstruct_from_chain_code(start_rc: tuple[int, int], codes: list[int]) -> list[tuple[int, int]]:
    """Rekonstruksi tepat koordinat piksel (r, c) dari titik awal + Freeman Chain Code."""
    r, c = int(start_rc[0]), int(start_rc[1])
    pts = [(r, c)]
    for code in codes:
        dr, dc = FREEMAN_DIRS[int(code)]
        r += dr
        c += dc
        pts.append((r, c))
    return pts


def first_difference_code(codes: list[int], is_closed: bool) -> list[int]:
    """First-difference (invariansi rotasi 90 deg pada kisi): selisih arah berurutan mod 8."""
    if not codes:
        return []
    if len(codes) == 1:
        return []
    diffs = [(codes[i] - codes[i - 1]) % 8 for i in range(1, len(codes))]
    if is_closed:
        diffs.insert(0, (codes[0] - codes[-1]) % 8)
    return diffs


def shape_number(diff_codes: list[int]) -> list[int]:
    """Rotasi siklik minimum secara leksikografis dari first-difference (untuk kontur tertutup)."""
    if not diff_codes:
        return []
    n = len(diff_codes)
    best = diff_codes
    for shift in range(1, n):
        cand = diff_codes[shift:] + diff_codes[:shift]
        if cand < best:
            best = cand
    return best


def _directional_entropy(counts: list[int]) -> float:
    tot = sum(counts)
    if tot == 0:
        return 0.0
    probs = np.array([c / tot for c in counts if c > 0], dtype=float)
    return float(-np.sum(probs * np.log2(probs)))


def extract_chain_codes(
    sea_class: np.ndarray,
    transform,
    pixel_size_m: float,
    sensor: str,
    year: int,
    min_length_m: float = 60.0,
) -> dict:
    """Ekstrak dan verifikasi Freeman Chain Code 8-arah dari mask laut (`sea_class`)."""
    sea_mask = sea_class == 1
    loops = _moore_neighbor_loops(sea_mask)

    segments = []
    max_recon_err = 0
    for loop in loops:
        for seg_rc, is_closed in _split_valid_pixel_chains(loop, sea_class):
            # Hapus piksel duplikat berurutan (jika ada), pertahankan titik penutup bila closed
            clean_rc = [seg_rc[0]]
            for pt in seg_rc[1:]:
                if pt != clean_rc[-1]:
                    clean_rc.append(pt)
            if is_closed and clean_rc[-1] != clean_rc[0]:
                clean_rc.append(clean_rc[0])
            if len(clean_rc) < 2:
                continue

            codes = encode_chain_code(clean_rc)
            if not codes:
                continue
            recon = reconstruct_from_chain_code(clean_rc[0], codes)
            err = max(abs(a[0] - b[0]) + abs(a[1] - b[1]) for a, b in zip(clean_rc, recon))
            max_recon_err = max(max_recon_err, err)

            even_steps = sum(1 for c in codes if c % 2 == 0)
            odd_steps = len(codes) - even_steps
            freeman_len = (even_steps + math.sqrt(2.0) * odd_steps) * pixel_size_m
            if freeman_len < min_length_m:
                continue

            r0, c0 = clean_rc[0]
            r1, c1 = clean_rc[-1]
            x0 = transform.c + (c0 + 0.5) * transform.a
            y0 = transform.f + (r0 + 0.5) * transform.e
            x1 = transform.c + (c1 + 0.5) * transform.a
            y1 = transform.f + (r1 + 0.5) * transform.e
            chord_m = 0.0 if is_closed else math.hypot(x1 - x0, y1 - y0)

            diff_c = first_difference_code(codes, is_closed)
            s_num = shape_number(diff_c) if is_closed else []
            dir_counts = [codes.count(d) for d in range(8)]
            n_steps = len(codes)

            segments.append({
                "segment_id": -1,
                "is_closed": bool(is_closed),
                "start_rc": [int(r0), int(c0)],
                "start_xy_m": [round(float(x0), 2), round(float(y0), 2)],
                "n_pixels": int(len(clean_rc)),
                "n_steps": int(n_steps),
                "even_steps": int(even_steps),
                "odd_steps": int(odd_steps),
                "freeman_length_m": round(float(freeman_len), 2),
                "chord_length_m": round(float(chord_m), 2),
                "tortuosity": round(float(freeman_len / chord_m), 3) if chord_m > 0 else np.nan,
                "directional_entropy_bits": round(_directional_entropy(dir_counts), 4),
                "direction_counts": dir_counts,
                "direction_fractions": [round(cnt / n_steps, 4) for cnt in dir_counts],
                "chain_code": codes,
                "first_difference": diff_c,
                "shape_number_preview": s_num[:32],
                "max_reconstruction_pixel_error": int(err),
            })

    segments.sort(key=lambda s: s["freeman_length_m"], reverse=True)
    for idx, s in enumerate(segments):
        s["segment_id"] = idx

    total_counts = [sum(s["direction_counts"][d] for s in segments) for d in range(8)]
    total_steps = sum(total_counts)
    summary = {
        "sensor": sensor,
        "year": year,
        "pixel_size_m": float(pixel_size_m),
        "n_segments": len(segments),
        "n_closed_segments": sum(1 for s in segments if s["is_closed"]),
        "n_open_segments": sum(1 for s in segments if not s["is_closed"]),
        "total_steps": int(total_steps),
        "total_even_steps": int(sum(s["even_steps"] for s in segments)),
        "total_odd_steps": int(sum(s["odd_steps"] for s in segments)),
        "total_freeman_length_m": round(float(sum(s["freeman_length_m"] for s in segments)), 1),
        "longest_segment_m": segments[0]["freeman_length_m"] if segments else 0.0,
        "directional_entropy_bits": round(_directional_entropy(total_counts), 4),
        "direction_counts": total_counts,
        "direction_fractions": [round(c / total_steps, 4) if total_steps else 0.0 for c in total_counts],
        "max_reconstruction_pixel_error": int(max_recon_err),
    }
    return {"summary": summary, "segments": segments}


# =============================================================================
# 2. COMPLEX FOURIER DESCRIPTORS
# =============================================================================
def resample_contour_uniform(xy: np.ndarray, n_points: int, is_closed: bool) -> np.ndarray:
    """Resampling kontur 2D seragam berdasarkan panjang busur Euclidean."""
    pts = np.asarray(xy, dtype="float64")
    if is_closed:
        if not np.allclose(pts[0], pts[-1]):
            pts = np.vstack([pts, pts[0]])
        diffs = np.diff(pts, axis=0)
        seg_len = np.hypot(diffs[:, 0], diffs[:, 1])
        keep = np.concatenate([[True], seg_len > 1e-9])
        pts = pts[keep]
        if len(pts) < 3:
            raise ValueError("Kontur tertutup terlalu pendek untuk di-resample.")
        if not np.allclose(pts[0], pts[-1]):
            pts = np.vstack([pts, pts[0]])
        s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
        t = np.linspace(0.0, s[-1], n_points, endpoint=False)
        return np.column_stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])])

    # Kontur terbuka -> resample ke M = n_points // 2 + 1 lalu lipat balik secara simetris (tanpa loncatan)
    diffs = np.diff(pts, axis=0)
    seg_len = np.hypot(diffs[:, 0], diffs[:, 1])
    keep = np.concatenate([[True], seg_len > 1e-9])
    pts = pts[keep]
    s = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(pts, axis=0).T))])
    m_half = n_points // 2 + 1
    t = np.linspace(0.0, s[-1], m_half, endpoint=True)
    fwd = np.column_stack([np.interp(t, s, pts[:, 0]), np.interp(t, s, pts[:, 1])])
    return np.vstack([fwd, fwd[-2:0:-1]])


def compute_fourier_descriptor(
    xy: np.ndarray,
    is_closed: bool,
    contour_mode: str,
    n_points: int = FOURIER_N_POINTS,
    k_list: list[int] | None = None,
) -> dict:
    """Hitung Fourier Descriptor kompleks z = x + iy, spektrum ternormalisasi, dan rekonstruksi orde K."""
    if k_list is None:
        k_list = list(FOURIER_K_LIST)

    pts_res = resample_contour_uniform(xy, n_points=n_points, is_closed=is_closed)
    z = pts_res[:, 0] + 1j * pts_res[:, 1]
    Z = np.fft.fft(z)
    N = len(z)

    centroid = Z[0] / N
    Z_c = Z.copy()
    Z_c[0] = 0.0
    mags = np.abs(Z_c)
    scale = float(mags[1])
    if scale < 1e-9:
        scale = float(max(mags[1], mags[-1], np.linalg.norm(mags)))
    norm_spec = (mags / scale) if scale > 0 else np.zeros_like(mags)

    # Energi spektral kumulatif (simetris terhadap frekuensi positif & negatif)
    energy_k = np.abs(Z_c) ** 2
    total_energy = float(energy_k.sum())
    half_len = N // 2

    def _energy_ratio(K: int) -> float:
        if total_energy <= 0:
            return 1.0
        keep = np.array([k != 0 and min(k, N - k) <= K for k in range(N)], dtype=bool)
        return float(energy_k[keep].sum() / total_energy)

    # Untuk kurva terbuka yang dilipat simetris, evaluasi RMSE pada paruh maju asli
    eval_slice = slice(None) if is_closed else slice(0, half_len + 1)
    z_ref = z[eval_slice]
    raw_len = float(np.sum(np.hypot(*np.diff(np.asarray(xy, dtype="float64"), axis=0).T)))

    recon_rows = []
    recon_coords = {}
    for K in k_list:
        if K > half_len:
            continue
        Z_lp = np.zeros_like(Z)
        for k in range(N):
            if k == 0 or min(k, N - k) <= K:
                Z_lp[k] = Z[k]
        z_rec = np.fft.ifft(Z_lp)
        err = np.abs(z_rec[eval_slice] - z_ref)
        rmse = float(np.sqrt(np.mean(err ** 2)))
        max_err = float(np.max(err))
        ret_pct = 100.0 * _energy_ratio(K)
        recon_rows.append({
            "K": int(K),
            "rmse_m": round(rmse, 3),
            "max_error_m": round(max_err, 3),
            "retained_energy_pct": round(ret_pct, 4),
        })
        if K in (2, 5, 10, 32, 64):
            pts_k = z_rec[eval_slice]
            recon_coords[str(K)] = {
                "x": np.round(pts_k.real, 2).tolist(),
                "y": np.round(pts_k.imag, 2).tolist(),
            }

    # Sumbu elips fundamental dari harmonik +1 dan -1
    r_pos = float(np.abs(Z[1]) / N)
    r_neg = float(np.abs(Z[-1]) / N)
    semi_major = r_pos + r_neg
    semi_minor = abs(r_pos - r_neg)

    e5 = _energy_ratio(5)
    e10 = _energy_ratio(10)
    e20 = _energy_ratio(20)

    return {
        "contour_mode": contour_mode,
        "is_closed": bool(is_closed),
        "n_points": int(N),
        "raw_vertices": int(len(xy)),
        "contour_length_m": round(raw_len, 1),
        "centroid_xy_m": [round(float(centroid.real), 2), round(float(centroid.imag), 2)],
        "scale_F1": round(scale, 2),
        "fundamental_semi_major_m": round(semi_major, 2),
        "fundamental_semi_minor_m": round(semi_minor, 2),
        "energy_ratio_K5": round(e5, 6),
        "energy_ratio_K10": round(e10, 6),
        "energy_ratio_K20": round(e20, 6),
        "high_freq_roughness_gt10": round(1.0 - e10, 6),
        "normalized_spectrum_pos_1_to_32": [round(float(norm_spec[k]), 6) for k in range(1, 33)],
        "normalized_spectrum_neg_1_to_32": [round(float(norm_spec[N - k]), 6) for k in range(1, 33)],
        "sampled_xy_m": {
            "x": np.round(z_ref.real, 2).tolist(),
            "y": np.round(z_ref.imag, 2).tolist(),
        },
        "reconstructions_by_K": recon_rows,
        "reconstructed_xy_by_K": recon_coords,
    }


def _extract_common_valid_mainland_contour(
    sea_y: np.ndarray,
    sea_2016: np.ndarray,
    sea_2026: np.ndarray,
    transform,
) -> np.ndarray:
    """Ambil kontur tertutup terpanjang dari poligon daratan utama pada domain valid-bersama."""
    common_valid = (sea_2016 != NODATA_U8) & (sea_2026 != NODATA_U8)
    land = ((sea_y == 0) & common_valid).astype("uint8")
    lab = measure.label(land, connectivity=2)
    if lab.max() == 0:
        raise ValueError("Tidak ditemukan poligon daratan valid-bersama.")
    sizes = np.bincount(lab.ravel())
    sizes[0] = 0
    main_land = (lab == sizes.argmax()).astype(float)
    padded = np.pad(main_land, 1, mode="constant", constant_values=0.0)
    contours = measure.find_contours(padded, 0.5)
    # Pilih kontur luar terpanjang
    best = max(contours, key=len)
    r = best[:, 0] - 1.0
    c = best[:, 1] - 1.0
    x, y = shoreline.pixel_to_map(r, c, transform)
    return np.column_stack([x, y])


def run(years=S2.YEARS) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    CONTOURS_DIR.mkdir(parents=True, exist_ok=True)
    C.METRICS_DIR.mkdir(parents=True, exist_ok=True)

    cc_summary_rows = []
    cc_hist_rows = []
    fd_summary_rows = []
    fd_recon_rows = []

    specs = [
        ("landsat", "landsat", 30.0, C.MASKS_DIR, lambda yr: C.SHORELINE_DIR / f"shoreline_{yr}.geojson"),
        ("sentinel2", "s2", 10.0, S2.S2_MASKS_DIR, lambda yr: S2.S2_SHORELINE_DIR / f"s2_shoreline_{yr}.geojson"),
    ]

    for sensor_name, prefix, px_m, mask_dir, shore_fn in specs:
        sea_by_year = {}
        prof_by_year = {}
        for y in years:
            with rasterio.open(mask_dir / f"{prefix}_{y}_MNDWI_zero_sea.tif") as src:
                sea_by_year[y] = src.read(1)
                prof_by_year[y] = src.profile

        for y in years:
            sea_arr = sea_by_year[y]
            prof = prof_by_year[y]

            # 1. Freeman Chain Code
            cc_data = extract_chain_codes(sea_arr, prof["transform"], px_m, sensor_name, y, min_length_m=60.0)
            (CONTOURS_DIR / f"{prefix}_{y}_chain_codes.json").write_text(
                json.dumps(cc_data, indent=2), encoding="utf-8"
            )
            s = cc_data["summary"]
            cc_summary_rows.append({k: v for k, v in s.items() if k not in ("direction_counts", "direction_fractions")})
            for d in range(8):
                cc_hist_rows.append({
                    "sensor": sensor_name,
                    "year": y,
                    "code": d,
                    "direction": FREEMAN_NAMES[d],
                    "count": s["direction_counts"][d],
                    "fraction": s["direction_fractions"][d],
                })

            # 2. Fourier Descriptors (3 target kontur per sensor-tahun)
            sh_gdf = gpd.read_file(shore_fn(y))
            targets: list[tuple[str, np.ndarray, bool, str]] = []

            # (a) Poligon daratan utama tertutup pada domain valid bersama 2016 & 2026
            main_xy = _extract_common_valid_mainland_contour(
                sea_arr, sea_by_year[years[0]], sea_by_year[years[1]], prof["transform"]
            )
            targets.append(("closed_mainland_polygon", main_xy, True, "closed_polygon"))

            # (b) Ring pulau/lepas pantai tertutup terpanjang dari shoreline GeoJSON (jika ada)
            closed_geoms = [
                g for g in sh_gdf.geometry if len(g.coords) >= 4 and np.allclose(g.coords[0], g.coords[-1])
            ]
            if closed_geoms:
                best_closed = max(closed_geoms, key=lambda g: g.length)
                targets.append(("closed_island_ring", np.asarray(best_closed.coords), True, "closed_ring"))

            # (c) Segmen garis pantai terbuka terpanjang (palindrom-retraced agar kontinu periodik)
            open_geoms = [
                g for g in sh_gdf.geometry if not (len(g.coords) >= 4 and np.allclose(g.coords[0], g.coords[-1]))
            ]
            if open_geoms:
                best_open = max(open_geoms, key=lambda g: g.length)
                targets.append(("open_main_shoreline_retraced", np.asarray(best_open.coords), False, "open_retraced"))

            fd_results = {}
            for name, xy_arr, is_cl, mode in targets:
                fd = compute_fourier_descriptor(xy_arr, is_closed=is_cl, contour_mode=mode)
                fd_results[name] = fd
                fd_summary_rows.append({
                    "sensor": sensor_name,
                    "year": y,
                    "target": name,
                    "contour_mode": mode,
                    "is_closed": is_cl,
                    "n_points": fd["n_points"],
                    "raw_vertices": fd["raw_vertices"],
                    "contour_length_m": fd["contour_length_m"],
                    "scale_F1": fd["scale_F1"],
                    "fundamental_semi_major_m": fd["fundamental_semi_major_m"],
                    "fundamental_semi_minor_m": fd["fundamental_semi_minor_m"],
                    "energy_ratio_K5": fd["energy_ratio_K5"],
                    "energy_ratio_K10": fd["energy_ratio_K10"],
                    "energy_ratio_K20": fd["energy_ratio_K20"],
                    "high_freq_roughness_gt10": fd["high_freq_roughness_gt10"],
                })
                for rr in fd["reconstructions_by_K"]:
                    fd_recon_rows.append({
                        "sensor": sensor_name,
                        "year": y,
                        "target": name,
                        "contour_mode": mode,
                        **rr,
                    })

            (CONTOURS_DIR / f"{prefix}_{y}_fourier_descriptors.json").write_text(
                json.dumps({"sensor": sensor_name, "year": y, "targets": fd_results}, indent=2),
                encoding="utf-8",
            )

    cc_sum_df = pd.DataFrame(cc_summary_rows)
    cc_hist_df = pd.DataFrame(cc_hist_rows)
    fd_sum_df = pd.DataFrame(fd_summary_rows)
    fd_rec_df = pd.DataFrame(fd_recon_rows)

    cc_sum_df.to_csv(C.METRICS_DIR / "chain_code_summary.csv", index=False)
    cc_hist_df.to_csv(C.METRICS_DIR / "chain_code_direction_histograms.csv", index=False)
    fd_sum_df.to_csv(C.METRICS_DIR / "fourier_descriptors_summary.csv", index=False)
    fd_rec_df.to_csv(C.METRICS_DIR / "fourier_reconstruction_errors.csv", index=False)
    return cc_sum_df, cc_hist_df, fd_sum_df, fd_rec_df


if __name__ == "__main__":
    pd.set_option("display.width", 220)
    cs, ch, fs, fr = run()
    print("=== RINGKASAN FREEMAN CHAIN CODE 8-ARAH ===")
    print(cs.to_string(index=False))
    print("\n=== RINGKASAN FOURIER DESCRIPTOR ===")
    print(fs.to_string(index=False))
