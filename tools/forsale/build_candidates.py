#!/usr/bin/env python3
"""Build the for-sale candidate list for one name length (3, 4 or 5 letters, .com, a-z only).

Every one of the 26^n strings is labelled with the DomainVoter 4-set flags:
  set_1  Latin-sounding   : the name splits into English-leaning syllables (grammar in RULES below)
  set_2  retired          : always 0 (it was a subset of set_3)
  set_3  Persian-sounding : the name splits into Persian syllables, plus Persian spelling rules
  set_4  one vowel        : not in set_1/set_3, exactly one of a/e/i/o/u
                            (and, from the zero-vowel bucket, names where one y is the vowel)
  set_5  multi-vowel      : not in set_1/set_3, two or more of a/e/i/o/u
set4_part says which sound-filter part a set_4 name passed (loose config, K 2026-10-26):
  main        start + vowel + end, start/end clusters allowed by the loose rules
  vowel_edge  vowel is the first or last letter, the 4-letter cluster passes the edge rule
  y_vowel     no a/e/i/o/u, exactly one y used as the vowel, loose start/end
  none        failed the filter (or not a set_4 name)
Which rows are written:
  --length 3   all 17,576 names; flags and set4_part are labels only
  --length 4   names in any set (set_4 unfiltered, as in the 4L run); --only FILE limits to a list (the 4L gap)
  --length 5   set_1/set_3/set_5 names plus set_4 names whose set4_part is not 'none'
Output: <out>/candidates_<n>L[_<tag>].csv and .db (table candidates), columns:
  name,length,set_1,set_2,set_3,set_4,set_5,set4_part,shape,ord
Seed fspipe with: INSERT INTO names(name,set_1_loose,set_2_persian,set_3_persian_wider_endings,set_4_recovered,
  set_5_multivowel,ord) SELECT name,set_1,set_2,set_3,set_4,set_5,ord FROM cand.candidates;
Stdlib only. Set rules copied from lab/name-inventory-calc/count_sets_passB.py; filter from sound_filter_5l.py.
"""
import argparse, csv, hashlib, itertools, json, os, re, sqlite3, string, sys, collections

# ---------- set_1 / set_3 rules ----------
def alt(xs): return "(?:" + "|".join(sorted(xs, key=lambda s: (-len(s), s))) + ")"
O1 = list("bcdfghjklmnpqrstvwxyz")
OC = "bl br cl cr dr fl fr gl gr pl pr sk sl sm sn sp st sw tr tw sh ch kh gh zh th".split()
C1 = list("bdfgklmnprstxz")
CC = "nd nt nk ng ns st sk sp rd rt rk rn rm rs lt ld lk lm ft mp ct sh ch kh".split()
_v, _o, _oc, _c, _cc = alt(list("aeiou")), alt(O1), alt(OC), alt(C1), alt(CC)
R1 = re.compile("(?:%s)+" % "|".join([_v, _o+_v, _o+_v+_c, _oc+_v, _oc+_v+_c, _v+_c, _o+_v+_cc, _v+_cc]))
FV = ["a", "aa", "e", "i", "o", "u", "oo"]
FC = "b ch d f g gh h j k kh l m n p q r s sh t v y z zh".split()
FP = "st nd rd rz rm rs rt ft rk rg rq rf kht".split()
fv, fc, fp = alt(FV), alt(FC), alt(FP)
R3 = re.compile("(?:%s|%s%s|%s%s|%s%s%s|%s%s%s)+" % (fv, fc, fv, fv, fc, fc, fv, fc, fc, fv, fp))
VR = re.compile("[aeiou]+")
def is_set1(w): return R1.fullmatch(w) is not None
def is_set3(w):
    if re.search(r"(.)\1\1", w) or "w" in w or "x" in w or re.search(r"c(?!h)", w): return False
    if not all(m.group() in FV for m in VR.finditer(w)): return False
    return R3.fullmatch(w) is not None

# ---------- sound filter (loose) ----------
V = set("aeiou")
OM = {"","b","c","d","f","g","h","j","k","l","m","n","p","r","s","t","v","w","y","z",
 "bl","br","cl","cr","dr","fl","fr","gl","gr","pl","pr","sc","sk","sl","sm","sn","sp","st","tr","tw","sw",
 "sh","ch","th","wh","ph","kn","wr","str","spr","scr","spl","thr","shr","chr","sch","squ",
 "ts","kv","zh","kh","gh","dw","gw","sv","kl","kr","vl","vr","zl","zw","skr","skw","phr","chl","bj","fj","pf","sht","shm","shn","shl","thw"}
CM = {"","b","d","f","g","k","l","m","n","p","r","s","t","x","z","ck","sh","ch","th","ng","nd","nt","nk","mp","st","sk","sp",
 "ft","lt","ld","lk","lp","lm","lf","rt","rd","rk","rm","rn","rp","rb","rf","rg","rl","rst","nch","tch","rch","lch","nth","rth","lth",
 "ll","ss","ff","zz","tt","ct","pt","xt","ns","nds","nts","nks","rts","rds","lts","cks","ngs","mps","sts","rks","rms","rns",
 "ts","tz","ks","ps","ms","ls","ds","gs","nz","rz","lz","rsh","rsk","rsp","lsh","ksh","sht","nx","rx","lx","mph","ngh","ght","sch","rv","lv","nj","rj","rgh","kt","sm"}
