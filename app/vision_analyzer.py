from __future__ import annotations

import math
import uuid
from dataclasses import dataclass
from typing import Any, Literal

import cv2
import numpy as np

from app.knowledge_base import CAT_MOODS, CONTEXT_OVERRIDES, DOG_MOODS, build_evidence
from app.media_io import SampledFrame
from app.schemas import (
    AudioAnalysisResponse,
    CueItem,
    FrameAnalysis,
    FrameInfo,
    FramePoints,
    KeyframeMarker,
    MediaAnalysisResponse,
    TimelineEvent,
)

_CAT_CASCADE_EXT = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalcatface_extended.xml")
_CAT_CASCADE_BASE = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_frontalcatface.xml")


@dataclass
class _DetectionResult:
    detected: bool
    bbox: list[float]  # [x, y, w, h] normalized
    points: FramePoints
    info: FrameInfo
    signals: dict[str, Any]
    cat_score: float
    dog_score: float
    face_conf: float


def _clamp01(v: float) -> float:
    return float(max(0.0, min(1.0, v)))


def _pt(x: float, y: float, conf: float) -> list[float]:
    return [round(_clamp01(x), 4), round(_clamp01(y), 4), round(_clamp01(conf), 3)]


def _rotate_image(gray: np.ndarray, angle_deg: float) -> tuple[np.ndarray, np.ndarray]:
    h, w = gray.shape[:2]
    center = (w / 2.0, h / 2.0)
    mat = cv2.getRotationMatrix2D(center, angle_deg, 1.0)
    rotated = cv2.warpAffine(gray, mat, (w, h), flags=cv2.INTER_LINEAR, borderMode=cv2.BORDER_REPLICATE)
    inv_mat = cv2.invertAffineTransform(mat)
    return rotated, inv_mat


def _detect_haar_cat(gray_eq: np.ndarray) -> tuple[tuple[int, int, int, int] | None, float]:
    h, w = gray_eq.shape[:2]
    min_sz = max(36, int(min(h, w) * 0.12))
    best_box: tuple[int, int, int, int] | None = None
    best_score = 0.0

    for angle in (0.0, -14.0, 14.0):
        if angle == 0.0:
            img_test = gray_eq
            inv_mat = None
        else:
            img_test, inv_mat = _rotate_image(gray_eq, angle)

        for cascade, weight in ((_CAT_CASCADE_EXT, 1.0), (_CAT_CASCADE_BASE, 0.88)):
            if cascade.empty():
                continue
            boxes = cascade.detectMultiScale(
                img_test,
                scaleFactor=1.05,
                minNeighbors=3,
                minSize=(min_sz, min_sz),
            )
            for (bx, by, bw, bh) in boxes:
                area_ratio = (bw * bh) / float(w * h)
                if area_ratio < 0.045:
                    continue
                if inv_mat is not None:
                    cx, cy = bx + bw * 0.5, by + bh * 0.5
                    orig_pt = inv_mat @ np.array([cx, cy, 1.0])
                    ox = int(max(0, orig_pt[0] - bw * 0.5))
                    oy = int(max(0, orig_pt[1] - bh * 0.5))
                    box = (ox, oy, int(min(bw, w - ox)), int(min(bh, h - oy)))
                else:
                    box = (int(bx), int(by), int(bw), int(bh))
                # Verify bilateral symmetry inside candidate Haar box to filter ear/collar false positives
                roi_h = gray_eq[box[1] : box[1] + box[3], box[0] : box[0] + box[2]]
                sym = 0.5
                if roi_h.shape[1] >= 16 and roi_h.shape[0] >= 16:
                    half = roi_h.shape[1] // 2
                    l_side = roi_h[:, :half].astype(np.float32)
                    r_side = roi_h[:, roi_h.shape[1] - half :][:, ::-1].astype(np.float32)
                    c = np.corrcoef(l_side.ravel(), r_side.ravel())[0, 1]
                    if not np.isnan(c):
                        sym = float(np.clip(0.5 + 0.5 * c, 0.0, 1.0))
                if sym < 0.58:
                    continue
                score = weight * (0.55 + 0.25 * min(1.0, area_ratio / 0.22) + 0.20 * sym)
                if angle == 0.0:
                    score += 0.06
                if score > best_score:
                    best_score = score
                    best_box = box

    return best_box, float(min(0.95, best_score))


