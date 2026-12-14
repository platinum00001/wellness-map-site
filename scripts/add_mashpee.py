"""Merge Mashpee into the live site data without re-running the Falmouth/Woods Hole/Bourne builds.
- data/businesses.json : replace town=="Mashpee" records that came from the Mashpee print (print_no set) with mashpee_records() (+ embed check);
                         the pre-existing Falmouth-print record 'family-kung-fu-wellness' is left untouched
- data/config.json     : Mashpee town, two boards, greaterMashpee street grid
- data/pins.json       : two Mashpee boards, pins locked to the drawn pin pixel positions from render_mashpee.py
- maps/mashpee-*.jpg   : 1600px board images from the 300 dpi print trims"""
import json, time, sys
from pathlib import Path
from PIL import Image
sys.path.insert(0, str(Path(__file__).parent))
from mashpee_records import mashpee_records, EXISTING
from add_bourne_embed import check_embed
Image.MAX_IMAGE_PIXELS = None
SITE = Path("/workspace/wellness-site"); MD = Path("/workspace/wellness-map/mashpee")

bj = json.loads((SITE / "data/businesses.json").read_text())
before = {b["id"]: json.dumps(b, sort_keys=True) for b in bj["businesses"] if not (b["town"] == "Mashpee" and b.get("print_no"))}
old = [b for b in bj["businesses"] if not (b["town"] == "Mashpee" and b.get("print_no"))]
prev_embed = {b["website"]: b.get("embeddable") for b in bj["businesses"] if b["town"] == "Mashpee" and b.get("print_no")}
recs = mashpee_records()
ids = {b["id"] for b in old}
cache = {}
for r in recs:
    if r["id"] in ids: r["id"] += "-mashpee"
    u = r["website"]
    if not u:
        r["embeddable"] = ""; continue
    if u not in cache:
        cache[u] = prev_embed.get(u) or check_embed(u); time.sleep(0.15)
    r["embeddable"] = cache[u]
bj["businesses"] = old + sorted(recs, key=lambda b: (0 if b["featured"] else 1, b["name"].lower()))
after = {b["id"]: json.dumps(b, sort_keys=True) for b in old}
assert before == after, "non-Mashpee-print records changed"
(SITE / "data/businesses.json").write_text(json.dumps(bj, indent=2, ensure_ascii=False))
print("businesses", len(bj["businesses"]), "mashpee new", len(recs), "embed", {k: list(cache.values()).count(k) for k in set(cache.values())})

for side, bid in (("SIDE1-front", "mashpee-commons"), ("SIDE2-back", "mashpee-town")):
    im = Image.open(MD / f"deliverables-print/Mashpee-Wellness-Map-11x17_{side}_300dpi.png").convert("RGB")
    im.resize((1600, 1035), Image.LANCZOS).save(SITE / f"maps/{bid}.jpg", quality=88, optimize=True, progressive=True)

cfg = json.loads((SITE / "data/config.json").read_text())
cfg["title"] = "Falmouth, Woods Hole, Bourne & Mashpee Health & Wellness Map"
if not any(t["id"] == "Mashpee" for t in cfg["towns"]): cfg["towns"].append({"id": "Mashpee", "label": "Mashpee"})
cfg["greaterMashpee"] = {"west": -70.555, "south": 41.535, "east": -70.43, "north": 41.695, "cols": 10, "rows": 12}
P1 = json.loads((MD / "out/mashpee_side1_300_pins.json").read_text()); P2 = json.loads((MD / "out/mashpee_side2_300_pins.json").read_text())
boards = [
    {"id": "mashpee-commons", "label": "Mashpee Commons · Rotary", "town": "Mashpee", "image": "maps/mashpee-commons.jpg",
     "width": 1600, "height": 1035, "mapRect": P1["mapRect"], "geo": {"west": -70.5265, "south": 41.599, "east": -70.4555, "north": 41.636},
     "grid": {"cols": 10, "rows": 8},
     "street": {"west": -70.53, "south": 41.598, "east": -70.452, "north": 41.638, "cols": 10, "rows": 8}, "aspect": [17, 11]},
    {"id": "mashpee-town", "label": "Ponds, Bays & South Cape", "town": "Mashpee", "image": "maps/mashpee-town.jpg",
     "width": 1600, "height": 1035, "mapRect": P2["mapRect"], "geo": {"west": -70.651, "south": 41.541, "east": -70.337, "north": 41.692},
     "grid": {"cols": 10, "rows": 8}, "street": dict(cfg["greaterMashpee"]), "aspect": [17, 11]},
]
cfg["boards"] = [b for b in cfg["boards"] if b["town"] != "Mashpee"] + boards
(SITE / "data/config.json").write_text(json.dumps(cfg, indent=2, ensure_ascii=False))

pins = json.loads((SITE / "data/pins.json").read_text())
allrecs = [(r["id"], r["print_no"], r["print_side"]) for r in recs] + [(eid, n, 1) for n, eid in EXISTING.items()]
for bid, P, side in (("mashpee-commons", P1, 1), ("mashpee-town", P2, 2)):
    pp = {}
    for rid, n, ps in allrecs:
        d = P["pins"].get(str(n))
        if d:
            pp[rid] = {"on": True, "x": d["x"], "y": d["y"], "drawn": True, "print_no": n, "anchor_x": d["anchor_x"], "anchor_y": d["anchor_y"]}
        else:
            pp[rid] = {"on": False, "reason": "other-side" if ps != side else "not-drawn"}
    pins["boards"][bid] = {"mapRect": P["mapRect"], "reserved": P["reserved"], "warped": side == 1, "pins": pp}
    print(bid, "on", sum(1 for v in pp.values() if v["on"]))
(SITE / "data/pins.json").write_text(json.dumps(pins, indent=2))
