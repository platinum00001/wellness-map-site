# Falmouth & Woods Hole Health & Wellness Map

An interactive, mobile-friendly directory inspired by the Flavor Quest / Flavor Race game board. It puts the printed 11×17 Wellness Maps on the screen, adds a letter–number grid, and lets you open any listed business — including a preview of its website when the site allows embedding.

Live site (GitHub Pages): https://platinum00001.github.io/wellness-map-site/

## What’s on the board

- **Print board** — the official 11×17 maps (Falmouth downtown, Falmouth Main Street & Woods Hole, Woods Hole Water Street, and the Eel Pond close-up). Click a pin on the illustrated map or an ad tile around the border.
- **Street map** — the same places on a real street map, with a matching grid.
- **Town filter** — Falmouth, Woods Hole, or all listings.
- **Category filter** — Fitness / Yoga / Pilates, Beauty / Skin / Tanning, Nutrition / Food, Spa / Recovery, Heal, Outdoor, Shops, Stay, and Community.
- **Searchable A–Z list** of every listing, with its grid code (for example C4). The highlighted cell on the map matches that code.
- **Business panel** — name, category, address, phone, what they offer, hours or specials only when they were confirmed in the source material, a button to the official website, and an embedded preview. If a site blocks framing (X-Frame-Options or CSP), the panel says so and offers “Open in a new tab.”

Cape Island Café’s phone is locked to **774-247-5263**.

## Data rules

Listings are compiled from the Falmouth `businesses.csv` and `featured_picks.csv`, the Woods Hole `businesses.csv`, and the printed v2 map ads (including The Clam Man and DaSilva Farms). Closed or “do not use” entries (The Run House, Quarterdeck, Blooming Lotus Yoga, Eat Your Heart Out, Amber Waves) are omitted. Hours, specials, products, and phone numbers are never invented; if they are unknown, the panel leaves them blank or says “See the website.”

## Run locally

This is a static site. From this folder:

```bash
python3 -m http.server 8080
```

Then open http://localhost:8080/

## Update the data

Edit `scripts/build_data.py` and run `python3 scripts/build_data.py` to regenerate `data/businesses.json` (it also re-checks which websites allow iframes).
