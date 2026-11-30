#!/usr/bin/env python3
"""Image-only floorplan draft and explicit, replayable operator corrections.

Reference traces are deliberately not accepted here. Pixel coordinates stay in
the ORIGINAL image; scale, room names, options and safe walkability need review.
Only numpy/scipy/Pillow are needed. No OCR or learned model is implied.
"""
from __future__ import annotations
import argparse
import copy
import hashlib
import json
import subprocess
import time
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

ROOT = Path(__file__).resolve().parents[1]


def dump(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False) + "\n")


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def largest(mask):
    labels, count = ndi.label(mask)
    if not count:
        raise ValueError("No plan foreground in selection")
    sizes = np.bincount(labels.ravel()); sizes[0] = 0
    return labels == sizes.argmax()


def intervals(values):
    indices = np.flatnonzero(np.diff(np.r_[False, values, False].astype(int)))
    return list(zip(indices[::2], indices[1::2]))


def simplify(points, epsilon):
    """Ramer-Douglas-Peucker, including closed rings split at a distant vertex."""
    p = np.asarray(points, dtype=float)
    if len(p) <= 2:
        return p.tolist()
    delta = p[-1] - p[0]
    if np.linalg.norm(delta) == 0:
        k = int(np.linalg.norm(p-p[0], axis=1).argmax())
        return simplify(p[:k+1], epsilon)[:-1] + simplify(p[k:], epsilon)
    d = np.abs(delta[0]*(p[:, 1]-p[0, 1])-delta[1]*(p[:, 0]-p[0, 0]))/np.linalg.norm(delta)
    k = int(d.argmax())
    if d[k] <= epsilon:
        return [p[0].tolist(), p[-1].tolist()]
    return simplify(p[:k+1], epsilon)[:-1] + simplify(p[k:], epsilon)


def contour(mask, offset=(0, 0), epsilon=2):
    """Trace cell edges, choosing the longest exterior ring; holes are ignored."""
    padded = np.pad(mask, 1)
    edges = {}
    # Clockwise edges around filled pixels. The footprint is hole-filled first.
    for neighbor, a, b in [
        (padded[:-2, 1:-1], (0, 0), (1, 0)),
        (padded[1:-1, 2:], (1, 0), (1, 1)),
        (padded[2:, 1:-1], (1, 1), (0, 1)),
        (padded[1:-1, :-2], (0, 1), (0, 0)),
    ]:
        ys, xs = np.where(mask & ~neighbor)
        for x, y in zip(xs, ys):
            edges[(int(x+a[0]), int(y+a[1]))] = (int(x+b[0]), int(y+b[1]))
    rings = []
    while edges:
        start = next(iter(edges)); p = start; ring = [start]
        while p in edges:
            p = edges.pop(p); ring.append(p)
            if p == start:
                break
        if ring[-1] == start:
            rings.append(ring)
    if not rings:
        raise ValueError("Plan footprint has no closed contour")
    points = simplify(max(rings, key=len), epsilon)[:-1]
    return [[float(x+offset[0]), float(y+offset[1])] for x, y in points]


def wall_bands(dark, length=18, thickness=2):
    """Opening removes glyphs; rectangular strips retain measured thickness."""
    masks = []; bands = []
    for axis, shape in [("h", (thickness, length)), ("v", (length, thickness))]:
        mask = ndi.binary_opening(dark, structure=np.ones(shape))
        masks.append(mask)
        labels, _ = ndi.label(mask)
        for i, slices in enumerate(ndi.find_objects(labels), 1):
            if slices is None:
                continue
            ys, xs = slices
            crop = labels[slices] == i
            # A connected window frame may have several parallel strips.
            support = crop.mean(axis=1 if axis == "h" else 0)
            for lo, hi in intervals(support >= .55):
                if hi-lo < thickness:
                    continue
                band = crop[lo:hi] if axis == "h" else crop[:, lo:hi]
                spans = np.flatnonzero(band.mean(axis=0 if axis == "h" else 1) >= .5)
                if not len(spans) or spans[-1]-spans[0]+1 < length:
                    continue
                if axis == "h":
                    a = [xs.start+int(spans[0]), ys.start+(lo+hi-1)/2]
                    b = [xs.start+int(spans[-1]), a[1]]
                else:
                    a = [xs.start+(lo+hi-1)/2, ys.start+int(spans[0])]
                    b = [a[0], ys.start+int(spans[-1])]
                bands.append({"from": a, "to": b, "thicknessPixels": int(hi-lo), "axis": axis})
    return bands, masks[0] | masks[1]


