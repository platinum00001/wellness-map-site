#!/usr/bin/env python3
"""Build businesses.json: merge curated lists, print ads, v2 additions. No invented facts."""
from __future__ import annotations

import csv, json, re, time, ssl, urllib.request, urllib.parse, urllib.error
from pathlib import Path

ROOT = Path("/workspace/wellness-site")
OUT = ROOT / "data" / "businesses.json"
UA = "FalmouthWellnessMap/1.0 (local build; contact jamessweetci@gmail.com)"

def norm(s: str) -> str:
    s = (s or "").lower().replace("–", "-").replace("—", "-").replace("’", "'")
    s = re.sub(r"[^a-z0-9+& ]+", " ", s)
    s = re.sub(r"\b(the|llc|inc|studio|studios|of|and|&)\b", " ", s)
    return re.sub(r"\s+", " ", s).strip()

def clean_url(u: str) -> str:
    if not u:
        return ""
    u = u.strip()
    # take first URL-like token; drop parenthetical notes
    u = re.split(r"\s*\(|\s*;|, Facebook", u)[0].strip()
    low = u.lower()
    if low in {"n/a", "na", "see site", "see tripadvisor listing", "see directory", "unverified"}:
        return ""
    if " not verified" in low or "url not directly" in low:
        u = re.sub(r"\s*\(.*$", "", u).strip()
    if u and not u.startswith("http"):
        u = "https://" + u
    return u.rstrip(".")

def clean_phone(p: str) -> str:
    if not p:
        return ""
    p = p.strip()
    low = p.lower()
    if any(x in low for x in ("unverified", "see site", "n/a", "see directory")):
        return ""
    # if two numbers separated by slash, keep first complete one
    p = p.replace("+1-", "").replace("+1 ", "")
    # Extract first (or only) 10-digit number
    digits = re.sub(r"\D", "", p)
    if len(digits) >= 11 and digits.startswith("1"):
        digits = digits[1:]
    if len(digits) >= 10:
        d = digits[:10]
        return f"{d[:3]}-{d[3:6]}-{d[6:]}"
    return ""

def slug(name: str) -> str:
    s = re.sub(r"[^a-z0-9]+", "-", name.lower())
    return s.strip("-")

# ---------------------------------------------------------------------------
# Coordinate lookup from existing geocoded CSVs
# ---------------------------------------------------------------------------
COORDS: dict[str, tuple[float, float]] = {}

def add_coord(name: str, lat, lon):
    if not lat or not lon:
        return
    try:
        COORDS[norm(name)] = (float(lat), float(lon))
    except (TypeError, ValueError):
        pass

