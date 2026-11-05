import sqlite3,sys,json,hashlib,os
P=sys.argv[1]
def s(n): return "".join("V" if c in "aeiou" else ("Y" if c=="y" else "C") for c in n)
c=sqlite3.connect(P); c.create_function("shp",1,s,deterministic=True)
cols=[r[1] for r in c.execute("PRAGMA table_info(names)")]
if "shape_norm" not in cols:
    c.execute("ALTER TABLE names ADD COLUMN shape_norm TEXT")
c.execute("UPDATE names SET shape_norm=shp(name)"); c.commit()
c.execute("CREATE INDEX IF NOT EXISTS ix_shape_norm ON names(shape_norm)")
mm={str(L):c.execute("SELECT count(*) FROM names WHERE length=? AND cand_ord IS NOT NULL AND shape<>shape_norm",(L,)).fetchone()[0] for L in (3,4,5)}
tot={str(L):c.execute("SELECT count(*) FROM names WHERE length=? AND cand_ord IS NOT NULL",(L,)).fetchone()[0] for L in (3,4,5)}
c.execute("DELETE FROM meta WHERE key='shape_rule_check_vs_candidates'")
c.execute("INSERT OR REPLACE INTO meta VALUES('shape_rule_check_vs_candidates',?)",(json.dumps({L:{"candidate_rows":tot[L],"shape_differs_from_shape_norm":mm[L]} for L in tot}),))
c.execute("INSERT OR REPLACE INTO meta VALUES('notes',?)",(json.dumps(
 "shape = shape as stored in the source candidates files (3L/5L/4L-gap generators treat y as C, i.e. only a/e/i/o/u=V); "
 "for 4L-original rows (no candidates file) shape is computed with the 4L design rule (a/e/i/o/u=V, y=Y, else C), which matches the original 4L shape set (e.g. CCVY). "
 "shape_norm = a/e/i/o/u=V, y=Y, else C applied uniformly to every row; use it for cross-length comparisons. "
 "Only names containing y differ between shape and shape_norm. set4_part and cand_ord are NULL for 4L-original."),))
c.commit()
ic=c.execute("PRAGMA integrity_check").fetchone()[0]
nl=c.execute("SELECT count(*) FROM names WHERE shape_norm IS NULL").fetchone()[0]
c.close()
h=hashlib.sha256()
with open(P,"rb") as f:
    for b in iter(lambda:f.read(1<<22),b""): h.update(b)
print(json.dumps({"integrity":ic,"shape_norm_null":nl,"mismatch":mm,"cand_rows":tot,"sha256":h.hexdigest(),"bytes":os.path.getsize(P)}))