def text_candidates(dark, walls, footprint):
    """Text POSITION proposals, not OCR. Fixture glyphs may be false positives."""
    ink = dark & footprint & ~ndi.binary_dilation(walls, iterations=3)
    labels, _ = ndi.label(ink)
    glyphs = np.zeros_like(ink)
    for i, slices in enumerate(ndi.find_objects(labels), 1):
        if slices is None:
            continue
        ys, xs = slices; h, w = ys.stop-ys.start, xs.stop-xs.start
        area = int((labels[slices] == i).sum())
        if 3 <= h <= 24 and 1 <= w <= 24 and 3 <= area <= 240:
            glyphs[slices] |= labels[slices] == i
    joined = ndi.binary_dilation(glyphs, structure=np.ones((3, 9)))
    labels, _ = ndi.label(joined)
    result = []
    for i, slices in enumerate(ndi.find_objects(labels), 1):
        if slices is None:
            continue
        ys, xs = np.where((labels == i) & glyphs)
        if len(xs) < 12:
            continue
        x0, x1, y0, y1 = int(xs.min()), int(xs.max()), int(ys.min()), int(ys.max())
        if 7 <= x1-x0 <= 100 and 4 <= y1-y0 <= 26:
            result.append({"bounds": [x0, y0, x1+1, y1+1],
                           "position": [(x0+x1)/2, (y0+y1)/2], "text": None})
    return sorted(result, key=lambda v: (v["position"][1], v["position"][0]))


def polygon_mask(points, size):
    im = Image.new("1", size); ImageDraw.Draw(im).polygon([tuple(p) for p in points], fill=1)
    return np.asarray(im, dtype=bool)


def infer_rooms(footprint, wall_mask, labels, offset):
    """Rectangular draft cells from nearby walls and selected label positions.

    Unwalled transitions between named zones use seed bisectors, never claim a
    measured wall. Keeping this explicit matters for open kitchen/living plans.
    """
    h, w = footprint.shape
    ox, oy = offset
    result = []
    for label in labels:
        x, y = np.array(label["position"])-[ox, oy]
        ix, iy = int(round(x)), int(round(y))
        if not (0 <= ix < w and 0 <= iy < h and footprint[iy, ix]):
            raise ValueError(f"Label outside footprint: {label['id']}")
        limits = [0, 0, w-1, h-1]; reasons = ["footprint"]*4
        # Median support across a narrow band avoids a single pixel/text hit.
        blocked = wall_mask | ~footprint
        row = blocked[max(0, iy-4):min(h, iy+5)].mean(axis=0) >= .6
        col = blocked[:, max(0, ix-4):min(w, ix+5)].mean(axis=1) >= .6
        for side, values, coordinate in [(0, row, ix), (1, col, iy), (2, row, ix), (3, col, iy)]:
            indices = np.flatnonzero(values)
            near = indices[indices < coordinate-4] if side < 2 else indices[indices > coordinate+4]
            if len(near):
                limits[side] = int(near[-1]+1 if side < 2 else near[0]-1)
                reasons[side] = "image wall/footprint ray"
        for other in labels:
            if other["id"] == label["id"]:
                continue
            qx, qy = np.array(other["position"])-[ox, oy]
            if not (limits[0] <= qx <= limits[2] and limits[1] <= qy <= limits[3]):
                continue
            dx, dy = qx-x, qy-y
            # Label positions in one open region split its functional zones.
            side = (2 if dx > 0 else 0) if abs(dx) > abs(dy) else (3 if dy > 0 else 1)
            value = (qx+x)/2 if side in (0, 2) else (qy+y)/2
            limits[side] = max(limits[side], value) if side < 2 else min(limits[side], value)
            reasons[side] = "unwalled label bisector; review required"
        b = [round(limits[0]+ox, 2), round(limits[1]+oy, 2), round(limits[2]+ox, 2), round(limits[3]+oy, 2)]
        if b[2]-b[0] < 5 or b[3]-b[1] < 5:
            continue
        result.append({"id": label.get("room_id", label["id"]), "name": label.get("name", "미확인 구역"),
                       "bounds": b, "spawn": label["position"], "labelPosition": label["position"],
                       "labelCandidate": label["id"], "boundaryEvidence": reasons, "color": "#ded8cb"})
    return result


