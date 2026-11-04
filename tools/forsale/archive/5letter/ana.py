import json,collections,sys
R=json.load(open('/app/ns_rules.json'))['rules']
PRI=['marketplace','parking','investor_portfolio','expired_pending_delete','registrar_default']
def cls(hosts):
    best=None
    for h in hosts:
        for r in R:
            if h==r['pattern'] or h.endswith('.'+r['pattern']) or r['pattern'] in h:
                k=r['class']
                if best is None or PRI.index(k)<PRI.index(best): best=k
                break
    return best or 'other'
t=collections.defaultdict(collections.Counter)
for l in open(sys.argv[1]):
    k,n,rc,h=(l.rstrip('\n').split('\t')+[''])[:4]
    rc=int(rc)
    if rc==3: c='nxdomain'
    elif rc!=0: c='err'
    elif not h: c='no_ns'
    else: c=cls(h.split(','))
    t[k][c]+=1; t[k]['n']+=1
print(json.dumps(t,indent=0))
