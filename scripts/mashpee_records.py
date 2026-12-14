"""Mashpee listings for the wellness site, built from the print source of truth
(/workspace/wellness-map/mashpee/mashpee_data.py). Used by build_data.py and add_mashpee.py.
Print no. 38 (Family Kung Fu & Wellness Center) is the existing site record 'family-kung-fu-wellness'
(a Falmouth-print advertiser); it is NOT duplicated — its Mashpee pins point at that id."""
import re, sys
MASHPEE_DIR = "/workspace/wellness-map/mashpee"
EXISTING = {38: "family-kung-fu-wellness"}

SUB = {1: "Salt cave & spa", 2: "Indoor cycling", 3: "Yoga & Pilates studio", 4: "Reformer fitness", 5: "Yoga studio",
       6: "Salon & spa", 7: "Salon & day spa", 8: "Nail salon", 9: "Hair salon", 10: "Spray tanning", 11: "Eyebrow threading",
       12: "Medical aesthetics", 13: "Clean beauty studio", 14: "Massage therapy", 15: "Juice & smoothie bar", 16: "Market",
       17: "Smoothie café", 18: "Café", 19: "Farmers market", 20: "Public library", 21: "Senior center", 22: "Youth club",
       23: "Pilates studio", 24: "Dance studio", 25: "Physical therapy", 26: "Chiropractor", 27: "Acupuncture", 28: "Nail salon",
       29: "Waxing", 30: "Chiropractor", 31: "Peer recovery support", 32: "Community health center", 33: "CrossFit gym",
       34: "Gymnastics", 35: "Physical therapy", 36: "Personal training", 37: "Hair salon", 39: "Recovery community",
       40: "Gym", 41: "Massage & wellness", 42: "Aesthetics", 43: "Trails & reservation", 44: "Historic site",
       45: "Kayak & SUP tours", 46: "State beach", 47: "Town beach", 48: "Wildlife refuge", 49: "Conservation area",
       50: "State reservation", 51: "Town pond beach", 52: "Town pond beach", 53: "Pickleball courts", 54: "Museum",
       55: "Trails & reservation", 56: "Coffee roaster", 57: "Conservation area", 58: "Town recreation"}
HOURS = {1: "Open daily 10 am–7 pm (per its site).",
         19: "Sundays 11 am–3 pm, seasonal (per the market's site).",
         31: "Mon, Wed & Fri 11 am–3 pm (per its site).",
         53: "Closed Nov 1, 2026–Mar 15, 2027 (weather permitting). In season: Sun 9 am–7:30 pm, Mon–Sat 8 am–7:30 pm (per Mashpee Recreation).",
         54: "Mon, Wed & Fri 10 am–4 pm during the 2026 season, Apr 13–Dec 11 (per the Tribe's site).",
         58: "Recreation office Mon–Fri 8:30 am–4:30 pm (per Mashpee Recreation)."}
NOTES = {
    1: "Featured listing. Halotherapy, massage, red light therapy and rituals (per its site).",
    5: "Phone from the studio's site.",
    10: "Book online through the studio's booking page.",
    11: "Phone from the spa's own site.",
    14: "No website found; phone from the Mashpee Commons directory.",
    16: "Details from the Mashpee Commons directory.",
    19: "2026 season dates differ between sources; check the market's site.",
    23: "The phone is a text line for members (per the studio's site). Upstairs in Deer Crossing, above Harper Dance Center.",
    29: "Book through Fresha.",
    30: "No website found; details from directory listings.",
    31: "Free peer support, harm-reduction supplies and Narcan. Look for the purple building (per its site).",
    34: "Address and phone from directory listings.",
    36: "Phone from the gym's site.",
    39: "Recovery coaching, meals and work support.",
    40: "Phone from directory listings.",
    44: "Cared for by the Mashpee Wampanoag Tribe (Tribal Historic Preservation, ext. 197). Please visit respectfully.",
    45: "Book ahead — no walk-ins (per its site).",
    46: "Parking fee from Father's Day weekend (Mass. DCR).",
    47: "Town beach: resident sticker or pass required late June–Labor Day.",
    51: "Town beach: summer sticker or pass rules apply.",
    52: "Town beach on Mashpee-Wakeby Pond: summer sticker or pass rules apply.",
    58: "Beach stickers are sold by the Town Clerk.",
}

def slug(name):
    s = name.lower().replace("&", " and ").replace("'", "").replace("’", "").replace("+", " and ")
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")

def mashpee_records():
    if MASHPEE_DIR not in sys.path:
        sys.path.insert(0, MASHPEE_DIR)
    from mashpee_data import L
    out = []
    for b in L:
        n = b["num"]
        if n in EXISTING: continue
        ads = {"mashpee-commons": b["slot"], "mashpee-town": b["slot"]} if b["slot"] else {}
        addr = b["address"]
        if "Mashpee Commons" in addr: addr = addr.replace("Mashpee Commons", "Mashpee Commons, Mashpee")
        elif "Deer Crossing" in addr and "Mashpee" not in addr: addr = addr + ", Mashpee"
        if "Mashpee" not in addr: addr = addr + ", Mashpee"
        out.append({
            "id": slug(b["name"]), "name": b["name"], "town": "Mashpee", "category": b["category"], "subcategory": SUB.get(n, ""),
            "address": addr + ", MA",
            "phone": b["phone"], "website": b["website"],
            "offers": b["tagline"].replace(" · ", ", ") + ".", "hours": HOURS.get(n, ""), "specials": "",
            "featured": n == 1, "on_print": True, "community_ad": False,
            "notes_public": NOTES.get(n, ""), "lat": b["lat"], "lon": b["lon"], "ads": ads,
            "print_no": n, "print_side": b["side"],
        })
    return out