def generate(image, cfg):
    crop = cfg["crop"]; x0, y0, x1, y1 = crop
    if not (0 <= x0 < x1 <= image.width and 0 <= y0 < y1 <= image.height):
        raise ValueError("Selection is outside source image")
    params = cfg.get("parameters", {})
    rgb = np.asarray(image.crop(crop).convert("RGB")); gray = np.asarray(image.crop(crop).convert("L"))
    chroma = rgb.max(2).astype(int)-rgb.min(2)
    dark = (gray < params.get("dark_threshold", 110)) & (chroma < 65)
    # Remove coloured callout lines and narrow leader lines BEFORE hole filling.
    fg = (gray < params.get("footprint_threshold", 242)) & (chroma < 65)
    fg = ndi.binary_opening(fg, structure=np.ones((3, 3)))
    close = params.get("footprint_close_px", 7)
    fg = ndi.binary_closing(fg, structure=np.ones((close, close)))
    footprint = ndi.binary_fill_holes(largest(fg))
    footprint = ndi.binary_opening(footprint, structure=np.ones((3, 3)))
    bands, wall_mask = wall_bands(dark & footprint, params.get("minimum_wall_length_px", 18),
                                  params.get("minimum_wall_thickness_px", 2))
    for i, wall in enumerate(bands):
        wall.update(id=f"wall-{i:03d}", evidence="image dark strip; confirm wall versus furniture")
        for key in ("from", "to"):
            wall[key] = (np.array(wall[key])+[x0, y0]).tolist()
    background = ndi.grey_closing(gray, size=(9, 9)).astype(int)
    text_ink = dark | ((background-gray.astype(int) > 22) & (gray < 205))
    labels = text_candidates(text_ink, wall_mask, footprint)
    for i, label in enumerate(labels):
        label.update(id=f"label-{i:03d}", status="unconfirmed text position; not OCR")
        label["position"] = (np.array(label["position"])+[x0, y0]).tolist()
        label["bounds"] = (np.array(label["bounds"])+[x0, y0, x0, y0]).tolist()
    typical = float(np.median([b["thicknessPixels"] for b in bands])) if bands else 4.
    inner = ndi.binary_erosion(footprint, iterations=max(1, round(typical/2)))
    trace = {"schemaVersion": 1, "status": "draft-needs-review", "title": cfg["home"]+" · 자동 도면 초안",
             "sourcePlan": cfg["image"], "sourcePage": cfg.get("source_page"), "video": cfg.get("video"),
             "sourceImageSize": list(image.size), "originPixel": [x0, y0],
             "footprintPixels": contour(footprint, (x0, y0)),
             "outerWallCenterlinePixels": contour(inner, (x0, y0)),
             "outerWallCenterlineMethod": "uniform inset of detected footprint; not measured at openings",
             "walls": bands, "labelCandidates": labels, "rooms": [], "exclusions": [], "openings": [],
             "scaleReference": None, "startPixel": None,
             "uncertainties": ["No metric scale. Wall/furniture and option review required.",
                               "Labels are image glyph groups, not recognized text.",
                               "Doors, safe navigation, service exclusions and video options are not finalized."]}
    trace["rooms"] = infer_rooms(footprint, wall_mask, labels, (x0, y0))
    return trace, footprint, wall_mask


