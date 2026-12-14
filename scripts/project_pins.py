#!/usr/bin/env python3
"""Project each business onto the 17x11 print boards using the same warp / frame
as the render scripts, and snap to detected drawn pin circles near each projection.
Outputs data/pins.json with fractions of the trim (17x11) image.
"""
from __future__ import annotations
import json, math, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from shapely.geometry import box, Point
from pyproj import Transformer
import geopandas as gpd

Image.MAX_IMAGE_PIXELS = None

ROOT = Path("/workspace/falmouth-wellness-map")
LT = ROOT / "data/layers_town"
SP = "EPSG:26986"
SITE = Path("/workspace/wellness-site")
DPI = 300
IN = DPI
SW, SH = 17 * IN, 11 * IN  # 5100 x 3300 trim
TB = 1.2 * IN
SC = 1.8 * IN
PX, PY, PW, PH = SC, TB, SW - 2 * SC, SH - 2 * TB
STRIPH = 2.0 * IN

LL2SP = Transformer.from_crs(4326, SP, always_xy=True)

def fractions(x, y):
    return round(float(x) / SW, 6), round(float(y) / SH, 6)

def ll_to_sp(lon, lat):
    return LL2SP.transform(float(lon), float(lat))

def falmouth_projector(side: str):
    if side == "side1":
        MX, MY, MW, MH = PX, PY, PW, PH - STRIPH
        WC = (274150.0, 811880.0)
        WRX, WRY, WA = 1000.0, 430.0, 1.25
        BAND_Y, BAND_R, BAND_B = 811900.0, 650.0, 0.28

        def warp_xy(x, y):
            x = np.asarray(x, float)
            y = np.asarray(y, float)
            qx = (x - WC[0]) / WRX
            qy = (y - WC[1]) / WRY
            r2 = qx * qx + qy * qy
            s = 1 + WA * np.exp(-r2)
            X = WC[0] + qx * s * WRX
            Y = WC[1] + qy * s * WRY
            h = 1 + BAND_B * np.exp(-((y - BAND_Y) / BAND_R) ** 2)
            X = WC[0] + (X - WC[0]) * h
            return X, Y

        print("  loading roads for downtown frame...", flush=True)
        rd = gpd.read_file(LT / "roads_osm.geojson").to_crs(SP)
        ms = rd[rd.name == "Main Street"]
        ms = ms[ms.intersects(box(273000, 811500, 275300, 812300))]
        mb = ms.total_bounds
        ax, ay = warp_xy([mb[0], mb[2]], [mb[1], mb[3]])
        fw = (ax[1] - ax[0]) / 0.66
        cx = (ax[0] + ax[1]) / 2 + fw * 0.02
        _, ys = warp_xy([273300], [810330])
        FY0 = ys[0] - 0.38 * (fw / (MW / IN))
        FX0 = cx - fw / 2
        FW = fw
        FH = FW * MH / MW
        FY1 = FY0 + FH
        K = MW / FW
        print(f"  downtown frame FX0={FX0:.1f} FY0={FY0:.1f} FW={FW:.1f} FH={FH:.1f}", flush=True)

        def xy(lon, lat):
            sx, sy = ll_to_sp(lon, lat)
            X, Y = warp_xy([sx], [sy])
            return float(MX + (X[0] - FX0) * K), float(MY + (FY1 - Y[0]) * K)

        reserved = [
            # title ribbon only — v2 moved bus/key into the happenings strip below the map
            (MX + (MW - 6.6 * IN) / 2 - 0.4 * IN, PY + 0.12 * IN,
             MX + (MW + 6.6 * IN) / 2 + 0.4 * IN, PY + 0.12 * IN + 1.15 * IN),
            (MX + 0.15 * IN, MY + MH - 0.8 * IN, MX + 5.4 * IN, MY + MH - 0.08 * IN),
        ]
        map_rect = (MX, MY, MX + MW, MY + MH)
        frame = dict(FX0=FX0, FY0=FY0, FX1=FX0 + FW, FY1=FY1, MX=MX, MY=MY, MW=MW, MH=MH)
        return xy, map_rect, reserved, frame, True

    else:
        MX, MY, MW, MH = PX, PY, PW, PH
        FX0 = 268700.0
        FW = 7650.0 * (13.2 / 9.9) * 0.92
        FY0 = 807050.0
        FH = FW * MH / MW
        FY1 = FY0 + FH
        K = MW / FW

        def xy(lon, lat):
            sx, sy = ll_to_sp(lon, lat)
            return float(MX + (sx - FX0) * K), float(MY + (FY1 - sy) * K)

        KEY_B = (MX + MW - 0.15 * IN - 3.4 * IN, MY + MH - 0.15 * IN - 1.95 * IN, MX + MW - 0.15 * IN, MY + MH - 0.15 * IN)
        BUS_B = (KEY_B[0] - 0.15 * IN - 3.3 * IN, MY + MH - 0.15 * IN - 2.15 * IN, KEY_B[0] - 0.15 * IN, MY + MH - 0.15 * IN)
        INSET_B = (KEY_B[0], KEY_B[1] - 0.45 * IN - 2.5 * IN, KEY_B[2], KEY_B[1] - 0.45 * IN)
        FEST_B = (BUS_B[0] - 0.1 * IN, BUS_B[1] - 0.3 * IN - 2.25 * IN, BUS_B[2] + 0.1 * IN, BUS_B[1] - 0.3 * IN)
        ATTR_B = (MX + 0.2 * IN, MY + MH - 0.78 * IN, MX + 5.05 * IN, MY + MH - 0.16 * IN)
        reserved = [KEY_B, BUS_B, INSET_B, FEST_B, ATTR_B,
                    (MX + (MW - 6.6 * IN) / 2 - 0.4 * IN, PY + 0.12 * IN,
                     MX + (MW + 6.6 * IN) / 2 + 0.4 * IN, PY + 0.12 * IN + 1.15 * IN)]
        map_rect = (MX, MY, MX + MW, MY + MH)
        frame = dict(FX0=FX0, FY0=FY0, FX1=FX0 + FW, FY1=FY1, MX=MX, MY=MY, MW=MW, MH=MH)
        return xy, map_rect, reserved, frame, False


