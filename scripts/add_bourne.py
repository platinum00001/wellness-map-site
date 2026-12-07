"""Merge Bourne into the live site data without re-running the Falmouth/Woods Hole build.
- data/businesses.json : replace town=="Bourne" records with bourne_records() (+ embed check)
- data/config.json     : Bourne town, two boards, greaterBourne street grid
- data/pins.json       : two Bourne boards, pins locked to the drawn pin pixel positions from render_bourne.py
- maps/bourne-*.jpg    : 1600px board images from the 300 dpi print trims"""
import json, ssl, time, re, sys, urllib.request, urllib.parse, urllib.error
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from bourne_records import bourne_records
Image.MAX_IMAGE_PIXELS = None
SITE = Path("/workspace/wellness-site"); BD = Path("/workspace/wellness-map/bourne")
CTX = ssl.create_default_context()

def check_embed(url):
    if not url: return "no"
    host = urllib.parse.urlparse(url).hostname or ""
    if any(h in host for h in ("facebook.com", "fb.com", "instagram.com", "yelp.com")): return "no"
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": "Mozilla/5.0 (compatible; WellnessMapBot/1.0)"})
        try:
            with urllib.request.urlopen(req, context=CTX, timeout=10) as resp:
                h = {k.lower(): v for k, v in resp.headers.items()}
                xfo = h.get("x-frame-options", "").lower(); csp = h.get("content-security-policy", "").lower()
                if xfo in ("deny", "sameorigin"): return "no"
                m = re.search(r"frame-ancestors\s+([^;]+)", csp)
                if m:
                    v = m.group(1).strip()
                    return "yes" if "*" in v.split() else "no"
                return "yes"
        except urllib.error.HTTPError as e:
            if e.code in (405, 403, 401) and method == "HEAD": continue
            h = {k.lower(): v for k, v in e.headers.items()} if e.headers else {}
            if h.get("x-frame-options", "").lower() in ("deny", "sameorigin"): return "no"
            if e.code in (301, 302, 303, 307, 308): continue
            return "unknown"
        except Exception:
            if method == "HEAD": continue
            return "unknown"
    return "unknown"

# ---- businesses
bj = json.loads((SITE / "data/businesses.json").read_text())
old = [b for b in bj["businesses"] if b["town"] != "Bourne"]
prev_embed = {b["website"]: b.get("embeddable") for b in bj["businesses"] if b["town"] == "Bourne"}
recs = bourne_records()
ids = {b["id"] for b in old}
cache = {}
for r in recs:
    if r["id"] in ids: r["id"] += "-bourne"
    u = r["website"]
    if not u:
        r["embeddable"] = ""
        continue
    if u not in cache:
        cache[u] = prev_embed.get(u) or check_embed(u); time.sleep(0.15)
    r["embeddable"] = cache[u]
bj["businesses"] = old + sorted(recs, key=lambda b: (0 if b["featured"] else 1, b["name"].lower()))
(SITE / "data/businesses.json").write_text(json.dumps(bj, indent=2, ensure_ascii=False))
print("businesses", len(bj["businesses"]), "bourne", len(recs), "embed", {k: list(cache.values()).count(k) for k in set(cache.values())})

# ---- board images
for side, bid in (("SIDE1-front", "bourne-downtown"), ("SIDE2-back", "bourne-town")):
    im = Image.open(BD / f"deliverables-print/Bourne-Wellness-Map-11x17_{side}_300dpi.png").convert("RGB")
    im.resize((1600, 1035), Image.LANCZOS).save(SITE / f"maps/{bid}.jpg", quality=88, optimize=True, progressive=True)

# ---- config
cfg = json.loads((SITE / "data/config.json").read_text())
cfg["title"] = "Falmouth, Woods Hole & Bourne Health & Wellness Map"
if not any(t["id"] == "Bourne" for t in cfg["towns"]): cfg["towns"].append({"id": "Bourne", "label": "Bourne"})
cfg["greaterBourne"] = {"west": -70.675, "south": 41.645, "east": -70.495, "north": 41.815, "cols": 12, "rows": 12}
P1 = json.loads((BD / "out/bourne_side1_300_pins.json").read_text()); P2 = json.loads((BD / "out/bourne_side2_300_pins.json").read_text())
boards = [
    {"id": "bourne-downtown", "label": "Buzzards Bay · Main Street", "town": "Bourne", "image": "maps/bourne-downtown.jpg",
     "width": 1600, "height": 1035, "mapRect": P1["mapRect"], "geo": {"west": -70.6385, "south": 41.728, "east": -70.5835, "north": 41.762},
     "grid": {"cols": 10, "rows": 8},
     "street": {"west": -70.635, "south": 41.728, "east": -70.585, "north": 41.762, "cols": 10, "rows": 8}, "aspect": [17, 11]},
    {"id": "bourne-town", "label": "The Canal, Bridges & Villages", "town": "Bourne", "image": "maps/bourne-town.jpg",
     "width": 1600, "height": 1035, "mapRect": P2["mapRect"], "geo": {"west": -70.735, "south": 41.659, "east": -70.43, "north": 41.805},
     "grid": {"cols": 10, "rows": 8}, "street": dict(cfg["greaterBourne"]), "aspect": [17, 11]},
]
cfg["boards"] = [b for b in cfg["boards"] if b["town"] != "Bourne"] + boards
(SITE / "data/config.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False))

# ---- pins (drawn positions)
pins = json.loads((SITE / "data/pins.json").read_text())
for bid, P, side in (("bourne-downtown", P1, 1), ("bourne-town", P2, 2)):
    pp = {}
    for r in recs:
        d = P["pins"].get(str(r["print_no"]))
        if d:
            pp[r["id"]] = {"on": True, "x": d["x"], "y": d["y"], "drawn": True, "print_no": r["print_no"],
                           "anchor_x": d["anchor_x"], "anchor_y": d["anchor_y"]}
        else:
            pp[r["id"]] = {"on": False, "reason": "other-side" if r["print_side"] != side else "not-drawn"}
    pins["boards"][bid] = {"mapRect": P["mapRect"], "reserved": P["reserved"], "warped": side == 1, "pins": pp}
    print(bid, "on", sum(1 for v in pp.values() if v["on"]))
(SITE / "data/pins.json").write_text(json.dumps(pins, indent=2))