def apply_review(trace, review, footprint, wall_mask, cfg):
    digest = hashlib.sha256((json.dumps(trace, ensure_ascii=False, indent=2, allow_nan=False)+"\n").encode()).hexdigest()
    if review.get("draft_sha256") != digest:
        raise ValueError("Review must bind the original draft SHA256")
    result = copy.deepcopy(trace); coordinate_pairs = 0; actions = []
    width, height = trace["sourceImageSize"]
    def point(value):
        if len(value) != 2 or not np.isfinite(value).all() or not (0 <= value[0] < width and 0 <= value[1] < height):
            raise ValueError("Review coordinate outside source image")
    for label in review.get("add_labels", []):
        point(label["position"])
    for box in review.get("room_bounds", []):
        b = box["bounds"]; point(b[:2]); point(b[2:])
        if b[0] >= b[2] or b[1] >= b[3]:
            raise ValueError("Room rectangle must have positive area")
    for key in ("wall_edits", "add_walls"):
        for wall in review.get(key, []):
            for name in ("from", "to"):
                if name in wall:
                    point(wall[name])
    for key in ("footprintPixels", "outerWallCenterlinePixels"):
        if key in review:
            if len(review[key]) < 3:
                raise ValueError("Footprint needs at least three vertices")
            for p in review[key]:
                point(p)
    # A corrected outline must participate in room inference. Otherwise a room
    # omitted by the initial image flood cannot be restored by a reviewed label.
    if "footprintPixels" in review:
        reviewed_footprint = Image.new("1", (footprint.shape[1], footprint.shape[0]))
        origin = np.array(cfg["crop"][:2])
        ImageDraw.Draw(reviewed_footprint).polygon(
            [tuple(np.array(p) - origin) for p in review["footprintPixels"]], fill=1)
        footprint = np.asarray(reviewed_footprint, bool)
    selected = []
    by_id = {l["id"]: l for l in trace["labelCandidates"]}
    for choice in review.get("labels", []):
        label = copy.deepcopy(by_id[choice["candidate"]]); label.update(room_id=choice["room_id"], name=choice["name"])
        selected.append(label); actions.append({"kind": "select_label", "id": label["id"], "pairs": 0})
    for i, label in enumerate(review.get("add_labels", [])):
        selected.append({**label, "id": f"added-label-{i:03d}"})
        coordinate_pairs += 1; actions.append({"kind": "add_label", "id": selected[-1]["id"], "pairs": 1})
    if len({l["room_id"] for l in selected}) != len(selected) or len({l["id"] for l in selected}) != len(selected):
        raise ValueError("Duplicate room or label selection")
    rejected = set(review.get("reject_walls", []))
    if not rejected <= {w["id"] for w in trace["walls"]}:
        raise ValueError("Unknown rejected wall")
    result["walls"] = [w for w in result["walls"] if w["id"] not in rejected]
    # Rejected text/furniture/option strips must not split the reviewed rooms.
    erase = Image.new("1", (wall_mask.shape[1], wall_mask.shape[0]))
    draw = ImageDraw.Draw(erase); origin = np.array(cfg["crop"][:2])
    for wall in trace["walls"]:
        if wall["id"] in rejected:
            draw.line([tuple(np.array(wall[k])-origin) for k in ("from", "to")],
                      fill=1, width=wall["thicknessPixels"]+2)
    reviewed_mask = wall_mask & ~np.asarray(erase, bool)
    result["rooms"] = infer_rooms(footprint, reviewed_mask, selected, cfg["crop"][:2])
    actions.extend({"kind": "reject_wall", "id": i, "pairs": 0} for i in sorted(rejected))
    for change in review.get("room_bounds", []):
        room = next(r for r in result["rooms"] if r["id"] == change["id"])
        room["bounds"] = change["bounds"]; room["boundaryEvidence"] = ["operator rectangle from source image"]*4
        coordinate_pairs += 2; actions.append({"kind": "room_bounds", "id": change["id"], "pairs": 2})
    for change in review.get("wall_edits", []):
        wall = next(w for w in result["walls"] if w["id"] == change["id"])
        for key in ("from", "to"):
            if key in change:
                wall[key] = change[key]; coordinate_pairs += 1
                actions.append({"kind": "wall_endpoint", "id": wall["id"], "pairs": 1})
    for wall in review.get("add_walls", []):
        result["walls"].append({**wall, "evidence": "operator from source image"})
        coordinate_pairs += 2; actions.append({"kind": "add_wall", "id": wall["id"], "pairs": 2})
    if review.get("wall_edits") or review.get("add_walls"):
        # Recompute before applying explicit room rectangles, so a changed wall
        # actually changes the auto proposal. Rectangle overrides remain final.
        mask_image = Image.new("1", (wall_mask.shape[1], wall_mask.shape[0])); draw = ImageDraw.Draw(mask_image)
        for wall in result["walls"]:
            draw.line([tuple(np.array(wall[k])-origin) for k in ("from", "to")], fill=1,
                      width=max(1, round(wall.get("thicknessPixels", 3))))
        result["rooms"] = infer_rooms(footprint, np.asarray(mask_image, bool), selected, cfg["crop"][:2])
        for change in review.get("room_bounds", []):
            room = next(r for r in result["rooms"] if r["id"] == change["id"])
            room.update(bounds=change["bounds"], boundaryEvidence=["operator rectangle from source image"]*4)
    for key in ("footprintPixels", "outerWallCenterlinePixels"):
        if key in review:
            result[key] = review[key]; coordinate_pairs += len(review[key])
            actions.append({"kind": key, "pairs": len(review[key])})
    result["status"] = "reviewed-draft-not-navigation-ready"
    result["review"] = {"coordinate_pairs": coordinate_pairs, "actions": actions,
                        "note": review.get("note"), "human_interventions": 0,
                        "operator": "codex", "metric_scale_verified": False}
    result["startPixel"] = result["rooms"][0]["spawn"] if result["rooms"] else None
    return result


