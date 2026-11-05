import itertools,collections,json,re
V=set('aeiou');L='abcdefghijklmnopqrstuvwxyz'
s1=set(open('set-1_loose_5-letters_one-per-line.txt').read().split())
s2=set(open('set-2_persian_5-letters_one-per-line.txt').read().split())
s3=set(open('set-3_persian-wider-endings_5-letters_one-per-line.txt').read().split())
U=s1|s3
def shape(n): return ''.join('V' if c in V else 'C' for c in n)
st=collections.defaultdict(lambda: collections.Counter())
tot=collections.Counter()
for t in itertools.product(L,repeat=5):
    n=''.join(t); sh=shape(n)
    d=st[sh]; d['all']+=1
    trip=bool(re.search(r'(.)\1\1',n))
    ccc='CCC' in sh; vvv='VVV' in sh
    pr = (not ccc) and (not vvv) and ('V' in sh) and not trip
    if pr: d['pron']+=1
    inU=n in U
    if inU: d['U']+=1
    if n in s1: d['s1']+=1
    if n in s2: d['s2']+=1
    if n in s3: d['s3']+=1
    if n in s2 and n in s1: d['s2en']+=1
    if pr and inU: d['pronU']+=1
json.dump({k:dict(v) for k,v in st.items()},open('shapes.json','w'),indent=0)