def woods_hole_projector(back: bool):
    MX, MY, MW, MH = PX, PY, PW, PH
    if not back:
        FX0 = 268400.0
        FW = 1850.0
        FY0 = 809077.0 - FW * MH / MW
        FH = FW * MH / MW
        FY1 = FY0 + FH
        K = MW / FW

        def xy(lon, lat):
            sx, sy = ll_to_sp(lon, lat)
            return float(MX + (sx - FX0) * K), float(MY + (FY1 - sy) * K)

        warped = False
        reserved = [
            (MX + (MW - 6.6 * IN) / 2 - 0.4 * IN, PY + 0.12 * IN,
             MX + (MW + 6.6 * IN) / 2 + 0.4 * IN, PY + 0.12 * IN + 1.15 * IN),
        ]
        map_rect = (MX, MY, MX + MW, MY + MH)
    else:
        WCX, WCY = 269290.0, 808535.0
        YA, YB, XA = -495.0, 520.0, -455.0
        FH_ = YB - YA
        K = MH / FH_
        FW = MW / K
        FX0 = WCX + XA
        FY0 = WCY + YA
        FY1 = FY0 + FH_
        WC = (WCX, WCY)
        WRX, WRY, WA = 285.0, 285.0, 1.6

        def warp_xy(x, y):
            x = np.asarray(x, float)
            y = np.asarray(y, float)
            qx = (x - WC[0]) / WRX
            qy = (y - WC[1]) / WRY
            r2 = qx * qx + qy * qy
            s = 1 + WA * np.exp(-r2)
            X = WC[0] + qx * s * WRX
            Y = WC[1] + qy * s * WRY
            return X, Y

        def xy(lon, lat):
            sx, sy = ll_to_sp(lon, lat)
            X, Y = warp_xy([sx], [sy])
            return float(MX + (X[0] - FX0) * K), float(MY + (FY1 - Y[0]) * K)

        warped = True
        CORE_W = 8.2 * IN
        COLX0 = MX + CORE_W + 0.12 * IN
        reserved = [(COLX0 - 0.1 * IN, MY, MX + MW, MY + MH)]
        map_rect = (MX, MY, COLX0 - 0.1 * IN, MY + MH)

    frame = dict(FX0=FX0, FY0=FY0, FX1=FX0 + FW, FY1=FY1, MX=MX, MY=MY, MW=MW, MH=MH, back=back)
    return xy, map_rect, reserved, frame, warped