for path in (
    "/workspace/falmouth-wellness-map/side1-downtown/businesses_wellness.csv",
    "/workspace/falmouth-wellness-map/side2-town/businesses_wellness.csv",
):
    with open(path, newline="", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            add_coord(r["name"], r.get("lat"), r.get("lon"))

with open("/workspace/wellness-map/woods-hole/businesses.csv", newline="", encoding="utf-8") as f:
    for r in csv.DictReader(f):
        add_coord(r["name"], r.get("lat"), r.get("lon"))

# aliases
for a, b in [
    ("Open Doors Yoga Studios – Falmouth", "open doors yoga falmouth"),
    ("Open Doors Yoga", "open doors yoga falmouth"),
    ("rooted Hot Yoga Falmouth", "gratitude hot yoga aka rooted hot yoga falmouth"),
    ("Rooted Hot Yoga Falmouth", "gratitude hot yoga aka rooted hot yoga falmouth"),
    ("SWEAT Studio Cape Cod", "sweat cape cod"),
    ("Rocky's Gym & Fitness", "rocky s gym"),
    ("The Blended Berry – Falmouth", "blended berry falmouth"),
    ("The Blended Berry", "blended berry falmouth"),
    ("Cape Cod MediSpa", "cape cod medispa cape cod aesthetics"),
    ("Pie in the Sky Bakery & Café", "pie in sky bakery caf"),
    ("The Captain Kidd", "captain kidd"),
    ("Mulcahy Family Chiropractic", "blooming lotus yoga"),  # same 704 Main St building
    ("Main Street Barbershop", "main street barber shop"),
    ("Tanorama Falmouth", "tanorama"),
    ("Walko Chiropractic & Nutrition, PC", "walko chiropractic nutrition"),
    ("Bay State Physical Therapy – Falmouth", "bay state physical therapy falmouth"),
    ("SL Sprays", "sl sprays falmouth"),
    ("Falmouth Sports Center Health Club", "falmouth sports center"),
    ("Higher Ground Fitness – Falmouth", "higher ground fitness"),
]:
    n = norm(a) if " " in a and a[0].isupper() else a
    key = norm(a)
    if b in COORDS and key not in COORDS:
        COORDS[key] = COORDS[b]
    if a in COORDS:
        pass

# Blooming Lotus was closed; we only reused its coords for Mulcahy (same address).
# Recovery in Motion is at Gus Canty:
COORDS[norm("Recovery in Motion Cape Cod")] = (41.554864, -70.602431)
COORDS[norm("Falmouth Taekwondo")] = (41.554864, -70.602431)  # same Gus Canty Center

def lookup_coord(name: str, address: str = ""):
    k = norm(name)
    if k in COORDS:
        return COORDS[k]
    # fuzzy: startswith / contains
    for key, val in COORDS.items():
        if k in key or key in k:
            return val
    return None

# ---------------------------------------------------------------------------
# Business records. offers / hours / specials / phones only from source data.
# ---------------------------------------------------------------------------
# category keys used in the UI:
# fitness, beauty, nutrition, spa, heal, outdoor, shop, stay, community, other

BIZ = []

def add(**kw):
    name = kw["name"]
    website = clean_url(kw.get("website") or "")
    phone = clean_phone(kw.get("phone") or "")
    # Cape Island Café phone is locked
    if "cape island" in name.lower():
        phone = "774-247-5263"
        website = website or "https://capeislandcafe.com/"
    rec = {
        "id": kw.get("id") or slug(name),
        "name": name,
        "town": kw["town"],  # Falmouth | Woods Hole | Mashpee
        "category": kw["category"],
        "subcategory": kw.get("subcategory") or "",
        "address": (kw.get("address") or "").strip(),
        "phone": phone,
        "website": website,
        "offers": (kw.get("offers") or "").strip(),
        "hours": (kw.get("hours") or "").strip(),
        "specials": (kw.get("specials") or "").strip(),
        "featured": bool(kw.get("featured")),
        "on_print": bool(kw.get("on_print")),
        "community_ad": bool(kw.get("community_ad")),
        "notes_public": (kw.get("notes_public") or "").strip(),
        "lat": kw.get("lat"),
        "lon": kw.get("lon"),
        "ads": kw.get("ads") or {},  # {boardId: slot}
    }
    if rec["lat"] is None or rec["lon"] is None:
        c = lookup_coord(name, rec["address"])
        if c:
            rec["lat"], rec["lon"] = c
    BIZ.append(rec)
    return rec

# ===== FALMOUTH — Fitness / Yoga / Pilates =====
add(name="SWEAT Studio Cape Cod", town="Falmouth", category="fitness",
    subcategory="Fitness studio", address="661 Main St, Falmouth, MA 02540",
    website="https://www.sweatstudiocapecod.fitness/", phone="774-392-2686",
    offers="Boxing, kickboxing, bootcamp, barre, cycling, and personal training.",
    featured=True, on_print=False)

add(name="Anytime Fitness Falmouth", town="Falmouth", category="fitness",
    subcategory="Gym", address="614 Main St, Falmouth, MA 02540",
    website="https://www.anytimefitness.com/", phone="",
    offers="24-hour fitness club on Main Street.",
    notes_public="Phone not verified on the official site.")

add(name="Falmouth Sports Center Health Club", town="Falmouth", category="fitness",
    subcategory="Gym", address="33 Highfield Dr, Falmouth, MA 02540",
    website="http://falmouthsportscenter.com/", phone="508-548-7384",
    offers="9,000 sq ft gym since 1980, with tennis; also houses TJO Sports physical therapy.")

add(name="Planet Fitness Falmouth", town="Falmouth", category="fitness",
    subcategory="Gym", address="13 Davis Straits, Falmouth, MA 02540",
    website="https://www.planetfitness.com/gyms/falmouth-ma", phone="774-612-3923",
    offers="National-chain gym on Route 28 / Davis Straits.")

add(name="Rocky's Gym & Fitness", town="Falmouth", category="fitness",
    subcategory="Gym", address="610 E Falmouth Hwy, East Falmouth, MA 02536",
    website="", phone="508-444-6421",
    offers="Full gym: free weights, squat racks and a deadlift platform, strength machines, cardio, boxing (Salty Dog Boxing), and personal training. Owner Paul “Rocky” Rodriques; open since 2006.",
    hours="Mon–Fri 5am–9pm, Sat–Sun 7am–7pm",
    featured=True, on_print=True,
    ads={"falmouth-downtown": "L1", "falmouth-town": "L1", "woods-hole": "L2", "woods-hole-zoom": "L2"})

add(name="Refuge Fitness", town="Falmouth", category="fitness",
    subcategory="Fitness studio", address="367 Main St, Falmouth, MA 02540",
    website="https://myrefugefitness.com/", phone="508-665-3980",
    offers="Personal training and community strength training.",
    on_print=True,
    ads={"falmouth-downtown": "R4", "falmouth-town": "R4"})

add(name="rooted Hot Yoga Falmouth", town="Falmouth", category="fitness",
    subcategory="Yoga", address="80 Davis Straits, Unit 103, Falmouth, MA 02540",
    website="https://www.rootedhotyogafalmouth.com/", phone="508-314-6073",
    offers="Hot yoga studio (formerly Gratitude Hot Yoga, same studio ownership).",
    featured=True)

add(name="Open Doors Yoga Studios – Falmouth", town="Falmouth", category="fitness",
    subcategory="Yoga", address="205 Worcester Ct, Falmouth, MA 02540",
    website="https://www.opendoorsyogastudios.com/falmouth", phone="508-695-9642",
    offers="Group yoga, including restorative yin, plus private sessions and workshops.",
    featured=True, on_print=True,
    ads={"falmouth-downtown": "T1", "falmouth-town": "T1"})

add(name="LIFT Aerial Yoga Loft", town="Falmouth", category="fitness",
    subcategory="Yoga", address="95 Club Valley Dr, East Falmouth, MA 02536",
    website="https://www.liftaerialyogaloft.com/", phone="774-643-5438",
    offers="Aerial yoga in East Falmouth.",
    on_print=True,
    ads={"falmouth-downtown": "T2", "falmouth-town": "T2"})

add(name="Fitness Directions", town="Falmouth", category="fitness",
    subcategory="Pilates", address="27 Falmouth Heights Rd, Falmouth, MA 02540",
    website="https://www.fitnessdirections.com/", phone="508-495-6500",
    offers="Classical Pilates (reformer and chair), barre, spin, HIIT, and nutrition counseling.",
    featured=True)

add(name="Higher Ground Fitness – Falmouth", town="Falmouth", category="fitness",
    subcategory="Pilates", address="310 Dillingham Ave, Falmouth, MA 02540",
    website="https://www.highergroundfitness.com/", phone="",
    offers="Athletic Pilates.",
    notes_public="Website URL was not independently verified in the source list. Phone not listed.")

add(name="UptownBody Cape Cod", town="Falmouth", category="fitness",
    subcategory="Pilates", address="417 Palmer Ave, Unit 3, Falmouth, MA 02540",
    website="https://www.uptownbodycapecod.com/", phone="",
    offers="Private classical Pilates, by appointment (waitlist).")

add(name="Falmouth Pilates", town="Falmouth", category="fitness",
    subcategory="Pilates", address="24 Spring Bars Rd, Suite B-100, Falmouth, MA 02540",
    website="https://www.falmouthpilates.com/", phone="",
    offers="Pilates studio. No public phone listed; contact through the website.")

add(name="Daniel Gracie Academy Falmouth", town="Falmouth", category="fitness",
    subcategory="Martial arts", address="7 Davis Straits, Falmouth, MA 02540",
    website="https://daniel-gracie.com/falmouth/", phone="774-349-4058",
    offers="Brazilian jiu-jitsu, fitness boxing, Muay Thai, and kids' classes. Reviews also mention a juice and smoothie bar.",
    featured=True)

add(name="Falmouth Taekwondo", town="Falmouth", category="fitness",
    subcategory="Martial arts", address="790 Main St (Gus Canty Center), Falmouth, MA 02540",
    website="https://www.falmouthtaekwondo.com/", phone="774-521-7300",
    offers="Taekwondo at the Falmouth Recreation / Gus Canty Center. First class free.")

add(name="Seven Stars Academy of Martial Arts", town="Falmouth", category="fitness",
    subcategory="Martial arts", address="10 Rose Morin Ln, Falmouth, MA 02540",
    website="https://sevenstarsacademyofmartialarts.com/", phone="508-540-7991",
    offers="Tang Soo Do, Tai Chi, and Qi Gong.")

# ===== Beauty / Skin / Tanning =====
add(name="Bellezza Salon Medspa", town="Falmouth", category="beauty",
    subcategory="Day spa & salon", address="221 Main St, Falmouth, MA 02540",
    website="https://spabellezza.com/", phone="508-299-8300",
    offers="Hair, day spa (massage, nails, lashes), facials, medical aesthetics, and airbrush tanning.",
    featured=True, on_print=True,
    ads={"falmouth-downtown": "T3", "falmouth-town": "T3"})

add(name="Cape Cod MediSpa (Cape Cod Aesthetics)", town="Falmouth", category="beauty",
    subcategory="Skin care & medspa", address="352 Main St, Unit 6, Falmouth, MA 02540",
    website="https://www.capecodaesthetics.com/", phone="508-680-7004",
    offers="Physician-led skin care (Dr. Kathryn Dalton), including HydraFacial, laser and skin treatments, Ultherapy, and injectables.",
    featured=True, on_print=True,
    ads={"falmouth-downtown": "T4", "falmouth-town": "T4"})

add(name="Natalia Ribeiro Aesthetic", town="Falmouth", category="beauty",
    subcategory="Skin care", address="200 Main St, Office 205, Suite 02, Falmouth, MA 02540",
    website="https://nraesthetic.com/", phone="508-560-6299",
    offers="HydraFacial, LED, peels, and dermaplaning.")

add(name="Headlines Salon and Day Spa", town="Falmouth", category="beauty",
    subcategory="Day spa & salon", address="218 Main St, Falmouth, MA 02540",
    website="https://www.headlinessalonanddayspa.com/", phone="508-457-1100",
    offers="Salon, facials, and massage.",
    notes_public="Confirm the business is currently operating; awards listed on the site stop at 2018.")

add(name="Euphoria Organic Hair Salon", town="Falmouth", category="beauty",
    subcategory="Hair salon", address="305 Main St, Falmouth, MA 02540",
    website="https://www.euphoriaorganicsalon.com/", phone="508-548-0685",
    offers="Organic and natural-product hair salon, across from Falmouth Public Library.",
    featured=True)

add(name="Main Street Barbershop", town="Falmouth", category="beauty",
    subcategory="Barber", address="375 Main St & 614 Main St Unit A2, Falmouth, MA 02540",
    website="https://www.mainstbarbershop.com/", phone="508-548-4900",
    offers="Two Main Street locations; walk-ins welcome.",
    featured=True,
    notes_public="A second phone listed in the source data is 508-292-2814.")

add(name="Tanorama Falmouth", town="Falmouth", category="beauty",
    subcategory="Tanning", address="365 Main St, Falmouth, MA 02540",
    website="https://www.tanoramafalmouth.net/", phone="508-495-9905",
    offers="Boutique tanning and spray tans on Main Street.",
    featured=True, on_print=True,
    ads={"falmouth-downtown": "R1", "falmouth-town": "R1", "woods-hole": "R1", "woods-hole-zoom": "R1"})

add(name="SL Sprays", town="Falmouth", category="beauty",
    subcategory="Tanning", address="13 Falmouth Heights Rd, Unit 6, Falmouth, MA 02540",
    website="https://www.slsprays.com/", phone="508-403-0050",
    offers="Custom airbrush spray tans.")

# ===== Nutrition / Food =====
add(name="Café Grounded", town="Falmouth", category="nutrition",
    subcategory="Café & juice bar", address="281 Main St, Falmouth, MA 02540",
    website="https://cafe-grounded.com/", phone="774-612-3970",
    offers="Family-owned coffee and fresh juice bar, with Brazilian-style açaí bowls.",
    hours="7am–4pm",
    featured=True)

add(name="The Blended Berry – Falmouth", town="Falmouth", category="nutrition",
    subcategory="Café & juice bar", address="56 Davis Straits, Falmouth, MA 02540",
    website="https://www.theblendedberry.com/", phone="508-388-7121",
    offers="Açaí and pitaya bowls, smoothies, and juice.")

add(name="Devour Eatery", town="Falmouth", category="nutrition",
    subcategory="Healthy restaurant", address="352 Main St, Suite 3, Falmouth, MA 02540",
    website="https://www.devoureatery.com/", phone="508-540-5900",
    offers="Scratch kitchen with vegan and vegetarian dishes, extensive gluten-free options, smoothies, and bowls. Compostable packaging.",
    hours="Mon–Sat 11am–3pm",
    featured=True)

add(name="Pickle Jar Kitchen", town="Falmouth", category="nutrition",
    subcategory="Healthy restaurant", address="170 Main St, Falmouth, MA 02540",
    website="https://www.picklejarkitchen.com/", phone="",
    offers="Wholesome breakfast and lunch, with vegan options.",
    hours="Thu–Mon from 9am")

add(name="Cape Island Café", town="Falmouth", category="nutrition",
    subcategory="Healthy restaurant", address="316 Gifford St, Falmouth, MA 02540",
    website="https://capeislandcafe.com/", phone="774-247-5263",
    offers="Healthy bowls, wraps, and salads.",
    featured=True, on_print=True,
    ads={"falmouth-downtown": "R3", "falmouth-town": "R3", "woods-hole": "L5", "woods-hole-zoom": "L5"})

add(name="Windfall Market", town="Falmouth", category="nutrition",
    subcategory="Market", address="77 Scranton Ave, Falmouth, MA 02540",
    website="https://www.windfallmarket.com/", phone="508-548-0099",
    offers="Independent grocer with produce, bakery, deli, and prepared foods. A short walk from Main Street toward the harbor.",
    featured=True)

add(name="Vital Nutrition", town="Falmouth", category="nutrition",
    subcategory="Market", address="358 Gifford St, Falmouth, MA 02540",
    website="http://www.vitalnutritioncapecod.com/", phone="508-548-8862",
    offers="Vitamins, herbs, natural body care, and supplements. In business 27 years. Homeport Plaza.",
    on_print=True,
    ads={"falmouth-downtown": "T5", "falmouth-town": "T5"})

add(name="Falmouth Farmers Market", town="Falmouth", category="nutrition",
    subcategory="Market", address="Marine Park, 180 Scranton Ave, Falmouth, MA 02540",
    website="https://falmouthfarmersmarket.com/", phone="",
    offers="Outdoor farmers market on the harbor, plus a winter market on Sundays at Mullen Hall.",
    hours="Thursdays 11am–3pm, May–October (2026 season ended October 15)",
    notes_public="Seasonal. Check the website for the current season.")

add(name="The Clam Man", town="Falmouth", category="nutrition",
    subcategory="Seafood market", address="15 Boxwood Cir, Falmouth, MA 02540",
    website="https://theclamman.com/", phone="508-548-6044",
    offers="Fresh, local, family-run seafood market.",
    on_print=True,
    ads={"falmouth-downtown": "B1", "falmouth-town": "B1"})

add(name="DaSilva Farms", town="Falmouth", category="nutrition",
    subcategory="Farm", address="104 Brick Kiln Rd, Teaticket, MA 02536",
    website="https://dasilvafarmsfalmouth.com/", phone="508-548-1248",
    offers="Eggs, chicken, and vegetables.",
    on_print=True,
    ads={"falmouth-downtown": "B2", "falmouth-town": "B2"})

# ===== Spa / Recovery =====
add(name="Holistic Massage and Wellness (Lisa Cotto, LMT)", town="Falmouth", category="spa",
    subcategory="Massage", address="200 Main St, Suite 205, Room 1, Falmouth, MA 02540",
    website="https://www.holisticmassageandwellness.com/", phone="508-815-6689",
    offers="Solo licensed massage therapist, by appointment.")

add(name="Relaxing Therapeutic Massage", town="Falmouth", category="spa",
    subcategory="Massage", address="200 Main St, Suite 205, Falmouth, MA 02540",
    website="https://relaxing.abmp.com/", phone="774-269-8917",
    offers="Therapeutic massage.")

add(name="Calleen's Day Spa", town="Falmouth", category="spa",
    subcategory="Day spa", address="292 Teaticket Hwy, Falmouth, MA 02536",
    website="https://www.caleensdayspafalmouth.com/", phone="774-255-1043",
    offers="Day spa in Teaticket.")

add(name="Relax & Renew Day Spa", town="Falmouth", category="spa",
    subcategory="Day spa", address="635 West Falmouth Hwy, West Falmouth, MA 02574",
    website="https://www.relaxandrenewdayspa.com/", phone="508-540-7775",
    offers="Day spa in West Falmouth.")

add(name="Thumbtastic of Cape Cod", town="Falmouth", category="spa",
    subcategory="Massage", address="95 Spring Bars Rd, Unit 107, Falmouth, MA 02540",
    website="https://www.thumbtasticofcapecod.com/", phone="508-360-7546",
    offers="Massage therapy.")

# ===== Heal =====
add(name="Mulcahy Family Chiropractic", town="Falmouth", category="heal",
    subcategory="Chiropractic", address="704 Main St, Falmouth, MA 02540",
    website="https://mulcahychiropractic.com/", phone="508-457-0440",
    offers="Family-friendly chiropractic care on Main Street.",
    hours="Mon, Wed, Thu",
    featured=True)

add(name="Gallagher Family Chiropractic", town="Falmouth", category="heal",
    subcategory="Chiropractic", address="143 Palmer Ave, Falmouth, MA 02540",
    website="https://www.gallagherfamilychiropractic.net/", phone="508-457-6000",
    offers="Chiropractic care near the Village Green.")

add(name="Walko Chiropractic & Nutrition", town="Falmouth", category="heal",
    subcategory="Chiropractic", address="69 Davis Straits, Falmouth, MA 02540",
    website="https://walkochiro.com/", phone="508-540-4000",
    offers="Chiropractic and nutrition. In practice since 1992.")

add(name="Macdonald Chiropractic", town="Falmouth", category="heal",
    subcategory="Chiropractic", address="169 Gifford St, Falmouth, MA 02540",
    website="https://macdchiro.com/", phone="508-548-2201",
    offers="Chiropractic care.")

add(name="Angela Tymrak, RN, LicAc", town="Falmouth", category="heal",
    subcategory="Acupuncture", address="160 Katharine Lee Bates Rd, Falmouth, MA 02540",
    website="https://www.atymrak.com/", phone="774-521-8213",
    offers="Licensed acupuncturist and RN, one block north of Main Street.",
    featured=True)

add(name="Nara Margolin Acupuncture", town="Falmouth", category="heal",
    subcategory="Acupuncture", address="44 Scranton Ave, Falmouth, MA 02540",
    website="https://www.naratherapy.com/", phone="774-228-3881",
    offers="Korean, Chinese, and Japanese style acupuncture, near the harbor.")

add(name="Pia Mezzacappa, L.Ac.", town="Falmouth", category="heal",
    subcategory="Acupuncture", address="620 Palmer Ave, Falmouth, MA 02540",
    website="https://pmacupuncture.com/", phone="",
    offers="Acupuncture, with a focus on women’s health and fertility.")

add(name="Falmouth Physical Therapy", town="Falmouth", category="heal",
    subcategory="Physical therapy", address="175 Palmer Ave, Falmouth, MA 02540",
    website="https://falmouthphysicaltherapy.com/", phone="508-540-3588",
    offers="Physical therapy near the Village Green.",
    featured=True, on_print=True,
    ads={"falmouth-downtown": "L5", "falmouth-town": "L5", "woods-hole": "R5", "woods-hole-zoom": "R5"})

add(name="Enea Physical Therapy + Wellness", town="Falmouth", category="heal",
    subcategory="Physical therapy", address="200 Worcester Ct, Falmouth, MA 02540",
    website="https://www.eneaphysicaltherapy.com/", phone="508-477-5670",
    offers="Manual therapy, dry needling, vestibular therapy, and concussion care.")

add(name="Bay State Physical Therapy – Falmouth", town="Falmouth", category="heal",
    subcategory="Physical therapy", address="205 Worcester Ct, Unit B3, Falmouth, MA 02540",
    website="https://locations.baystatept.com/ma/falmouth/205-worcester-court", phone="774-349-0026",
    offers="Physical therapy (regional practice).")

add(name="TJO Sports – Falmouth", town="Falmouth", category="heal",
    subcategory="Physical therapy", address="33 Highfield Dr (Falmouth Sports Center), Falmouth, MA 02540",
    website="https://www.tjosports.com/falmouth/physical-therapy-practice/", phone="",
    offers="Sports physical therapy, at Falmouth Sports Center.")

add(name="Recovery in Motion Cape Cod", town="Falmouth", category="heal",
    subcategory="Recovery", address="790 Main St (Gus Canty Center), Falmouth, MA 02540",
    website="https://recoveryinmotioncc.org/", phone="",
    offers="Volunteer nonprofit: free yoga, pickleball, and beach walks for people in recovery.",
    featured=True)

add(name="Compass Therapies (Monika Bang-Campbell, LICSW)", town="Falmouth", category="heal",
    subcategory="Counseling", address="Main St, Falmouth, MA 02540",
    website="https://www.compasstherapiesma.com/", phone="774-521-4001",
    offers="Individual therapy, EMDR, and telehealth.",
    notes_public="Street number was not verified in the source list.")

add(name="Cape Behavioral Health Center", town="Falmouth", category="heal",
    subcategory="Counseling", address="340 Gifford St, Falmouth, MA 02540",
    website="https://nehs.transformationsnetwork.com/individual-locations/cape-behavioral/falmouth-ma/", phone="",
    offers="Therapy, psychiatry, and telehealth.")

add(name="Gosnold Counseling Center – Falmouth", town="Falmouth", category="heal",
    subcategory="Counseling", address="196 Ter Heun Dr, Falmouth, MA 02540",
    website="https://gosnold.org/", phone="",
    offers="Outpatient addiction and mental health counseling.",
    hours="Mon–Fri 9am–5pm")

add(name="Cape Cod Healthcare Urgent Care – Falmouth", town="Falmouth", category="heal",
    subcategory="Urgent care", address="273 Teaticket Hwy, Falmouth, MA 02540",
    website="https://www.capecodhealth.org/locations-and-directions/profile/cape-cod-healthcare-urgent-care-falmouth/",
    phone="508-495-8000",
    offers="Walk-in urgent care.",
    hours="Mon–Fri 8am–6pm, weekends 8am–4pm",
    featured=True,
    notes_public="Falmouth Hospital ER is at 100 Ter Heun Dr.")

add(name="Jones Dental Cape Cod", town="Falmouth", category="heal",
    subcategory="Dental", address="108 Main St, Falmouth, MA 02540",
    website="https://jonesdentalcapecod.com/", phone="508-548-0216",
    offers="Dental practice at the west end of Main Street, near the Village Green.",
    featured=True)

add(name="Falmouth Dental Associates", town="Falmouth", category="heal",
    subcategory="Dental", address="210 Jones Rd, Falmouth, MA 02540",
    website="https://falmouthdental.com/", phone="508-540-0303",
    offers="Cosmetic and general dentistry. Homeport Plaza.",
    on_print=True,
    ads={"falmouth-downtown": "R5", "falmouth-town": "R5"})

add(name="Bravman Langston & Associates", town="Falmouth", category="heal",
    subcategory="Dental", address="236 Main St, Falmouth, MA 02540",
    website="", phone="508-495-3700",
    offers="Dental practice on Main Street.",
    notes_public="An official website was not verified in the source list.")

add(name="Walgreens", town="Falmouth", category="heal",
    subcategory="Pharmacy", address="520 Main St (at Gifford St), Falmouth, MA 02540",
    website="https://www.walgreens.com/locator/walgreens-520+main+st-falmouth-ma-02540/id=19592",
    phone="",
    offers="Pharmacy on Main Street at Gifford Street.")

add(name="CVS Pharmacy", town="Falmouth", category="heal",
    subcategory="Pharmacy", address="105 Davis Straits, Falmouth, MA 02540",
    website="https://www.cvs.com/", phone="",
    offers="Pharmacy on Davis Straits.")

# ===== Outdoor / Getting around =====
add(name="Corner Cycle", town="Falmouth", category="outdoor",
    subcategory="Bike rental", address="115 Palmer Ave, Bldg 1 Unit 1, Falmouth, MA 02540",
    website="https://www.cornercycle.com/", phone="508-540-4195",
    offers="Bike rentals by the Shining Sea Bikeway Depot Ave lot, from $29/day.",
    featured=True)

add(name="Holiday Cycles of Falmouth Heights", town="Falmouth", category="outdoor",
    subcategory="Bike rental", address="465 Grand Ave, Falmouth Heights, MA 02540",
    website="http://www.holidaycycles.net/", phone="508-540-3549",
    offers="Family-run bike shop; e-bikes and tandems.")

add(name="RideAway Adventures", town="Falmouth", category="outdoor",
    subcategory="Kayak / SUP", address="366 Menauhant Rd, East Falmouth, MA 02536 (Green Pond)",
    website="https://rideawayadventures.com/", phone="",
    offers="Kayak $35/hr, SUP $40/hr; booking required. Also has a Falmouth Haven Marina location.",
    featured=True)

add(name="Peace Love SUP", town="Falmouth", category="outdoor",
    subcategory="Kayak / SUP", address="",
    website="https://peacelovesup.com/sup-kayak-rentals/", phone="",
    offers="Delivers stand-up paddleboards and kayaks to most Falmouth locations.",
    notes_public="Delivery service; no single storefront on the map.")

add(name="Falmouth Taxi", town="Falmouth", category="outdoor",
    subcategory="Taxi", address="17 Walker St, Falmouth, MA 02540",
    website="https://www.falmouthtaxi.com/", phone="508-548-3100",
    offers="Local taxi service, 24-hour. In business since 1960.",
    hours="24-hour",
    on_print=True,
    ads={"falmouth-downtown": "R2", "falmouth-town": "R2"})

# ===== Community (printed complimentary ads) =====
add(name="Falmouth Public Library", town="Falmouth", category="community",
    subcategory="Library", address="300 Main St, Falmouth, MA 02540",
    website="https://www.falmouthpubliclibrary.org/", phone="508-457-2555",
    offers="Books, programs, and community resources. Free for all.",
    on_print=True, community_ad=True,
    ads={"falmouth-downtown": "B3", "falmouth-town": "B3"})

add(name="Friends of Falmouth Dogs", town="Falmouth", category="community",
    subcategory="Nonprofit", address="150 Blacksmith Shop Rd, Falmouth, MA 02540",
    website="https://friendsoffalmouthdogs.org/", phone="",
    offers="Adopt, volunteer, or donate.",
    on_print=True, community_ad=True,
    ads={"falmouth-downtown": "L3", "falmouth-town": "L3"})

add(name="Root to Rise", town="Falmouth", category="community",
    subcategory="Recovery", address="",
    website="https://roottorisema.org/", phone="603-721-2088",
    offers="Free recovery coaching. Recovery community serving Mashpee and Falmouth.",
    on_print=True, community_ad=True,
    ads={"falmouth-downtown": "B4", "falmouth-town": "B4"},
    notes_public="No street address is printed on the map ad.")

add(name="Belonging to Each Other", town="Falmouth", category="community",
    subcategory="Nonprofit", address="PO Box 383, Falmouth, MA 02541",
    website="https://bteofalmouth.com/", phone="508-444-6360",
    offers="From homelessness to stable housing.",
    on_print=True, community_ad=True,
    ads={"falmouth-downtown": "B5", "falmouth-town": "B5"},
    notes_public="The printed ad lists a P.O. box, not a public storefront.")

add(name="Cape Edge Peptides", town="Falmouth", category="other",
    subcategory="Education", address="",
    website="", phone="",
    offers="Research and education, Cape Cod.",
    on_print=True,
    ads={"falmouth-downtown": "L2", "falmouth-town": "L2"},
    notes_public="The printed ad does not list a phone, website, or street address.")

add(name="Family Kung Fu & Wellness", town="Mashpee", category="fitness",
    subcategory="Martial arts", address="439 Nathan Ellis Hwy, Unit 6, Mashpee, MA 02649",
    website="https://thecentermashpee.com/", phone="774-521-7524",
    offers="NWK, family martial arts, and The Center — in Mashpee, featured as a neighboring advertiser on the Falmouth print map.",
    on_print=True,
    ads={"falmouth-downtown": "L4", "falmouth-town": "L4"},
    notes_public="Located in Mashpee, just outside the Falmouth / Woods Hole map area.")

# ===== WOODS HOLE =====
add(name="Syren Harbour Bar & Restaurant", town="Woods Hole", category="nutrition",
    subcategory="Restaurant", address="71 Water St, Woods Hole, MA 02543",
    website="https://facebook.com/1093874480482533", phone="508-801-5444",
    offers="Waterfront restaurant and bar next to the Eel Pond drawbridge, in the former Woods Hole Wharf space.",
    featured=True, on_print=True,
    ads={"woods-hole": "T1", "woods-hole-zoom": "T1"},
    notes_public="syrenharbour.com was showing “Store unavailable” when last checked, so the Facebook page is the working link. Hours have not been verified.")

add(name="Pie in the Sky Bakery & Café", town="Woods Hole", category="nutrition",
    subcategory="Café", address="10 Water St, Woods Hole, MA 02543",
    website="https://www.piecoffee.com/", phone="508-540-5475",
    offers="Bakery and café, open 364 days a year.",
    hours="Open daily 5am–8pm",
    on_print=True,
    ads={"woods-hole": "T2", "woods-hole-zoom": "T2"})

add(name="Water Street Kitchen", town="Woods Hole", category="nutrition",
    subcategory="Restaurant", address="56 Water St, Woods Hole, MA 02543",
    website="https://www.waterstreetkitchen.com/", phone="508-540-5656",
    offers="Fresh, from-scratch, globally inspired cooking.",
    hours="Fall/winter: 5pm Wednesday–Sunday (per the restaurant’s site). Season typically February–December.",
    on_print=True,
    ads={"woods-hole": "T3", "woods-hole-zoom": "T3"})

add(name="The Captain Kidd", town="Woods Hole", category="nutrition",
    subcategory="Restaurant", address="77 Water St, Woods Hole, MA 02543",
    website="https://www.thecaptainkidd.com/", phone="508-548-8563",
    offers="Harbor-view pub and raw bar on Eel Pond.",
    hours="Kitchen 11:30am–9pm daily except Wednesday (per the restaurant’s site). Season typically April–December.",
    on_print=True,
    ads={"woods-hole": "T4", "woods-hole-zoom": "T4"})

add(name="Woods Hole Inn", town="Woods Hole", category="stay",
    subcategory="Inn", address="28 Water St, Woods Hole, MA 02543",
    website="https://woodsholeinn.com/", phone="508-495-0248",
    offers="Historic harbor inn. In-room massage is offered with 48-hour notice.",
    hours="Year-round",
    on_print=True,
    ads={"woods-hole": "T5", "woods-hole-zoom": "T5"})

add(name="Woods Hole Market & General Store", town="Woods Hole", category="nutrition",
    subcategory="Market", address="87 Water St, Woods Hole, MA 02543",
    website="https://www.woodsholemarket.com/", phone="508-540-4792",
    offers="Groceries, deli, and waterfront decks.",
    hours="Season typically April–January.",
    on_print=True,
    ads={"woods-hole": "B1", "woods-hole-zoom": "B1"})

add(name="Landfall Restaurant", town="Woods Hole", category="nutrition",
    subcategory="Restaurant", address="9 Luscombe Ave, Woods Hole, MA 02543",
    website="https://www.landfallwoodshole.com/", phone="508-548-1758",
    offers="Native seafood on the harbor, since 1946.",
    hours="Seasonal, April–November.",
    on_print=True,
    ads={"woods-hole": "B2", "woods-hole-zoom": "B2"})

add(name="Shuckers", town="Woods Hole", category="nutrition",
    subcategory="Restaurant", address="91A Water St, Woods Hole, MA 02543",
    website="https://www.shuckerswoodshole.com/", phone="508-540-3850",
    offers="Raw bar on the dock.",
    hours="Seasonal, May–October.",
    on_print=True,
    ads={"woods-hole": "B3", "woods-hole-zoom": "B3"})

add(name="Quicks Hole Taqueria", town="Woods Hole", category="nutrition",
    subcategory="Restaurant", address="6 Luscombe Ave, Woods Hole, MA 02543",
    website="https://quicksholetaqueria.com/", phone="508-495-0792",
    offers="Fresh tacos and bowls, steps from the ferry.",
    hours="Seasonal, May–October.",
    on_print=True,
    ads={"woods-hole": "B4", "woods-hole-zoom": "B4"})

add(name="Quahog Republic Leeside Pub", town="Woods Hole", category="nutrition",
    subcategory="Restaurant", address="29 Railroad Ave, Woods Hole, MA 02543",
    website="https://www.quahogrepublic.com/leeside", phone="508-495-2984",
    offers="Year-round neighborhood pub.",
    hours="Year-round.",
    on_print=True,
    ads={"woods-hole": "B5", "woods-hole-zoom": "B5"})

add(name="Yes Yoga with Chelsea", town="Woods Hole", category="fitness",
    subcategory="Yoga", address="Community Hall, 68 Water St, Woods Hole, MA 02543",
    website="https://www.yesyogacapecod.com/", phone="",
    offers="Yoga classes six days a week at the Community Hall.",
    on_print=True,
    ads={"woods-hole": "L1", "woods-hole-zoom": "L1"},
    notes_public="No public phone; the studio’s site lists chelsea@doyogawithchelsea.com.")

add(name="Coffee Obsession", town="Woods Hole", category="nutrition",
    subcategory="Café", address="38 Water St, Woods Hole, MA 02543",
    website="https://www.coffeeobsession.com/", phone="508-540-8130",
    offers="Independent coffeehouse with local art.",
    hours="Year-round. Posted hours conflict between sources, so they are not listed here — see the website.",
    on_print=True,
    ads={"woods-hole": "L3", "woods-hole-zoom": "L3"})

add(name="Maison Villatte", town="Woods Hole", category="nutrition",
    subcategory="Bakery", address="20 Luscombe Ave, Woods Hole, MA 02543",
    website="", phone="774-255-9105",
    offers="French boulangerie and pâtisserie. Opened June 2024.",
    hours="Open Wednesday–Sunday 7am–7pm, per listings.",
    on_print=True,
    ads={"woods-hole": "L4", "woods-hole-zoom": "L4"},
    notes_public="No verified website (maisonvillatte.com was a parked domain when last checked).")

add(name="Woods Hole Wellbeing", town="Woods Hole", category="spa",
    subcategory="Wellbeing", address="28A Water St, Woods Hole, MA 02543",
    website="https://www.woodsholewellbeing.com/", phone="508-274-2776",
    offers="Weekly small-group sound baths and private energy-healing sessions.",
    on_print=True,
    ads={"woods-hole": "R2", "woods-hole-zoom": "R2"})

add(name="Woods Hole Handworks", town="Woods Hole", category="shop",
    subcategory="Gallery", address="68 Water St, Woods Hole, MA 02543",
    website="https://www.handworkswoodshole.com/", phone="508-540-5291",
    offers="Artisan co-op gallery.",
    hours="Season typically May–December.",
    on_print=True,
    ads={"woods-hole": "R3", "woods-hole-zoom": "R3"})

add(name="Under the Sun", town="Woods Hole", category="shop",
    subcategory="Gifts", address="22 Water St, Woods Hole, MA 02543",
    website="", phone="508-540-3603",
    offers="Gifts and treasures on Water Street.",
    hours="Open year-round.",
    on_print=True,
    ads={"woods-hole": "R4", "woods-hole-zoom": "R4"},
    notes_public="No website was verified in the source list.")


# ===== BOURNE (print source of truth: /workspace/wellness-map/bourne/bourne_data.py) =====
import sys; sys.path.insert(0, str(Path(__file__).parent))
from bourne_records import bourne_records
BIZ.extend(bourne_records())

# ===== MASHPEE (print source of truth: /workspace/wellness-map/mashpee/mashpee_data.py) =====
from mashpee_records import mashpee_records
BIZ.extend(mashpee_records())

# ---------------------------------------------------------------------------
# Geocode missing addresses via Nominatim (no invented coordinates)
# ---------------------------------------------------------------------------
CTX = ssl.create_default_context()

def geocode(address: str):
    if not address or "PO Box" in address or "Delivery service" in address:
        return None
    q = urllib.parse.urlencode({"q": address, "format": "json", "limit": 1, "countrycodes": "us"})
    req = urllib.request.Request(
        "https://nominatim.openstreetmap.org/search?" + q,
        headers={"User-Agent": UA},
    )
    try:
        with urllib.request.urlopen(req, context=CTX, timeout=12) as resp:
            data = json.loads(resp.read().decode())
        if data:
            return float(data[0]["lat"]), float(data[0]["lon"])
    except Exception as e:
        print("geocode fail", address, e)
    return None

missing = [b for b in BIZ if b["lat"] is None and b["address"]]
print(f"Need geocode: {len(missing)}")
for b in missing:
    time.sleep(1.05)
    c = geocode(b["address"])
    if c:
        b["lat"], b["lon"] = c
        print("  OK", b["name"], c)
    else:
        print("  --", b["name"], b["address"])

# ---------------------------------------------------------------------------
# Iframe / embedding check
# ---------------------------------------------------------------------------
def check_embed(url: str) -> str:
    """Return 'yes', 'no', or 'unknown'."""
    if not url:
        return "no"
    host = urllib.parse.urlparse(url).hostname or ""
    if any(h in host for h in ("facebook.com", "fb.com", "instagram.com", "yelp.com")):
        return "no"
    for method in ("HEAD", "GET"):
        req = urllib.request.Request(url, method=method, headers={"User-Agent": "Mozilla/5.0 (compatible; WellnessMapBot/1.0)"})
        try:
            with urllib.request.urlopen(req, context=CTX, timeout=10) as resp:
                headers = {k.lower(): v for k, v in resp.headers.items()}
                xfo = headers.get("x-frame-options", "").lower()
                csp = headers.get("content-security-policy", "").lower()
                if xfo in ("deny", "sameorigin"):
                    return "no"
                if "frame-ancestors" in csp:
                    # deny or 'self' only → no; if it includes * maybe yes
                    m = re.search(r"frame-ancestors\s+([^;]+)", csp)
                    if m:
                        val = m.group(1).strip()
                        if val in ("'none'", "'self'", "none", "self"):
                            return "no"
                        if "*" in val.split():
                            return "yes"
                        return "no"
                return "yes"
        except urllib.error.HTTPError as e:
            if e.code in (405, 403, 401) and method == "HEAD":
                continue
            headers = {k.lower(): v for k, v in e.headers.items()} if e.headers else {}
            xfo = headers.get("x-frame-options", "").lower()
            if xfo in ("deny", "sameorigin"):
                return "no"
            if e.code in (301, 302, 303, 307, 308):
                continue
            return "unknown"
        except Exception as e:
            if method == "HEAD":
                continue
            return "unknown"
    return "unknown"

print("Checking embed headers…")
# unique websites
seen = {}
for b in BIZ:
    url = b["website"]
    if url not in seen:
        if not url:
            seen[url] = "no"
        else:
            seen[url] = check_embed(url)
            print(f"  {seen[url]:8} {url}")
            time.sleep(0.2)
    b["embeddable"] = seen[url]

# Dedup ids if needed
ids = {}
for b in BIZ:
    i = b["id"]
    if i in ids:
        b["id"] = i + "-" + b["town"].lower().replace(" ", "-")
    ids[b["id"]] = True

# Sort: town, featured, name
town_order = {"Woods Hole": 0, "Falmouth": 1, "Mashpee": 2, "Bourne": 3}
BIZ.sort(key=lambda b: (town_order.get(b["town"], 9), 0 if b["featured"] else 1, b["name"].lower()))

OUT.parent.mkdir(parents=True, exist_ok=True)
OUT.write_text(json.dumps({"businesses": BIZ}, indent=2, ensure_ascii=False))
print("Wrote", OUT, "n=", len(BIZ))
from collections import Counter
print("By town:", dict(Counter(b["town"] for b in BIZ)))
print("With coords:", sum(1 for b in BIZ if b["lat"]), "without:", sum(1 for b in BIZ if not b["lat"]))
print("Embed yes:", sum(1 for b in BIZ if b["embeddable"]=="yes"),
      "no:", sum(1 for b in BIZ if b["embeddable"]=="no"),
      "unknown:", sum(1 for b in BIZ if b["embeddable"]=="unknown"))