def overlay(image, trace, crop, output):
    im = image.convert("RGB"); d = ImageDraw.Draw(im)
    d.line([tuple(p) for p in trace["footprintPixels"]]+[tuple(trace["footprintPixels"][0])], fill="#00b8d4", width=2)
    for wall in trace["walls"]:
        d.line([tuple(wall["from"]), tuple(wall["to"])], fill="#e52c71", width=2)
        mid = (np.array(wall["from"])+wall["to"])/2
        d.text(tuple(mid), wall["id"].replace("wall-", "w"), fill="#aa0030", stroke_width=1, stroke_fill="white")
    for room in trace["rooms"]:
        d.rectangle(room["bounds"], outline="#168448", width=1)
    for label in trace["labelCandidates"]:
        x, y = label["position"];d.ellipse((x-2,y-2,x+2,y+2),fill="#0055ff")
        d.text((x+2,y+2), label["id"].replace("label-", "L"), fill="#0033bb", stroke_width=1, stroke_fill="white")
    im.crop(crop).resize(((crop[2]-crop[0])*2, (crop[3]-crop[1])*2)).save(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--review", type=Path)
    args = parser.parse_args(); started = time.monotonic()
    cfg = json.loads(args.config.read_text()); image_path = ROOT / cfg["image"]
    if args.output.exists():
        parser.error("Output already exists; experiment outputs are immutable")
    args.output.mkdir(parents=True)
    dump(args.output/"config.json", cfg)
    try:
        image = Image.open(image_path); trace, footprint, walls = generate(image, cfg)
        dump(args.output/"draft.json", trace)
        draft_sha = sha(args.output/"draft.json")
        if args.review:
            review = json.loads(args.review.read_text())
            if review.get("draft_sha256") != draft_sha:
                raise ValueError("Stale review: draft SHA256 differs")
            trace = apply_review(trace, review, footprint, walls, cfg)
        dump(args.output/"trace.json", trace)
        overlay(image, trace, cfg["crop"], args.output/"overlay.png")
        Image.fromarray((walls*255).astype("uint8")).save(args.output/"wall-mask.png")
        Image.fromarray((footprint*255).astype("uint8")).save(args.output/"footprint-mask.png")
        report = {"home": cfg["home"], "config": str(args.config), "config_sha256": sha(args.config),
                  "image": cfg["image"], "image_sha256": sha(image_path), "draft_sha256": draft_sha,
                  "code_sha256": sha(Path(__file__)),
                  "git_commit": subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip(),
                  "review": str(args.review) if args.review else None,
                  "review_sha256": sha(args.review) if args.review else None,
                  "selection_coordinate_pairs": cfg.get("selection_coordinate_pairs", 2),
                  "correction_coordinate_pairs": trace.get("review", {}).get("coordinate_pairs", 0),
                  "wall_candidates": len(trace["walls"]), "room_candidates": len(trace["rooms"]),
                  "elapsed_seconds": time.monotonic()-started, "status": trace["status"]}
        dump(args.output/"report.json", report); print(json.dumps(report, ensure_ascii=False))
    except Exception as exc:
        dump(args.output/"failure.json", {"error": str(exc), "type": type(exc).__name__})
        raise


if __name__ == "__main__":
    main()