def in_rect(x, y, r, pad=0):
    return r[0] - pad <= x <= r[2] + pad and r[1] - pad <= y <= r[3] + pad


def on_geography(x, y, map_rect, reserved):
    if not in_rect(x, y, map_rect, pad=8):
        return False
    for r in reserved:
        if in_rect(x, y, r, pad=0):
            return False
    return True


def geo_edge(lon, lat, frame):
    sx, sy = ll_to_sp(lon, lat)
    FX0, FY0, FX1, FY1 = frame["FX0"], frame["FY0"], frame["FX1"], frame["FY1"]
    parts = ""
    if sy > FY1:
        parts += "N"
    elif sy < FY0:
        parts += "S"
    if sx > FX1:
        parts += "E"
    elif sx < FX0:
        parts += "W"
    return parts or "N"


def snap_local(im_arr, x_trim, y_trim, img_w, img_h, window=90, min_r=12, max_r=48):
    """Search a local window around the projected point for a colorful filled circle.
    Coordinates: x_trim/y_trim in 5100x3300 space; im_arr is the 300dpi image.
    """
    H, W = im_arr.shape[:2]
    sx, sy = W / SW, H / SH
    cx0, cy0 = x_trim * sx, y_trim * sy
    x0 = max(0, int(cx0 - window))
    y0 = max(0, int(cy0 - window))
    x1 = min(W, int(cx0 + window))
    y1 = min(H, int(cy0 + window))
    if x1 - x0 < 20 or y1 - y0 < 20:
        return None
    crop = im_arr[y0:y1, x0:x1]
    targets = [
        np.array([28, 46, 94], float),    # navy numbered pins (Falmouth)
        np.array([240, 138, 36], float),  # nutrition
        np.array([46, 157, 79], float),   # fitness
        np.array([47, 127, 209], float),  # spa
        np.array([224, 69, 123], float),  # beauty
        np.array([122, 63, 176], float),  # shop
        np.array([204, 38, 48], float),   # red
        np.array([20, 36, 80], float),
    ]
    mask = np.zeros(crop.shape[:2], dtype=bool)
    crop_f = crop.astype(float)
    for col in targets:
        mask |= np.linalg.norm(crop_f - col, axis=2) < 38
    if mask.sum() < 40:
        return None
    try:
        from scipy import ndimage
    except ImportError:
        return None
    labeled, n = ndimage.label(mask)
    best = None
    bd = 1e9
    for i in range(1, n + 1):
        ys, xs = np.where(labeled == i)
        if len(xs) < 50:
            continue
        xmin, xmax, ymin, ymax = xs.min(), xs.max(), ys.min(), ys.max()
        bw, bh = xmax - xmin + 1, ymax - ymin + 1
        if bw < min_r * 2 - 4 or bh < min_r * 2 - 4 or bw > max_r * 2 + 10 or bh > max_r * 2 + 10:
            continue
        aspect = bw / max(bh, 1)
        if aspect < 0.7 or aspect > 1.4:
            continue
        area = len(xs)
        r = 0.25 * (bw + bh)
        circ = area / (math.pi * r * r + 1e-6)
        if circ < 0.55:
            continue
        cx = x0 + xs.mean()
        cy = y0 + ys.mean()
        d = math.hypot(cx - cx0, cy - cy0)
        if d < bd:
            # convert back to trim space
            tx, ty = cx * SW / W, cy * SH / H
            best, bd = (tx, ty, r * SW / W, d), d
    return best