YEND = {"ph", "rrh", "pht"}
O4 = {"schr","schl","schm","schn","schw","shtr","shpr","shkr","sphr","phth","chth","tsch","shch","stch"}
OBS, LIQ, SON = set("bcdfgkpqstvxz"), set("lrw"), set("lrnm")
BAN = ["qx","xq","zx","xz","jq","qj","vq","qv","jx","xj","qz","zq","vx","xv","jz","zj","jv","vj","wq","qw","fq","qf","yq","qy"]
def on3(o):
    if o in OM: return True
    if len(o) == 2: return o[0] in OBS and o[1] in LIQ and o[0] != o[1]
    if len(o) == 3: return o[0] == "s" and on3(o[1:])
    return False
def co3(c):
    if c in CM: return True
    if len(c) == 2: return (c[0] in SON and c[1] in OBS) or (c[0] in OBS and c[1] == "s") or (c[0] == c[1] and c[0] in "lsfzt")
    if len(c) == 3: return (co3(c[:2]) and c[2] in "st") or (c[0] in SON and co3(c[1:]))
    return False
def on_ok(o):
    if len(o) <= 3: return on3(o)
    return len(o) == 4 and (o in O4 or (o[0] == "s" and on3(o[1:])))
def co_ok(c, extra=()):
    if len(c) <= 3: return co3(c) or c in extra
    if len(c) != 4: return False
    if any(co3(c[:i]) and co3(c[i:]) for i in (1, 2, 3)): return True
    return c[3] == "y" and any(co3(c[:i]) and on3(c[i:3]) for i in (1, 2))
def bad(w):
    if any(b in w for b in BAN): return True
    if "q" in w and "qu" not in w: return True
    return w[0] == w[1] or (w[-2] == w[-1] and w[-1] in "qxjvhwyk")
def part_one_vowel(w):
    if bad(w): return "none"
    i = next(k for k, ch in enumerate(w) if ch in V)
    if not (on_ok(w[:i]) and co_ok(w[i+1:])): return "none"
    return "vowel_edge" if len(w) >= 5 and (i == 0 or i == len(w) - 1) else "main"
def part_y(w):
    if w.count("y") != 1 or bad(w): return "none"
    i = w.index("y")
    return "y_vowel" if on_ok(w[:i]) and co_ok(w[i+1:], YEND) else "none"
def shape(w, yv=False): return "".join("V" if ch in V else ("Y" if yv and ch == "y" else "C") for ch in w)

def label(w):
    s1, s3 = is_set1(w), is_set3(w)
    k = sum(ch in V for ch in w)
    s4 = s5 = 0; part = "none"
    if not (s1 or s3):
        if k == 1: s4 = 1; part = part_one_vowel(w)
        elif k >= 2: s5 = 1
        else:
            part = part_y(w); s4 = int(part == "y_vowel")
    return int(s1), int(s3), s4, s5, part, shape(w, part == "y_vowel")

def keep(n, s1, s3, s4, s5, part, k):
    if n == 3: return True
    if n == 4: return bool(s1 or s3 or s5 or (s4 and k == 1))
    return bool(s1 or s3 or s5 or (s4 and part != "none"))

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--length", type=int, choices=[3, 4, 5], required=True)
    ap.add_argument("--only", help="limit to names in this one-per-line file (e.g. the 4L gap)")
    ap.add_argument("--tag", default="")
    ap.add_argument("--out", default=os.path.join("data", "forsale", "candidates"))
    a = ap.parse_args(); n = a.length
    only = None
    if a.only: only = sorted({l.strip() for l in open(a.only) if l.strip()})
    src = only if only is not None else ("".join(t) for t in itertools.product(string.ascii_lowercase, repeat=n))
    os.makedirs(a.out, exist_ok=True)
    base = os.path.join(a.out, "candidates_%dL%s" % (n, "_" + a.tag if a.tag else ""))
    cols = ["name","length","set_1","set_2","set_3","set_4","set_5","set4_part","shape","ord"]
    C = collections.Counter(); P = collections.Counter(); ordn = 0
    if os.path.exists(base + ".db"): os.remove(base + ".db")
    db = sqlite3.connect(base + ".db")
    db.execute("CREATE TABLE candidates(name TEXT PRIMARY KEY, length INT, set_1 INT, set_2 INT, set_3 INT, set_4 INT, set_5 INT, set4_part TEXT, shape TEXT, ord INT)")
    buf = []
    with open(base + ".csv", "w", newline="\n", encoding="utf-8") as f:
        wr = csv.writer(f, lineterminator="\n"); wr.writerow(cols)
        for w in src:
            if len(w) != n: continue
            s1, s3, s4, s5, part, sh = label(w); k = sum(ch in V for ch in w)
            C["all_seen"] += 1
            if not keep(n, s1, s3, s4, s5, part, k): continue
            ordn += 1
            row = [w, n, s1, 0, s3, s4, s5, part, sh, ordn]; wr.writerow(row); buf.append(row)
            C["rows"] += 1; C["set_1"] += s1; C["set_3"] += s3; C["both_1_3"] += s1 & s3; C["set_4"] += s4; C["set_5"] += s5
            C["zero_vowel_rows"] += (k == 0); P[part] += s4
            if len(buf) >= 100000: db.executemany("INSERT INTO candidates VALUES(?,?,?,?,?,?,?,?,?,?)", buf); buf = []
    db.executemany("INSERT INTO candidates VALUES(?,?,?,?,?,?,?,?,?,?)", buf); db.commit(); db.close()
    C["union_1_3"] = C["set_1"] + C["set_3"] - C["both_1_3"]
    h = hashlib.sha256(open(base + ".csv", "rb").read()).hexdigest()
    r = {"length": n, "csv": base + ".csv", "sha256_csv": h, "counts": dict(C), "set4_parts": dict(P)}
    open(base + ".manifest.json", "w").write(json.dumps(r, indent=1))
    print(json.dumps(r))

if __name__ == "__main__": main()