def _salient_foreground_box(rgb: np.ndarray, gray: np.ndarray) -> tuple[tuple[int, int, int, int], float]:
    """Locate primary subject region via Sobel gradient density + contrast saliency."""
    h, w = gray.shape[:2]
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad = cv2.magnitude(gx, gy)
    mean_grad = float(np.mean(grad))

    # Color contrast relative to image border
    border = np.concatenate(
        [
            rgb[0:max(2, h // 16), :, :].reshape(-1, 3),
            rgb[max(0, h - h // 16) :, :, :].reshape(-1, 3),
            rgb[:, 0:max(2, w // 16), :].reshape(-1, 3),
            rgb[:, max(0, w - w // 16) :, :].reshape(-1, 3),
        ],
        axis=0,
    )
    bg_med = np.median(border, axis=0)
    color_dist = np.linalg.norm(rgb.astype(np.float32) - bg_med[None, None, :], axis=2)

    sal = 0.55 * (grad / (np.max(grad) + 1e-6)) + 0.45 * (color_dist / (np.max(color_dist) + 1e-6))
    sal_blur = cv2.GaussianBlur(sal, (0, 0), sigmaX=max(5.0, min(w, h) * 0.03))

    # Center prior mildly favors portraits over corners
    yy, xx = np.mgrid[0:h, 0:w]
    center_prior = np.exp(-(((xx - w * 0.5) / (w * 0.48)) ** 2 + ((yy - h * 0.45) / (h * 0.48)) ** 2))
    weighted = sal_blur * (0.6 + 0.4 * center_prior)

    thresh = float(np.percentile(weighted, 68))
    mask = (weighted >= thresh).astype(np.uint8)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (max(5, w // 32), max(5, h // 32)))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask)
    best_area = 0
    best_bbox = (int(w * 0.15), int(h * 0.1), int(w * 0.7), int(h * 0.75))
    for lbl in range(1, num_labels):
        x, y, bw, bh, area = stats[lbl]
        if area > best_area and bw >= w * 0.14 and bh >= h * 0.14:
            best_area = area
            best_bbox = (int(x), int(y), int(bw), int(bh))

    # Concentration ratio: salient region energy vs whole image
    fg_concentration = float(np.mean(sal_blur[best_bbox[1] : best_bbox[1] + best_bbox[3], best_bbox[0] : best_bbox[0] + best_bbox[2]]) / (np.mean(sal_blur) + 1e-6))
    return best_bbox, min(1.0, mean_grad / 15.0) * min(1.0, fg_concentration / 1.25)


def _find_eye_pair_and_nose(
    gray: np.ndarray,
    rgb: np.ndarray,
    search_box: tuple[int, int, int, int],
    haar_box: tuple[int, int, int, int] | None,
) -> dict[str, Any] | None:
    h, w = gray.shape[:2]
    sx, sy, sw, sh = search_box
    if sw < 28 or sh < 28:
        return None

    roi_g = gray[sy : sy + sh, sx : sx + sw]
    roi_blur = cv2.GaussianBlur(roi_g, (5, 5), 0)

    # Adaptive dark-blob detection for pupils/irises inside upper-mid 72% of search box
    upper_h = max(16, int(sh * 0.72))
    upper = roi_blur[:upper_h, :].astype(np.float32)
    local_mean = cv2.GaussianBlur(upper, (0, 0), sigmaX=max(8.0, sw * 0.11))
    darkness = local_mean - upper
    dark_thresh = max(10.0, float(np.percentile(darkness, 82)))
    dark_mask = (darkness >= dark_thresh).astype(np.uint8)

    # Preserve narrow feline slit pupils while merging fragmented iris/lash pixels
    k_close = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3))
    dark_mask = cv2.morphologyEx(dark_mask, cv2.MORPH_CLOSE, k_close)
    num_lbl, _, stats, centroids = cv2.connectedComponentsWithStats(dark_mask)

    candidates: list[tuple[float, float, float, float]] = []  # (gx, gy, area, darkness_peak)
    min_blob_area = max(4.0, (sw * sh) * 0.00025)
    max_blob_area = (sw * sh) * 0.075
    for lbl in range(1, num_lbl):
        bx, by, bw, bh, area = stats[lbl]
        if area < min_blob_area or area > max_blob_area:
            continue
        aspect = bw / max(1.0, float(bh))
        if aspect < 0.35 or aspect > 3.2:
            continue
        cx, cy = float(centroids[lbl][0]), float(centroids[lbl][1])
        # Avoid extreme outer corners of ROI
        if cx < sw * 0.08 or cx > sw * 0.92 or cy < sh * 0.08:
            continue
        peak_d = float(np.max(darkness[by : by + bh, bx : bx + bw]))
        candidates.append((sx + cx, sy + cy, float(area), peak_d))

    best_candidate: dict[str, Any] | None = None
    best_score = 0.0

    # If Haar cat face box was found, prefer symmetric eye pairs inside the expected eye band (24%-58% of haar_box height)
    if haar_box is not None:
        hx, hy, hw, hh = haar_box
        ex_r = hx + hw * 0.32
        ex_l = hx + hw * 0.68
        ey = hy + hh * 0.42
        nx = hx + hw * 0.50
        ny = hy + hh * 0.59
        span_px = ex_l - ex_r

        def _refine_iris_or_pupil(px: float, py: float, rad: int) -> tuple[float, float]:
            x0, x1_r = max(0, int(px - rad)), min(w, int(px + rad + 1))
            y0, y1_r = max(0, int(py - rad * 0.80)), min(h, int(py + rad * 0.80 + 1))
            if x1_r <= x0 + 2 or y1_r <= y0 + 2:
                return px, py
            patch = cv2.GaussianBlur(gray[y0:y1_r, x0:x1_r], (3, 3), 0).astype(np.float32)
            local_bg = cv2.GaussianBlur(patch, (0, 0), sigmaX=max(3.0, rad * 0.5))
            score_map = (local_bg - patch) + 0.35 * (255.0 - patch)
            iy, ix = np.unravel_index(np.argmax(score_map), score_map.shape)
            return float(x0 + ix), float(y0 + iy)

        rad = max(5, int(span_px * 0.16))
        rx, ry = _refine_iris_or_pupil(ex_r, ey, rad)
        lx, ly = _refine_iris_or_pupil(ex_l, ey, rad)

        # Refine nose: check for large black dog nose pad first; otherwise keep cat nose in [0.25..0.66]*span
        eye_mid_x = 0.5 * (rx + lx)
        eye_mid_y = 0.5 * (ry + ly)
        nx0 = max(0, int(eye_mid_x - span_px * 0.22))
        nx1 = min(w, int(eye_mid_x + span_px * 0.22))
        ny0 = max(0, int(eye_mid_y + span_px * 0.25))
        ny1_wide = min(h, int(eye_mid_y + span_px * 1.05))
        ny1_cat = min(h, int(eye_mid_y + span_px * 0.66))
        nx_ref, ny_ref = eye_mid_x, eye_mid_y + span_px * 0.48

        found_big_black_nose = False
        if nx1 > nx0 + 4 and ny1_wide > ny0 + 4:
            wide_patch = cv2.GaussianBlur(gray[ny0:ny1_wide, nx0:nx1], (5, 5), 0)
            black_mask = (wide_patch < 48).astype(np.uint8)
            n_lbl, _, n_stats, n_cent = cv2.connectedComponentsWithStats(black_mask)
            best_area = 0
            for lbl in range(1, n_lbl):
                area = int(n_stats[lbl, cv2.CC_STAT_AREA])
                if area > best_area:
                    best_area = area
                    cx_n, cy_n = float(n_cent[lbl][0]), float(n_cent[lbl][1])
            # A dog nose pad is substantially larger than a cat's tiny nostril slits/mouth line
            if best_area >= max(45, int(0.14 * (span_px ** 2))):
                nx_ref = float(nx0 + cx_n)
                ny_ref = float(ny0 + cy_n)
                found_big_black_nose = True

        if not found_big_black_nose and nx1 > nx0 + 4 and ny1_cat > ny0 + 4:
            npatch = cv2.GaussianBlur(gray[ny0:ny1_cat, nx0:nx1], (5, 5), 0).astype(np.float32)
            # Combine darkness and reddish-pink nose tint so orange/pink cat noses win over fur
            npatch_rgb = rgb[ny0:ny1_cat, nx0:nx1].astype(np.float32)
            nose_warmth = np.maximum(0.0, npatch_rgb[:, :, 0] - 0.5 * (npatch_rgb[:, :, 1] + npatch_rgb[:, :, 2]))
            xx_n = np.linspace(-1.0, 1.0, npatch.shape[1])[None, :]
            n_score = ((255.0 - npatch) + 1.5 * nose_warmth) * (1.0 - 0.35 * (xx_n ** 2))
            iy, ix = np.unravel_index(np.argmax(n_score), npatch.shape)
            nx_ref, ny_ref = float(nx0 + ix), float(ny0 + iy)

        actual_span = math.hypot(lx - rx, ly - ry)
        if rx < lx and ny_ref > max(ry, ly) and abs(ly - ry) / max(1.0, lx - rx) < 0.35 and 0.03 <= actual_span / float(w) <= 0.78:
            return {
                "eyeR": (rx, ry),
                "eyeL": (lx, ly),
                "nose": (nx_ref, ny_ref),
                "span_px": actual_span,
                "score": 0.84,
                "sym_score": 0.82,
                "nose_contrast": 0.72,
            }

    # Evaluate eye pairs (eyeR is viewer-left x1 < viewer-right x2)
    for i in range(len(candidates)):
        for j in range(i + 1, len(candidates)):
            c1, c2 = candidates[i], candidates[j]
            if c1[0] > c2[0]:
                c1, c2 = c2, c1
            x1, y1, a1, d1 = c1
            x2, y2, a2, d2 = c2
            dx = x2 - x1
            dy = y2 - y1
            span_px = math.hypot(dx, dy)
            span_norm = span_px / float(w)
            if span_norm < 0.05 or span_norm > 0.65:
                continue
            if abs(dy) / max(dx, 1.0) > 0.42:
                continue
            # Eye pairs should sit in upper/middle portrait region, not bottom collar
            if 0.5 * (y1 + y2) > h * 0.78:
                continue

            area_ratio = min(a1, a2) / max(a1, a2)
            if area_ratio < 0.25:
                continue

            eye_mid_x = 0.5 * (x1 + x2)
            eye_mid_y = 0.5 * (y1 + y2)

            # Look for dark/salient nose below eye axis
            nose_y_min = int(max(0, eye_mid_y + span_px * 0.24))
            nose_y_max = int(min(h, eye_mid_y + span_px * 1.18))
            nose_x_min = int(max(0, eye_mid_x - span_px * 0.45))
            nose_x_max = int(min(w, eye_mid_x + span_px * 0.45))
            if nose_y_max <= nose_y_min + 4 or nose_x_max <= nose_x_min + 4:
                continue

            nose_patch = gray[nose_y_min:nose_y_max, nose_x_min:nose_x_max].astype(np.float32)
            # Nose is typically darker than surrounding muzzle OR has pink/dark contrast
            nose_inv = (np.max(nose_patch) - nose_patch)
            # Prefer horizontally centered nose
            nx_rel = np.linspace(-1.0, 1.0, nose_patch.shape[1])[None, :]
            nose_score_map = nose_inv * (1.0 - 0.35 * (nx_rel ** 2))
            ny_off, nx_off = np.unravel_index(np.argmax(nose_score_map), nose_score_map.shape)
            nose_x = float(nose_x_min + nx_off)
            nose_y = float(nose_y_min + ny_off)
            nose_contrast = float(nose_inv[ny_off, nx_off]) / max(25.0, float(np.std(nose_patch) * 2.0 + 20.0))

            # Horizontal facial symmetry around eye_mid_x
            sym_w = int(min(eye_mid_x, w - eye_mid_x, span_px * 0.9))
            sym_h_top = int(max(0, eye_mid_y - span_px * 0.45))
            sym_h_bot = int(min(h, eye_mid_y + span_px * 0.75))
            sym_score = 0.45
            if sym_w >= 8 and sym_h_bot > sym_h_top + 8:
                left_patch = gray[sym_h_top:sym_h_bot, int(eye_mid_x - sym_w) : int(eye_mid_x)].astype(np.float32)
                right_patch = gray[sym_h_top:sym_h_bot, int(eye_mid_x) : int(eye_mid_x + sym_w)][:, ::-1].astype(np.float32)
                if left_patch.shape == right_patch.shape and left_patch.size > 0:
                    corr = np.corrcoef(left_patch.ravel(), right_patch.ravel())[0, 1]
                    if not np.isnan(corr):
                        sym_score = float(np.clip(0.5 + 0.5 * corr, 0.0, 1.0))

            haar_bonus = 0.0
            if haar_box is not None:
                hx, hy, hw, hh = haar_box
                if hx <= x1 <= hx + hw and hx <= x2 <= hx + hw and hy <= eye_mid_y <= hy + hh:
                    haar_bonus = 0.25

            score = (
                0.28 * min(1.0, (d1 + d2) / 90.0)
                + 0.22 * area_ratio
                + 0.24 * sym_score
                + 0.18 * min(1.0, nose_contrast)
                + haar_bonus
            )
            if score > best_score:
                best_score = score
                best_candidate = {
                    "eyeR": (x1, y1),
                    "eyeL": (x2, y2),
                    "nose": (nose_x, nose_y),
                    "span_px": span_px,
                    "score": score,
                    "sym_score": sym_score,
                    "nose_contrast": nose_contrast,
                }

    # If Haar cat cascade succeeded strongly even if one eye blob wasn't paired, synthesize anatomical prior & refine locally
    if (best_candidate is None or best_score < 0.48) and haar_box is not None:
        hx, hy, hw, hh = haar_box
        ex_r = hx + hw * 0.31
        ex_l = hx + hw * 0.69
        ey = hy + hh * 0.43
        nx = hx + hw * 0.50
        ny = hy + hh * 0.68
        span_px = ex_l - ex_r
        if 0.03 <= span_px / float(w) <= 0.78:
            # Refine each eye center locally to darkest pixel in small window
            def _refine_dark(px: float, py: float, rad: int) -> tuple[float, float]:
                x0, x1_r = max(0, int(px - rad)), min(w, int(px + rad + 1))
                y0, y1_r = max(0, int(py - rad)), min(h, int(py + rad + 1))
                if x1_r <= x0 or y1_r <= y0:
                    return px, py
                patch = cv2.GaussianBlur(gray[y0:y1_r, x0:x1_r], (5, 5), 0)
                iy, ix = np.unravel_index(np.argmin(patch), patch.shape)
                return float(x0 + ix), float(y0 + iy)

            rad = max(4, int(span_px * 0.18))
            rx, ry = _refine_dark(ex_r, ey, rad)
            lx, ly = _refine_dark(ex_l, ey, rad)
            nx_ref, ny_ref = _refine_dark(nx, ny, rad)
            if rx < lx and ny_ref > max(ry, ly):
                return {
                    "eyeR": (rx, ry),
                    "eyeL": (lx, ly),
                    "nose": (nx_ref, ny_ref),
                    "span_px": math.hypot(lx - rx, ly - ry),
                    "score": 0.68,
                    "sym_score": 0.72,
                    "nose_contrast": 0.65,
                }

    return best_candidate


def _estimate_ear_and_mouth_metrics(
    gray: np.ndarray,
    rgb: np.ndarray,
    cand: dict[str, Any],
    haar_box: tuple[int, int, int, int] | None,
) -> dict[str, Any]:
    h, w = gray.shape[:2]
    rx, ry = cand["eyeR"]
    lx, ly = cand["eyeL"]
    nx, ny = cand["nose"]
    span = max(12.0, cand["span_px"])

    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    grad = cv2.magnitude(gx, gy)

    # Locate ear tips above or beside each eye using gradient energy peaks
    def _find_ear_side(eye_x: float, eye_y: float, side: int) -> tuple[tuple[float, float], tuple[float, float], tuple[float, float], float, float]:
        # side: -1 for right viewer-left (earR), +1 for left viewer-right (earL)
        bx = float(np.clip(eye_x + side * span * 0.16, 2, w - 3))
        by = float(np.clip(eye_y - span * 0.42, 2, h - 3))

        # Search arc above/outer from eye for strong ear tip gradient
        sx0 = int(max(0, eye_x + (side * span * 0.95 if side < 0 else -span * 0.10)))
        sx1 = int(min(w, eye_x + (span * 0.10 if side < 0 else span * 0.95)))
        if sx1 <= sx0 + 4:
            sx0, sx1 = max(0, int(bx - span * 0.4)), min(w, int(bx + span * 0.4))
        sy0 = int(max(0, eye_y - span * 1.45))
        sy1 = int(min(h, eye_y - span * 0.15))

        tip_x, tip_y = float(np.clip(eye_x + side * span * 0.52, 2, w - 3)), float(np.clip(eye_y - span * 1.05, 2, h - 3))
        ear_edge_strength = 0.0
        if sy1 > sy0 + 4 and sx1 > sx0 + 4:
            patch = grad[sy0:sy1, sx0:sx1]
            # Smooth slightly and look for highest gradient cluster toward outer-upper ear contour
            patch_s = cv2.GaussianBlur(patch, (5, 5), 0)
            iy, ix = np.unravel_index(np.argmax(patch_s), patch_s.shape)
            cand_x = float(sx0 + ix)
            cand_y = float(sy0 + iy)
            ear_edge_strength = float(patch_s[iy, ix]) / max(15.0, float(np.mean(grad) + 8.0))
            if ear_edge_strength > 0.7:
                tip_x = 0.55 * cand_x + 0.45 * tip_x
                tip_y = 0.55 * cand_y + 0.45 * tip_y

        mid_x = 0.5 * (bx + tip_x) + side * span * 0.08
        mid_y = 0.5 * (by + tip_y)
        # Angle from vertical upright (0 = straight up, positive = splayed outward)
        vx = (tip_x - bx) * side
        vy = max(1.0, by - tip_y)
        angle_deg = float(math.degrees(math.atan2(vx, vy)))
        return (tip_x, tip_y), (bx, by), (mid_x, mid_y), angle_deg, ear_edge_strength

    earR, baseR, midR, ear_angle_R, ear_edge_R = _find_ear_side(rx, ry, -1)
    earL, baseL, midL, ear_angle_L, ear_edge_L = _find_ear_side(lx, ly, +1)

    # Eye aperture: height of dark iris/palpebral fissure relative to span
    def _eye_aperture_one(ex: float, ey: float) -> float:
        rw = max(5, int(span * 0.24))
        rh = max(5, int(span * 0.22))
        x0, x1 = max(0, int(ex - rw)), min(w, int(ex + rw + 1))
        y0, y1 = max(0, int(ey - rh)), min(h, int(ey + rh + 1))
        if x1 <= x0 + 2 or y1 <= y0 + 2:
            return 0.40
        patch = gray[y0:y1, x0:x1].astype(np.float32)
        dark_mask = patch < (np.mean(patch) - 0.55 * np.std(patch))
        col_heights = np.sum(dark_mask, axis=0)
        p80_h = float(np.percentile(col_heights, 80))
        return float(np.clip(p80_h / max(span * 0.36, 1.0), 0.14, 0.72))

    eye_ap = 0.5 * (_eye_aperture_one(rx, ry) + _eye_aperture_one(lx, ly))

    # Mouth open & location below nose (contiguous scan stops at bright chin fur so background/pillow is excluded)
    mx0 = int(max(0, nx - span * 0.32))
    mx1 = int(min(w, nx + span * 0.32))
    my0 = int(min(h - 4, ny + span * 0.16))
    my1 = int(min(h, ny + span * 1.85))
    mouth_x = nx
    mouth_y = min(h - 2.0, ny + span * 0.32)
    mouth_open = 0.06
    if my1 > my0 + 4 and mx1 > mx0 + 4:
        m_gray = gray[my0:my1, mx0:mx1].astype(np.float32)
        m_rgb = rgb[my0:my1, mx0:mx1].astype(np.float32)
        # Real pink tongue has magenta-pink hue (R > G + 16 and B >= G - 10), unlike warm-lit yellow/orange fur (B << G)
        pink_tongue = (
            (m_rgb[:, :, 0] > m_rgb[:, :, 1] + 16.0)
            & (m_rgb[:, :, 2] >= m_rgb[:, :, 1] - 10.0)
            & (m_rgb[:, :, 0] > 78.0)
        )
        row_pink = np.mean(pink_tongue, axis=1)
        row_dark = np.mean(m_gray < 46.0, axis=1)
        row_mean_g = np.mean(m_gray, axis=1)

        # Find start of oral cavity in upper lip zone [0 .. 0.48 * total]
        upper_lim = max(4, int(len(row_pink) * 0.48))
        oral_rows: list[int] = []
        started = False
        fur_gap = 0
        for r_idx in range(len(row_pink)):
            # Require either visible pink tongue OR dark gap enclosed under bright upper muzzle (not dark background)
            is_oral = (row_pink[r_idx] > 0.14) or (row_dark[r_idx] > 0.28 and row_mean_g[0] > 75.0)
            if not started:
                if r_idx >= upper_lim:
                    break
                if is_oral:
                    started = True
                    oral_rows.append(r_idx)
            else:
                if is_oral:
                    oral_rows.append(r_idx)
                    fur_gap = 0
                else:
                    fur_gap += 1
                    if fur_gap >= 2:
                        break

        pink_rows = int(np.sum(row_pink[oral_rows] > 0.14)) if oral_rows else 0
        if len(oral_rows) >= 3:
            mouth_open = float(np.clip(len(oral_rows) / max(span * 0.72, 1.0), 0.06, 0.85))
            mouth_y = float(my0 + np.mean(oral_rows))
        else:
            pink_rows = 0
    else:
        pink_rows = 0

    # Nose darkness & snout ratio for cat vs dog estimation
    snout_ratio = (ny - 0.5 * (ry + ly)) / span
    nose_r = max(4, int(span * 0.20))
    npatch_dark = gray[max(0, int(ny - nose_r)) : min(h, int(ny + nose_r)), max(0, int(nx - nose_r)) : min(w, int(nx + nose_r))]
    black_nose_frac = float(np.mean(npatch_dark < 55)) if npatch_dark.size > 0 else 0.0
    pink_tongue_ratio = pink_rows / max(span, 1.0)

    avg_ear_upright = 0.5 * (ear_edge_R + ear_edge_L)
    cat_score = 0.45
    dog_score = 0.45
    if haar_box is not None:
        cat_score += 0.42
    if snout_ratio >= 0.85:
        dog_score += 0.55
    elif 0.20 <= snout_ratio <= 0.72 and black_nose_frac < 0.65:
        cat_score += 0.20
    if black_nose_frac >= 0.70:
        dog_score += 0.75
    elif black_nose_frac >= 0.48 and snout_ratio >= 0.65:
        dog_score += 0.35
    if pink_tongue_ratio >= 0.22:
        dog_score += 0.38
    if avg_ear_upright > 1.35 and abs(ear_angle_R) < 35 and abs(ear_angle_L) < 35 and black_nose_frac < 0.65:
        cat_score += 0.10

    # Face bounding box around landmarks
    all_x = [rx, lx, nx, earR[0], earL[0], mouth_x]
    all_y = [ry, ly, ny, earR[1], earL[1], mouth_y]
    pad_x = span * 0.55
    pad_y_top = span * 0.35
    pad_y_bot = span * 0.55
    bx0 = max(0.0, min(all_x) - pad_x)
    bx1 = min(float(w), max(all_x) + pad_x)
    by0 = max(0.0, min(all_y) - pad_y_top)
    by1 = min(float(h), max(all_y) + pad_y_bot)

    tilt_deg = float(math.degrees(math.atan2(ly - ry, max(1.0, lx - rx))))
    tilt_deg = float(np.clip(tilt_deg, -45.0, 45.0))
    eye_mid_x = 0.5 * (rx + lx)
    turn_val = float(np.clip((nx - eye_mid_x) / span, -1.0, 1.0))

    span_norm = span / float(w)
    scale_ratio = ((bx1 - bx0) * (by1 - by0)) / float(w * h)

    # Geometric sanity gate
    valid_geom = (
        rx < lx
        and ny > max(ry, ly) - 2.0
        and 0.03 <= span_norm <= 0.78
        and cand["score"] >= 0.44
    )

    conf = float(np.clip(cand["score"], 0.0, 0.96))
    points = FramePoints(
        eyeR=_pt(rx / w, ry / h, conf),
        eyeL=_pt(lx / w, ly / h, conf),
        nose=_pt(nx / w, ny / h, conf * 0.96),
        earR=_pt(earR[0] / w, earR[1] / h, conf * 0.86),
        baseR=_pt(baseR[0] / w, baseR[1] / h, conf * 0.86),
        midR=_pt(midR[0] / w, midR[1] / h, conf * 0.84),
        earL=_pt(earL[0] / w, earL[1] / h, conf * 0.86),
        baseL=_pt(baseL[0] / w, baseL[1] / h, conf * 0.86),
        midL=_pt(midL[0] / w, midL[1] / h, conf * 0.84),
        mouth=_pt(mouth_x / w, mouth_y / h, conf * 0.82),
    )

    info = FrameInfo(
        tilt=round(tilt_deg, 2),
        turn=round(turn_val, 3),
        ears=[round(ear_angle_R, 2), round(ear_angle_L, 2)],
        span=round(span_norm, 4),
        eye_aperture=round(eye_ap, 3),
        mouth_open=round(mouth_open, 3),
        motion_energy=0.0,
        scale_ratio=round(scale_ratio, 4),
    )

    return {
        "valid": valid_geom,
        "bbox": [round(bx0 / w, 4), round(by0 / h, 4), round((bx1 - bx0) / w, 4), round((by1 - by0) / h, 4)],
        "points": points,
        "info": info,
        "signals": {
            "snout_ratio": round(snout_ratio, 3),
            "sym_score": round(float(cand["sym_score"]), 3),
            "haar_hit": haar_box is not None,
        },
        "cat_score": cat_score,
        "dog_score": dog_score,
        "conf": conf,
    }


def _is_synthetic_grid(gray: np.ndarray, gx: np.ndarray, gy: np.ndarray) -> bool:
    """Reject synthetic checkerboards / repeating geometric grids before landmark extraction."""
    std_g = float(np.std(gray))
    if std_g >= 20.0:
        hist = np.bincount(gray.ravel(), minlength=256)
        top2 = int(np.sum(np.sort(hist)[-2:]))
        if top2 / float(gray.size) >= 0.86:
            return True

    abs_gx = np.abs(gx)
    abs_gy = np.abs(gy)
    diag_ratio = float(np.mean(np.minimum(abs_gx, abs_gy)) / (np.mean(abs_gx + abs_gy) + 1e-6))
    if diag_ratio < 0.20:
        def _max_periodic_acf(prof: np.ndarray) -> float:
            p = prof.astype(np.float32) - float(np.mean(prof))
            denom = float(np.dot(p, p))
            if denom <= 1e-8:
                return 0.0
            n = len(p)
            lag_min = 6
            lag_max = max(lag_min + 1, n // 3)
            best = 0.0
            for lag in range(lag_min, lag_max):
                val = float(np.dot(p[:-lag], p[lag:]) / denom)
                if val > best:
                    best = val
            return best

        col_acf = _max_periodic_acf(np.mean(abs_gx, axis=0))
        row_acf = _max_periodic_acf(np.mean(abs_gy, axis=1))
        if col_acf > 0.50 and row_acf > 0.50:
            return True
    return False


def _analyze_single_frame(rgb: np.ndarray) -> _DetectionResult:
    gray = cv2.cvtColor(rgb, cv2.COLOR_RGB2GRAY)
    std_rgb = float(np.std(rgb))
    gx = cv2.Sobel(gray, cv2.CV_32F, 1, 0, ksize=3)
    gy = cv2.Sobel(gray, cv2.CV_32F, 0, 1, ksize=3)
    mean_grad = float(np.mean(cv2.magnitude(gx, gy)))

    # Flat/blank/uniform or synthetic checkerboard/grid check
    if std_rgb < 6.0 or mean_grad < 2.2 or _is_synthetic_grid(gray, gx, gy):
        return _DetectionResult(
            detected=False,
            bbox=[0.2, 0.2, 0.6, 0.6],
            points=FramePoints(),
            info=FrameInfo(),
            signals={"flat_or_synthetic": True},
            cat_score=0.0,
            dog_score=0.0,
            face_conf=0.0,
        )

    clahe = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8))
    gray_eq = clahe.apply(gray)

    haar_box, haar_conf = _detect_haar_cat(gray_eq)
    fg_box, fg_score = _salient_foreground_box(rgb, gray)

    search_box = haar_box if haar_box is not None else fg_box
    cand = _find_eye_pair_and_nose(gray, rgb, search_box, haar_box)
    if cand is None and haar_box is not None:
        cand = _find_eye_pair_and_nose(gray, rgb, fg_box, haar_box)

    if cand is None:
        return _DetectionResult(
            detected=False,
            bbox=[
                round(fg_box[0] / float(rgb.shape[1]), 4),
                round(fg_box[1] / float(rgb.shape[0]), 4),
                round(fg_box[2] / float(rgb.shape[1]), 4),
                round(fg_box[3] / float(rgb.shape[0]), 4),
            ],
            points=FramePoints(),
            info=FrameInfo(scale_ratio=round((fg_box[2] * fg_box[3]) / float(rgb.shape[0] * rgb.shape[1]), 4)),
            signals={"fg_score": round(fg_score, 3), "haar_hit": haar_box is not None},
            cat_score=0.5 if haar_box else 0.35,
            dog_score=0.35,
            face_conf=0.25,
        )

    refined = _estimate_ear_and_mouth_metrics(gray, rgb, cand, haar_box)
    if not refined["valid"]:
        return _DetectionResult(
            detected=False,
            bbox=refined["bbox"],
            points=FramePoints(),
            info=refined["info"],
            signals=refined["signals"],
            cat_score=refined["cat_score"],
            dog_score=refined["dog_score"],
            face_conf=refined["conf"],
        )

    return _DetectionResult(
        detected=True,
        bbox=refined["bbox"],
        points=refined["points"],
        info=refined["info"],
        signals=refined["signals"],
        cat_score=refined["cat_score"],
        dog_score=refined["dog_score"],
        face_conf=refined["conf"],
    )


def _classify_frame_mood(
    species: Literal["cat", "dog"],
    det: _DetectionResult,
    context_key: str | None = None,
) -> tuple[str, float, float, float, list[CueItem], dict[str, str]]:
    if not det.detected:
        catalog = CAT_MOODS if species == "cat" else DOG_MOODS
        entry = catalog["unclear"]
        return "unclear", max(0.18, det.face_conf), 0.0, 0.15, [], entry

    info = det.info
    ear_splay = 0.5 * (abs(info.ears[0]) + abs(info.ears[1]))
    eye_ap = info.eye_aperture
    mouth = info.mouth_open
    tilt = abs(info.tilt)
    turn = abs(info.turn)
    motion = info.motion_energy

    if species == "cat":
        if tilt >= 8.5:
            mood, val, aro = "head_tilt_puzzled", 0.38, 0.58
        elif ear_splay >= 36.0 and eye_ap >= 0.40:
            mood, val, aro = "irritated_defensive", -0.68, 0.82
        elif ear_splay >= 34.0:
            mood, val, aro = "anxious_vigilant", -0.42, 0.66
        elif eye_ap < 0.24 and motion < 0.08:
            mood, val, aro = "sleepy_calm", 0.68, 0.12
        elif eye_ap < 0.34 and ear_splay < 28.0:
            mood, val, aro = "slow_blink_affection", 0.82, 0.24
        elif motion >= 0.14 and eye_ap >= 0.36:
            mood, val, aro = "playful_stalking", 0.62, 0.78
        elif mouth >= 0.25 and ear_splay < 30.0:
            mood, val, aro = "excited_social", 0.65, 0.68
        elif eye_ap >= 0.43:
            mood, val, aro = "curious_alert", 0.42, 0.62
        elif turn >= 0.16:
            mood, val, aro = "attentive_listening", 0.48, 0.50
        else:
            mood, val, aro = "relaxed_content", 0.72, 0.28
        entry = dict(CAT_MOODS.get(mood, CAT_MOODS["relaxed_content"]))
    else:
        if tilt >= 8.5:
            mood, val, aro = "curious_head_tilt", 0.56, 0.62
        elif mouth >= 0.28 and eye_ap >= 0.25:
            mood, val, aro = "playful_panting", 0.84, 0.78
        elif ear_splay >= 48.0 and eye_ap < 0.30 and turn >= 0.16:
            mood, val, aro = "anxious_appeasing", -0.45, 0.58
        elif eye_ap < 0.24 and mouth < 0.16 and motion < 0.08:
            mood, val, aro = "sleepy_calm", 0.66, 0.14
        elif eye_ap >= 0.42 and mouth < 0.22:
            mood, val, aro = "attentive_engaged", 0.60, 0.64
        elif motion >= 0.14:
            mood, val, aro = "alert_guarding", 0.15, 0.74
        elif eye_ap < 0.34:
            mood, val, aro = "affectionate_soft", 0.78, 0.30
        else:
            mood, val, aro = "relaxed_happy", 0.74, 0.36
        entry = dict(DOG_MOODS.get(mood, DOG_MOODS["relaxed_happy"]))

    # Context override if owner specified an active context key
    if context_key and context_key != "auto" and context_key in CONTEXT_OVERRIDES:
        ov = CONTEXT_OVERRIDES[context_key].get(species)
        if ov:
            mood = ov["mood"]
            entry.update(ov)

    cues = [
        CueItem(
            icon="eye",
            label_zh="眼睑开合度",
            label_en="Eye Aperture",
            anchor="eyeL",
            weight=round(_clamp01(eye_ap / 0.72), 2),
            detail_zh=f"眼裂开合度 {eye_ap:.2f}（柔和微眯提示放松，瞪大提示警觉聚焦）",
            detail_en=f"Aperture {eye_ap:.2f} (soft narrowing signals calm; wide focus signals alertness)",
        ),
        CueItem(
            icon="ear",
            label_zh="耳廓朝向角",
            label_en="Ear Carriage",
            anchor="earR",
            weight=round(_clamp01(1.0 - ear_splay / 60.0), 2),
            detail_zh=f"双耳倾角 {info.ears[0]:+.1f}° / {info.ears[1]:+.1f}°",
            detail_en=f"Ear angles {info.ears[0]:+.1f}° / {info.ears[1]:+.1f}° relative to upright axis",
        ),
        CueItem(
            icon="tilt",
            label_zh="头部侧倾与偏转",
            label_en="Head Tilt & Yaw",
            anchor="nose",
            weight=round(_clamp01(abs(info.tilt) / 25.0 + abs(info.turn) * 0.4), 2),
            detail_zh=f"歪头倾角 {info.tilt:+.1f}°，水平朝向偏移 {info.turn:+.2f}",
            detail_en=f"Head tilt {info.tilt:+.1f}°, yaw offset {info.turn:+.2f}",
        ),
        CueItem(
            icon="mouth",
            label_zh="嘴部张开程度",
            label_en="Mouth Aperture",
            anchor="mouth",
            weight=round(_clamp01(mouth / 0.6), 2),
            detail_zh=f"嘴部张开系数 {mouth:.2f}",
            detail_en=f"Mouth opening score {mouth:.2f}",
        ),
    ]
    if motion > 0.01:
        cues.append(
            CueItem(
                icon="motion",
                label_zh="动态肢体能量",
                label_en="Motion Energy",
                anchor="nose",
                weight=round(_clamp01(motion * 2.2), 2),
                detail_zh=f"帧间微动强度 {motion:.2f}",
                detail_en=f"Inter-frame motion energy {motion:.2f}",
            )
        )

    conf = round(float(np.clip(det.face_conf, 0.44, 0.96)), 3)
    return mood, conf, round(val, 3), round(aro, 3), cues, entry


def analyze_visual_frames(
    frames: list[SampledFrame],
    orig_width: int,
    orig_height: int,
    media_type: Literal["image", "video"],
    duration: float,
    fps_sampled: float,
    species_override: Literal["auto", "cat", "dog"] = "auto",
    context_key: str | None = None,
    ai_provider_used: Literal["local_cv_dsp", "ollama_enriched", "openai_vision_enriched"] = "local_cv_dsp",
    fallback_note: str | None = None,
    audio_result: AudioAnalysisResponse | None = None,
) -> MediaAnalysisResponse:
    detections = [_analyze_single_frame(f.rgb) for f in frames]

    # Compute real inter-frame motion energy across consecutive frames
    for i in range(1, len(frames)):
        prev_g = cv2.cvtColor(frames[i - 1].rgb, cv2.COLOR_RGB2GRAY)
        curr_g = cv2.cvtColor(frames[i].rgb, cv2.COLOR_RGB2GRAY)
        if prev_g.shape == curr_g.shape:
            diff = cv2.absdiff(prev_g, curr_g)
            motion_val = float(np.mean(diff) / 48.0)
            detections[i].info.motion_energy = round(_clamp01(motion_val), 3)

    detected_list = [d for d in detections if d.detected]
    subject_detected = len(detected_list) > 0

    if species_override in {"cat", "dog"}:
        chosen_species: Literal["cat", "dog"] = species_override
        species_conf = 0.99
    else:
        if detected_list:
            cat_sum = sum(d.cat_score for d in detected_list)
            dog_sum = sum(d.dog_score for d in detected_list)
        else:
            cat_sum = sum(d.cat_score for d in detections)
            dog_sum = sum(d.dog_score for d in detections)
        chosen_species = "cat" if cat_sum >= dog_sum else "dog"
        total = max(1e-6, cat_sum + dog_sum)
        species_conf = round(float(np.clip(max(cat_sum, dog_sum) / total + 0.18, 0.52, 0.94)), 3)

    frame_analyses: list[FrameAnalysis] = []
    for f, det in zip(frames, detections):
        mood, conf, val, aro, cues, entry = _classify_frame_mood(chosen_species, det, context_key=context_key)
        cy = round(det.bbox[1] + det.bbox[3] * 0.5, 4)
        frame_analyses.append(
            FrameAnalysis(
                idx=f.idx,
                t=round(f.t, 3),
                cy=cy,
                kind=chosen_species,
                bbox=det.bbox,
                points=det.points,
                info=det.info,
                signals=det.signals,
                mood=mood,
                title_zh=entry["title_zh"],
                title_en=entry["title_en"],
                voice_zh=entry["voice_zh"],
                voice_en=entry["voice_en"],
                meaning_zh=entry["meaning_zh"],
                meaning_en=entry["meaning_en"],
                reply_zh=entry["reply_zh"],
                reply_en=entry["reply_en"],
                reason_zh=entry.get("reason_zh", entry["meaning_zh"]),
                reason_en=entry.get("reason_en", entry["meaning_en"]),
                confidence=conf,
                valence=val,
                arousal=aro,
                cues=cues,
            )
        )

    # Build timeline events (merge contiguous frames with same mood)
    timeline_events: list[TimelineEvent] = []
    if frame_analyses:
        cur_start = frame_analyses[0].t
        cur_mood = frame_analyses[0].mood
        cur_group = [frame_analyses[0]]
        for fa in frame_analyses[1:]:
            if fa.mood == cur_mood:
                cur_group.append(fa)
            else:
                peak_fa = max(cur_group, key=lambda x: x.arousal + x.info.motion_energy)
                timeline_events.append(
                    TimelineEvent(
                        t_start=round(cur_start, 3),
                        t_end=round(cur_group[-1].t, 3),
                        mood=cur_mood,
                        title_zh=peak_fa.title_zh,
                        title_en=peak_fa.title_en,
                        peak_t=round(peak_fa.t, 3),
                        summary_zh=peak_fa.meaning_zh,
                        summary_en=peak_fa.meaning_en,
                    )
                )
                cur_start = fa.t
                cur_mood = fa.mood
                cur_group = [fa]
        peak_fa = max(cur_group, key=lambda x: x.arousal + x.info.motion_energy)
        timeline_events.append(
            TimelineEvent(
                t_start=round(cur_start, 3),
                t_end=round(max(cur_group[-1].t, duration if media_type == "video" else 0.0), 3),
                mood=cur_mood,
                title_zh=peak_fa.title_zh,
                title_en=peak_fa.title_en,
                peak_t=round(peak_fa.t, 3),
                summary_zh=peak_fa.meaning_zh,
                summary_en=peak_fa.meaning_en,
            )
        )

    # Up to 5 keyframes ranked by landmark/motion delta
    keyframes: list[KeyframeMarker] = []
    if len(frame_analyses) == 1:
        fa0 = frame_analyses[0]
        keyframes.append(
            KeyframeMarker(
                t=fa0.t,
                delta=0.0,
                mood=fa0.mood,
                label_zh=fa0.title_zh,
                label_en=fa0.title_en,
            )
        )
    elif len(frame_analyses) > 1:
        scored: list[tuple[float, FrameAnalysis]] = []
        for idx, fa in enumerate(frame_analyses):
            if idx == 0:
                delta = fa.arousal * 0.25
            else:
                prev = frame_analyses[idx - 1]
                d_tilt = abs(fa.info.tilt - prev.info.tilt) / 20.0
                d_eye = abs(fa.info.eye_aperture - prev.info.eye_aperture) * 2.0
                d_mouth = abs(fa.info.mouth_open - prev.info.mouth_open) * 2.0
                delta = round(fa.info.motion_energy + d_tilt + d_eye + d_mouth, 4)
            scored.append((delta, fa))
        top5 = sorted(scored, key=lambda x: x[0], reverse=True)[:5]
        top5_chrono = sorted(top5, key=lambda x: x[1].t)
        for d_val, fa in top5_chrono:
            keyframes.append(
                KeyframeMarker(
                    t=round(fa.t, 3),
                    delta=round(d_val, 3),
                    mood=fa.mood,
                    label_zh=fa.title_zh,
                    label_en=fa.title_en,
                )
            )

    ref_ids = ["humphrey_2020", "ellis_2018", "schrotz_2016"] if chosen_species == "cat" else ["sommese_2022", "bradshaw_2012"]
    ev_source: Literal["auto", "owner", "sample"] = "owner" if (context_key and context_key != "auto") else "auto"

    return MediaAnalysisResponse(
        analysis_id=f"pl_{uuid.uuid4().hex[:12]}",
        media_type=media_type,
        species=chosen_species,
        species_confidence=species_conf,
        subject_detected=subject_detected,
        width=orig_width,
        height=orig_height,
        duration=round(duration, 3),
        fps_sampled=round(fps_sampled, 3),
        ai_provider_used=ai_provider_used,
        fallback_note=fallback_note,
        frames=frame_analyses,
        timeline_events=timeline_events,
        keyframes=keyframes,
        audio=audio_result,
        evidence=build_evidence(source=ev_source, ref_ids=ref_ids),
    )