def main():
    biz = json.loads((SITE / "data/businesses.json").read_text())["businesses"]
    print("businesses", len(biz), flush=True)

    boards = {
        "falmouth-downtown": {
            "fn": lambda: falmouth_projector("side1"),
            "img300": "/workspace/wellness-map/falmouth-v2/side1_downtown_17x11_v2_300dpi.png",
        },
        "falmouth-town": {
            "fn": lambda: falmouth_projector("side2"),
            "img300": "/workspace/wellness-map/falmouth-v2/side2_mainst_woodshole_17x11_v2_300dpi.png",
        },
        "woods-hole": {
            "fn": lambda: woods_hole_projector(False),
            "img300": "/workspace/wellness-map/woods-hole/deliverables-print/Woods-Hole-Wellness-Map-11x17_300dpi.png",
        },
        "woods-hole-zoom": {
            "fn": lambda: woods_hole_projector(True),
            "img300": "/workspace/wellness-map/woods-hole/deliverables-print/Woods-Hole-Wellness-Map-11x17_SIDE2-back_300dpi.png",
        },
    }

    out = {"boards": {}, "units": "fractions of 17x11 trim"}
    debug_dir = Path("/tmp/pin-debug")
    debug_dir.mkdir(exist_ok=True)

    for bid, meta in boards.items():
        print("\n====", bid, "====", flush=True)
        xy, map_rect, reserved, frame, warped = meta["fn"]()
        print("  map_rect in", [round(v / IN, 3) for v in map_rect], flush=True)
        img_path = Path(meta["img300"])
        im = Image.open(img_path).convert("RGB")
        arr = np.asarray(im)
        W, H = im.size
        print(f"  image {W}x{H}", flush=True)

        board_entry = {
            "mapRect": [round(map_rect[0] / SW, 6), round(map_rect[1] / SH, 6),
                        round(map_rect[2] / SW, 6), round(map_rect[3] / SH, 6)],
            "reserved": [[round(r[0] / SW, 6), round(r[1] / SH, 6),
                          round(r[2] / SW, 6), round(r[3] / SH, 6)] for r in reserved],
            "warped": warped,
        }
        pins = {}
        preview = im.copy()
        preview.thumbnail((1600, 1600), Image.LANCZOS)
        pw, ph = preview.size
        draw = ImageDraw.Draw(preview)
        mr = board_entry["mapRect"]
        draw.rectangle([mr[0] * pw, mr[1] * ph, mr[2] * pw, mr[3] * ph], outline=(28, 46, 94), width=2)
        for r in board_entry["reserved"]:
            draw.rectangle([r[0] * pw, r[1] * ph, r[2] * pw, r[3] * ph], outline=(200, 40, 40), width=1)

        n_on = n_off = n_snap = 0
        snap_allowed = bid.startswith("woods-hole")  # Falmouth art is warped; use llpx only
        pending = []
        for b in biz:
            lat, lon = b.get("lat"), b.get("lon")
            rec = {"on": False}
            if lat is None or lon is None:
                rec["reason"] = "no-coords"
                pins[b["id"]] = rec
                n_off += 1
                continue
            x, y = xy(float(lon), float(lat))
            rec.update(x=fractions(x, y)[0], y=fractions(x, y)[1], projected=True)
            rec["_xy"] = (x, y)
            rec["_biz"] = b
            pending.append(rec)
            pins[b["id"]] = rec

        # Unique snap: gather candidate circles, assign each circle to at most one business
        assignments = {}
        if snap_allowed:
            cands = {}  # biz_id -> list of (dist, tx, ty, r)
            for rec in pending:
                x, y = rec["_xy"]
                if not in_rect(x, y, map_rect, pad=160):
                    continue
                # scan a slightly larger window and keep every plausible circle
                snapped = snap_local(arr, x, y, W, H, window=120)
                # snap_local returns only the nearest; also run a multi-candidate version inline
                Himg, Wimg = arr.shape[:2]
                sx, sy = Wimg / SW, Himg / SH
                cx0, cy0 = x * sx, y * sy
                x0 = max(0, int(cx0 - 120)); y0w = max(0, int(cy0 - 120))
                x1 = min(Wimg, int(cx0 + 120)); y1w = min(Himg, int(cy0 + 120))
                found = []
                if x1 - x0 >= 20 and y1w - y0w >= 20:
                    crop = arr[y0w:y1w, x0:x1]
                    targets = [
                        np.array([28, 46, 94], float),
                        np.array([240, 138, 36], float),
                        np.array([46, 157, 79], float),
                        np.array([47, 127, 209], float),
                        np.array([224, 69, 123], float),
                        np.array([122, 63, 176], float),
                        np.array([204, 38, 48], float),
                        np.array([20, 36, 80], float),
                    ]
                    mask = np.zeros(crop.shape[:2], dtype=bool)
                    crop_f = crop.astype(float)
                    for col in targets:
                        mask |= np.linalg.norm(crop_f - col, axis=2) < 38
                    if mask.sum() >= 40:
                        from scipy import ndimage
                        labeled, nlab = ndimage.label(mask)
                        for i in range(1, nlab + 1):
                            ys, xs = np.where(labeled == i)
                            if len(xs) < 50:
                                continue
                            bw = xs.max() - xs.min() + 1
                            bh = ys.max() - ys.min() + 1
                            if bw < 20 or bh < 20 or bw > 106 or bh > 106:
                                continue
                            aspect = bw / max(bh, 1)
                            if aspect < 0.7 or aspect > 1.4:
                                continue
                            r = 0.25 * (bw + bh)
                            circ = len(xs) / (math.pi * r * r + 1e-6)
                            if circ < 0.55:
                                continue
                            cx = x0 + xs.mean()
                            cy = y0w + ys.mean()
                            d = math.hypot(cx - cx0, cy - cy0)
                            tx, ty = cx * SW / Wimg, cy * SH / Himg
                            found.append((d, tx, ty, r * SW / Wimg, round(cx, 1), round(cy, 1)))
                found.sort()
                cands[rec["_biz"]["id"]] = found[:6]

            # greedy unique by shortest distance, keyed by rounded circle center
            used = set()
            pairs = []
            for bid_, found in cands.items():
                for d, tx, ty, r, cx, cy in found:
                    pairs.append((d, bid_, tx, ty, r, cx, cy))
            pairs.sort()
            for d, bid_, tx, ty, r, cx, cy in pairs:
                if bid_ in assignments:
                    continue
                key = (cx, cy)
                if key in used:
                    continue
                if d > 90:
                    continue
                used.add(key)
                assignments[bid_] = (tx, ty, r, d)

        for rec in pending:
            b = rec["_biz"]
            x, y = rec["_xy"]
            if b["id"] in assignments:
                sx, sy, sr, dist = assignments[b["id"]]
                rec["projected_x"], rec["projected_y"] = rec["x"], rec["y"]
                rec["x"], rec["y"] = fractions(sx, sy)
                rec["snapped"] = True
                rec["drawn"] = True
                rec["snap_px"] = round(dist, 1)
                n_snap += 1
                x, y = sx, sy
            on = on_geography(x, y, map_rect, reserved)
            rec["on"] = bool(on)
            if not on:
                rec["edge"] = geo_edge(float(b["lon"]), float(b["lat"]), frame)
                rec["x"], rec["y"] = fractions(x, y)
                n_off += 1
            else:
                n_on += 1
            rec.pop("_xy", None)
            rec.pop("_biz", None)
            px, py = rec["x"] * pw, rec["y"] * ph
            if 0 <= px <= pw and 0 <= py <= ph:
                col = (46, 180, 80) if rec["on"] else (200, 40, 40)
                rr = 6
                draw.ellipse([px - rr, py - rr, px + rr, py + rr], outline=col, width=2)
                if rec.get("snapped") or b["id"] in ("the-clam-man", "dasilva-farms", "route-28-auto-center"):
                    draw.text((px + 7, py - 8), b["name"][:18], fill=col)

        print(f"  on={n_on} off={n_off} snapped={n_snap}", flush=True)
        for bid_ in ("the-clam-man", "dasilva-farms", "route-28-auto-center"):
            print(" ", bid_, pins.get(bid_), flush=True)
        preview.save(debug_dir / f"{bid}_projected.jpg", quality=90)
        board_entry["pins"] = pins
        out["boards"][bid] = board_entry

    # Bourne and Mashpee boards are locked to drawn pin positions by scripts/add_bourne.py / add_mashpee.py — keep them
    try:
        prev = json.loads((SITE / "data/pins.json").read_text())
        for k, v in prev.get("boards", {}).items():
            if k.startswith(("bourne-", "mashpee-")) and k not in out["boards"]:
                out["boards"][k] = v
    except Exception as e:
        print("could not carry Bourne boards:", e)
    (SITE / "data/pins.json").write_text(json.dumps(out, indent=2))
    print("\nWrote", SITE / "data/pins.json", flush=True)


if __name__ == "__main__":
    main()
