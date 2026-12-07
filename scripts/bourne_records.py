"""Bourne listings for the wellness site, built from the print source of truth
(/workspace/wellness-map/bourne/bourne_data.py). Used by build_data.py and add_bourne.py."""
import re, sys
BOURNE_DIR = "/workspace/wellness-map/bourne"

SUB = {1: "Bike shop & rentals", 2: "Brow bar & spa", 3: "Restaurant", 4: "Physical therapy", 5: "Group fitness studio",
       6: "Coffee roaster & café", 7: "Martial arts club", 8: "Dance & fitness studio", 9: "Salon", 10: "Chiropractor",
       11: "Bike rentals", 12: "Town recreation", 13: "Senior center", 14: "Martial arts", 15: "Medical aesthetics",
       16: "Massage & sauna", 17: "Nutrition bar", 18: "Physical therapy", 19: "Smoothie & açaí bar", 20: "Farmers market",
       21: "Bike path", 22: "Public library", 23: "Museum", 24: "Personal training", 25: "Town beach", 26: "Town beach",
       27: "Physical therapy", 28: "Esthetics & laser", 29: "Gym", 30: "Seafood market & restaurant", 31: "Town beach",
       32: "Pilates studio", 33: "Massage therapy", 34: "Massage & facials", 35: "Kayak & SUP rentals", 36: "Chiropractor",
       37: "Café", 38: "Town beach", 39: "Town beach", 40: "Recovery & mental health", 41: "CrossFit gym", 42: "Café",
       43: "Farm stand", 44: "Community arts center", 45: "Seafood restaurant", 46: "Organic farm stand", 47: "Canal-side park",
       48: "Butterfly habitat", 49: "Farmers market", 50: "Personal training", 51: "Salon", 52: "Acupuncture & massage",
       53: "Tanning salon", 54: "Beach", 55: "Ice arena"}
HOURS = {20: "Thursdays 5–8 pm, late June–August (2026 season, per the Town of Bourne calendar).",
         49: "Tuesdays 10 am–2 pm, June–October (2026 season, per the market's site)."}
NOTES = {
    5: "Entrance is the garage door behind 93 Main St (per the studio's site).",
    8: "Rear unit at 155 Main St.",
    12: "Classes are listed on the Bourne Recreation registration site.",
    13: "Senior classes change each season — see the Council on Aging newsletter.",
    14: "No phone or website found; listed at the Community Building, 239 Main St.",
    16: "By appointment.",
    17: "No website found; details from directory listings.",
    18: "The practice's site notes it is now under new ownership (Connections Physical Therapy).",
    21: "Run by the U.S. Army Corps of Engineers; paved service roads on both banks of the canal.",
    23: "Seasonal, late May to mid-October, Thursday–Sunday.",
    28: "The phone on the practice's page is a central (954) booking line.",
    32: "The phone is a text line (per the studio's site).",
    33: "Inside Pocasset Office Suites. By appointment.",
    34: "No own website — book through Fresha.",
    40: "Local line 508-563-4600 per listings; main line shown.",
    43: "Seasonal farm stand.",
    45: "Seasonal waterfront restaurant.",
    46: "Seasonal farm stand (through mid-October per the farm).",
    48: "The live butterfly habitat was closed for the 2026 season; gift shop open (per its site).",
    52: "Address and phone from directory listings; no website confirmed.",
}

def slug(name):
    s = name.lower().replace("&", " and ").replace("'", "").replace("’", "")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

def bourne_records():
    if BOURNE_DIR not in sys.path:
        sys.path.insert(0, BOURNE_DIR)
    from bourne_data import L
    out = []
    for b in L:
        n = b["num"]
        name = b["name"].replace("Gosnold Behavioral Health - Bourne", "Gosnold Behavioral Health (Bourne)")
        ads = {"bourne-downtown": b["slot"], "bourne-town": b["slot"]} if b["slot"] else {}
        out.append({
            "id": slug(name) if slug(name) not in ("monument-beach", "sagamore-beach") else slug(name) + "-bourne",
            "name": name, "town": "Bourne", "category": b["category"], "subcategory": SUB.get(n, ""),
            "address": b["address"] + ("" if "MA" in b["address"] else ", MA"),
            "phone": b["phone"], "website": b["website"],
            "offers": b["tagline"].replace(" · ", ", ") + ".", "hours": HOURS.get(n, ""), "specials": "",
            "featured": n == 1, "on_print": True, "community_ad": False,
            "notes_public": NOTES.get(n, ""), "lat": b["lat"], "lon": b["lon"], "ads": ads,
            "print_no": n, "print_side": b["side"],
        })
    return out
