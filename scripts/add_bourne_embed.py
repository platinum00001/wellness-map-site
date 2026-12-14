"""check_embed() shared by add_bourne.py / add_mashpee.py (copied from add_bourne.py)."""
import ssl, re, urllib.request, urllib.parse, urllib.error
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

