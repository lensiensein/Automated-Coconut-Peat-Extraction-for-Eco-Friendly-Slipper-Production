"""Camera calibration + real-time enhancement for blurry / low-color images.

Standalone script.

Calibration (intrinsics + distortion):
  1) Print a chessboard (e.g., 9x6 inner corners) and place it in view.
  2) Run:
       python camera_calibration_and_enhance.py --mode calibrate --out camera_calib.npz
  3) Press SPACE to capture an image when the chessboard is detected.
  4) Press ENTER to finish calibration and save parameters.
  5) Use the same camera + similar zoom/focus as your production run.

Live enhancement + optional undistortion:
       python camera_calibration_and_enhance.py --mode live --calib camera_calib.npz

Notes:
- "--mode live" also applies mild blur reduction and color recovery.
- This is not a magic fix for motion blur; use proper lighting + stable camera.
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from dataclasses import dataclass
from typing import Optional, Tuple

import cv2
import numpy as np


@dataclass
class EnhancerConfig:
    # Contrast improvement
    clahe_clip_limit: float = 2.0
    clahe_tile_grid: Tuple[int, int] = (8, 8)

    # Sharpen (unsharp masking)
    sharpen_amount: float = 1.2
    sharpen_kernel: int = 5

    # Color recovery
    enable_gray_world: bool = True
    gamma: float = 1.0  # >1 brightens shadows; <1 darkens


def gray_world_white_balance(img_bgr: np.ndarray) -> np.ndarray:
    """Simple gray-world WB. Returns BGR uint8."""
    b, g, r = cv2.split(img_bgr.astype(np.float32))
    avg_b, avg_g, avg_r = np.mean(b), np.mean(g), np.mean(r)

    avg = (avg_b + avg_g + avg_r) / 3.0
    # Avoid divide-by-zero
    if avg_b <= 1e-6 or avg_g <= 1e-6 or avg_r <= 1e-6:
        return img_bgr

    b *= avg / avg_b
    g *= avg / avg_g
    r *= avg / avg_r

    out = cv2.merge([b, g, r])
    out = np.clip(out, 0, 255).astype(np.uint8)
    return out


def apply_clahe_l_channel(img_bgr: np.ndarray, clip_limit: float, tile_grid: Tuple[int, int]) -> np.ndarray:
    """CLAHE on LAB L channel for better perceived contrast."""
    lab = cv2.cvtColor(img_bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)

    clahe = cv2.createCLAHE(clipLimit=clip_limit, tileGridSize=tile_grid)
    l2 = clahe.apply(l)

    lab2 = cv2.merge([l2, a, b])
    out = cv2.cvtColor(lab2, cv2.COLOR_LAB2BGR)
    return out


def unsharp_mask(img_bgr: np.ndarray, amount: float = 1.2, kernel: int = 5) -> np.ndarray:
    """Unsharp masking."""
    if kernel % 2 == 0:
        kernel += 1

    blur = cv2.GaussianBlur(img_bgr, (kernel, kernel), 0)
    # amount controls how much detail to add
    sharpened = cv2.addWeighted(img_bgr, 1.0 + amount, blur, -amount, 0)
    return np.clip(sharpened, 0, 255).astype(np.uint8)


def gamma_correction(img_bgr: np.ndarray, gamma: float) -> np.ndarray:
    if abs(gamma - 1.0) < 1e-6:
        return img_bgr

    inv = 1.0 / gamma
    table = (np.linspace(0, 1, 256) ** inv) * 255
    table = np.clip(table, 0, 255).astype(np.uint8)
    return cv2.LUT(img_bgr, table)


def enhance_frame(img_bgr: np.ndarray, cfg: EnhancerConfig) -> np.ndarray:
    out = img_bgr

    # 1) White balance
    if cfg.enable_gray_world:
        out = gray_world_white_balance(out)

    # 2) Contrast
    out = apply_clahe_l_channel(out, cfg.clahe_clip_limit, cfg.clahe_tile_grid)

    # 3) Sharpen
    out = unsharp_mask(out, cfg.sharpen_amount, cfg.sharpen_kernel)

    # 4) Gamma
    out = gamma_correction(out, cfg.gamma)

    return out


def load_calibration(calib_path: str) -> Tuple[np.ndarray, np.ndarray]:
    data = np.load(calib_path)
    mtx = data["mtx"]
    dist = data["dist"]
    return mtx, dist


def save_calibration(calib_path: str, mtx: np.ndarray, dist: np.ndarray) -> None:
    np.savez(calib_path, mtx=mtx, dist=dist)


def calibrate_camera(
    cap: cv2.VideoCapture,
    pattern_size: Tuple[int, int],
    square_size_m: float,
    num_images: int,
    out_path: str,
) -> None:
    """Chessboard calibration.

    pattern_size: (columns, rows) = inner corners.
    """
    cols, rows = pattern_size

    # Prepare object points (0,0,0), (1,0,0), ... in meters
    objp = np.zeros((rows * cols, 3), np.float32)
    objp[:, :2] = np.mgrid[0:cols, 0:rows].T.reshape(-1, 2)
    objp *= square_size_m

    objpoints = []
    imgpoints = []

    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 30, 1e-6)

    collected = 0
    last_msg_t = 0.0

    print("[CALIBRATE] Waiting for chessboard...")
    print("[CALIBRATE] Controls: SPACE=collect, ENTER=finish, ESC=quit")

    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        display = frame.copy()
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

        found, corners = cv2.findChessboardCorners(gray, (cols, rows), None)

        if found:
            # Refine corner positions
            corners2 = cv2.cornerSubPix(gray, corners, (11, 11), (-1, -1), criteria)

            cv2.drawChessboardCorners(display, (cols, rows), corners2, found)

            if time.time() - last_msg_t > 1.0:
                print(f"[CALIBRATE] Chessboard detected. Captured: {collected}/{num_images}")
                last_msg_t = time.time()

        cv2.putText(
            display,
            f"Captured: {collected}/{num_images}",
            (10, 30),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.9,
            (0, 255, 0) if found else (0, 0, 255),
            2,
        )

        cv2.imshow("Camera Calibration", display)

        key = cv2.waitKey(1) & 0xFF
        if key == 27:  # ESC
            print("[CALIBRATE] ESC pressed. Exiting without saving.")
            return
        if key == 13:  # ENTER
            break
        if key == 32:  # SPACE
            if found and corners is not None:
                objpoints.append(objp)
                imgpoints.append(corners2)
                collected += 1
                print(f"[CALIBRATE] Collected {collected}/{num_images}")

                if collected >= num_images:
                    break

    if len(objpoints) < 5:
        print(f"[CALIBRATE] Not enough samples collected ({len(objpoints)}). Need >=5. Exiting.")
        return

    print("[CALIBRATE] Computing intrinsics...")
    ret, mtx, dist, rvecs, tvecs = cv2.calibrateCamera(
        objpoints, imgpoints, gray.shape[::-1], None, None
    )

    if not ret:
        print("[CALIBRATE] Calibration failed.")
        return

    print("[CALIBRATE] Saving calibration to:", out_path)
    save_calibration(out_path, mtx, dist)
    print("[CALIBRATE] Done.")


def undistort_frame(img_bgr: np.ndarray, mtx: np.ndarray, dist: np.ndarray) -> np.ndarray:
    h, w = img_bgr.shape[:2]
    newcameramtx, roi = cv2.getOptimalNewCameraMatrix(mtx, dist, (w, h), 1, (w, h))
    dst = cv2.undistort(img_bgr, mtx, dist, None, newcameramtx)

    x, y, w2, h2 = roi
    if w2 > 0 and h2 > 0:
        dst = dst[y : y + h2, x : x + w2]
        dst = cv2.resize(dst, (w, h), interpolation=cv2.INTER_LINEAR)

    return dst


def run_live(
    calib_path: Optional[str],
    camera_index: int,
    enhancer_cfg: EnhancerConfig,
    undistort_enabled: bool,
    enhance_enabled: bool,
) -> None:
    cap = cv2.VideoCapture(camera_index)
    if not cap.isOpened():
        raise RuntimeError(f"Could not open camera index {camera_index}")

    mtx = dist = None
    if undistort_enabled and calib_path:
        if not os.path.exists(calib_path):
            raise FileNotFoundError(calib_path)
        mtx, dist = load_calibration(calib_path)
        print("[LIVE] Loaded calibration:", calib_path)

    print("[LIVE] Controls: E=toggle enhance, U=toggle undistort, Q=quit")

    enhance_on = enhance_enabled
    undistort_on = undistort_enabled

    while True:
        ret, frame = cap.read()
        if not ret:
            continue

        out = frame
        if undistort_on and mtx is not None and dist is not None:
            out = undistort_frame(out, mtx, dist)

        if enhance_on:
            out = enhance_frame(out, enhancer_cfg)

        cv2.imshow("Live (enhanced)", out)

        key = cv2.waitKey(1) & 0xFF
        if key in (ord("q"), ord("Q")):
            break
        if key in (ord("e"), ord("E")):
            enhance_on = not enhance_on
            print(f"[LIVE] enhance_on={enhance_on}")
        if key in (ord("u"), ord("U")):
            undistort_on = not undistort_on
            print(f"[LIVE] undistort_on={undistort_on}")

    cap.release()
    cv2.destroyAllWindows()


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser()

    p.add_argument(
        "--mode",
        choices=["calibrate", "live"],
        required=True,
        help="calibrate: collect chessboard samples; live: enhance + optional undistort",
    )

    p.add_argument("--camera-index", type=int, default=0)

    # Calibration options
    p.add_argument("--pattern-cols", type=int, default=9)
    p.add_argument("--pattern-rows", type=int, default=6)
    p.add_argument("--square-size-m", type=float, default=0.02)
    p.add_argument("--num-images", type=int, default=20)
    p.add_argument("--out", type=str, default="camera_calib.npz")

    # Live options
    p.add_argument("--calib", type=str, default="camera_calib.npz")
    p.add_argument("--no-undistort", action="store_true")
    p.add_argument("--no-enhance", action="store_true")

    # Enhance tuning
    p.add_argument("--clahe-clip", type=float, default=2.0)
    p.add_argument("--gamma", type=float, default=1.0)
    p.add_argument("--sharpen-amount", type=float, default=1.2)
    p.add_argument("--sharpen-kernel", type=int, default=5)

    return p.parse_args()


def main() -> int:
    args = parse_args()

    enhancer_cfg = EnhancerConfig(
        clahe_clip_limit=args.clahe_clip,
        gamma=args.gamma,
        sharpen_amount=args.sharpen_amount,
        sharpen_kernel=args.sharpen_kernel,
    )

    if args.mode == "calibrate":
        cap = cv2.VideoCapture(args.camera_index)
        if not cap.isOpened():
            raise RuntimeError(f"Could not open camera index {args.camera_index}")

        pattern_size = (args.pattern_cols, args.pattern_rows)
        out_path = args.out

        calibrate_camera(
            cap=cap,
            pattern_size=pattern_size,
            square_size_m=args.square_size_m,
            num_images=args.num_images,
            out_path=out_path,
        )
        cap.release()
        cv2.destroyAllWindows()
        return 0

    # live
    calib_path = args.calib
    undistort_enabled = not args.no_undistort
    enhance_enabled = not args.no_enhance

    run_live(
        calib_path=calib_path if undistort_enabled else None,
        camera_index=args.camera_index,
        enhancer_cfg=enhancer_cfg,
        undistort_enabled=undistort_enabled,
        enhance_enabled=enhance_enabled,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

