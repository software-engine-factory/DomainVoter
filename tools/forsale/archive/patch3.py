"""patch3.py - one-off patch (2026-10-25) that moved NS rules out of fspipe.py into ns_rules.json and added the JS-aware landing detector. Already applied; kept for reference.
Usage: python3 patch3.py fspipe.py
"""
import re,sys
p=sys.argv[1]; s=open(p).read()
a=s.index("NS_RULES = ["); b=s.index("SALE_RE = re.compile")
s=s[:a]+'''NS_RULES_FILE = os.environ.get("NS_RULES_FILE", os.path.join(os.path.dirname(os.path.abspath(__file__)), "ns_rules.json"))
_R = json.load(open(NS_RULES_FILE)); NS_RULES_VERSION = _R["version"]
NS_RULES = [(r["pattern"], r["provider"], r["class"]) for r in _R["rules"]]
PROV_LP = {}
for r in _R["rules"]: PROV_LP[r["provider"]] = PROV_LP.get(r["provider"], False) or r["lp"]
def lp_wanted(prov): return bool(prov) and (LP_WEAK or PROV_LP.get(prov, False))
'''+s[b:]
a=s.index("def classify(ns):"); b=s.index("class Rate:")
s=s[:a]+'''def _m(h, pat): return (h == pat or h.endswith("." + pat)) if "." in pat else pat in h
def classify(ns):
    weak = None
    for h in ns:
        for pat, p, cl in NS_RULES:
            if _m(h, pat):
                if cl != "registrar_default": return p
                weak = weak or p
    return weak

'''+s[b:]
a=s.index("async def landing(sess, d):"); b=s.index("async def dns_main(a):")
s=s[:a]+r'''SALE_HOSTS = {"forsale.godaddy.com": "afternic", "afternic.com": "afternic", "dan.com": "dan", "undeveloped.com": "dan", "sedo.com": "sedo", "atom.com": "atom",
    "squadhelp.com": "atom", "hugedomains.com": "hugedomains", "buydomains.com": "buydomains", "brandbucket.com": "brandbucket", "brandpa.com": "brandpa",
    "efty.com": "efty", "uniregistry.com": "uniregistry", "domainmarket.com": "domainmarket", "venture.com": "venture", "domainagents.com": "domainagents",
    "brandsly.com": "brandsly", "perfectdomain.com": "perfectdomain", "spaceship.com": "spaceship", "sav.com": "sav", "epik.com": "epik", "escrow.com": "escrow",
    "domainnamesales.com": "domainnamesales", "smartname.com": "smartname", "mailbank.com": "mailbank", "digimedia.com": "digimedia", "juming.com": "juming",
    "dn.com": "dn_com", "4cun.com": "4cun", "aftermarket.com": "aftermarket", "domainlore.com": "domainlore", "namecheap.com/market": "namecheap",
    "dynadot.com/market": "dynadot", "porkbun.com/market": "porkbun", "squadhelp": "atom", "brandipns.com": "brandip", "brandip.com": "brandip"}
SALE_PATH = re.compile(r"/forsale|for-?sale|/buy-?(this-)?domain|/lander|/listing|/domain-details|/search/details|/marketplace|/market/|/inquire|/make-?offer|/buynow", re.I)
HOP_RE = re.compile(r"""(?:window\.|document\.|top\.)?location(?:\.href)?\s*=\s*["']([^"']{1,300})["']|location\.replace\(\s*["']([^"']{1,300})["']|http-equiv=["']?refresh["']?[^>]*?url=([^"'>\s]{1,300})""", re.I)
SRC_RE = re.compile(r"""(?:src|href|action|content)\s*=\s*["']((?:https?:)?//[^"']{1,300})["']""", re.I)
def _host_hit(u):
    ul = u.lower(); h = re.sub(r"^(?:https?:)?//", "", ul).split("/")[0].split(":")[0]
    for k, v in SALE_HOSTS.items():
        if "/" in k:
            if k in ul: return v
        elif h == k or h.endswith("." + k): return v
    return None
async def landing(sess, d):
    import aiohttp
    from urllib.parse import urljoin
    err = None
    for scheme in ("http", "https"):
        try:
            url = f"{scheme}://{d}/"; chain = []; body = ""; status = None; text = ""; txt_hit = False; embeds = []
            for hop in range(3):
                async with sess.get(url, allow_redirects=True, ssl=False, timeout=aiohttp.ClientTimeout(total=LP_TIMEOUT)) as r:
                    chain += [str(h.url) for h in r.history] + [str(r.url)]; status = r.status
                    body = (await r.content.read(400_000)).decode("utf-8", "replace"); fu = str(r.url)
                text = re.sub(r"<script.*?</script>|<style.*?</style>", " ", body, flags=re.S | re.I)
                txt_hit = txt_hit or bool(SALE_RE.search(text)); embeds += SRC_RE.findall(body)
                if any(_host_hit(u) for u in chain): break
                m = HOP_RE.search(body)
                if not m or len(text.strip()) > 3000: break
                nxt = urljoin(fu, (m.group(1) or m.group(2) or m.group(3)).strip())
                if nxt in chain: break
                url = nxt
            fl = fu.lower(); low = (fl + " " + body).lower()
            chain_mk = next((x for x in (_host_hit(u) for u in chain) if x), None)
            embed_mk = next((x for x in (_host_hit(u) for u in embeds) if x), None)
            if not embed_mk and "wsimg.com/parking-lander" in body: embed_mk = "godaddy_lander"
            sale = bool(chain_mk) or txt_hit or (bool(embed_mk) and embed_mk != "godaddy_lander" and len(text.strip()) < 1500) or any(_host_hit(u) and SALE_PATH.search(u) for u in chain)
            mk = chain_mk or embed_mk or next((v for k, v in MKT.items() if k in fl), None) or next((v for k, v in MKT.items() if k in low), None)
            price = cur = None
            if sale:
                for m in PRICE_RE.finditer(text):
                    ctx = text[max(0, m.start() - 160): m.end() + 60].lower()
                    if any(k in ctx for k in ("buy", "price", "purchase", "offer", "for sale")):
                        cur = {"$": "USD", "US$": "USD", "€": "EUR", "£": "GBP"}.get(m.group(1), m.group(1)); price = m.group(2).replace(",", ""); break
            return status, fu[:500], int(sale), mk, price, cur, None
        except Exception as e: err = f"{scheme}:{type(e).__name__}"
    return None, None, None, None, None, None, err

'''+s[b:]
old='"pending" if prov and (LP_WEAK or not prov.endswith("_dns")) else "skipped"'
assert s.count(old)==1; s=s.replace(old,'"pending" if lp_wanted(prov) else "skipped"')
open(p,"w").write(s); print("ok")
