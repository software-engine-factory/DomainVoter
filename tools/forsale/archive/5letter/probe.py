#!/usr/bin/env python3
"""Polite sample probe: NS query for <name>.com straight at gTLD servers. Max ~40 qps. Output TSV."""
import socket,struct,random,time,sys,json
SERVERS=['192.5.6.30','192.33.14.30','192.26.92.30','192.31.80.30','192.12.94.30','192.35.51.30','192.42.93.30','192.54.112.30','192.43.172.30','192.48.79.30','192.52.178.30','192.41.162.30','192.55.83.30']
def q(name):
    tid=random.randint(0,65535)
    pkt=struct.pack('>HHHHHH',tid,0,1,0,0,0)+b''.join(bytes([len(p)])+p.encode() for p in (name+'.com').split('.'))+b'\0'+struct.pack('>HH',2,1)
    for attempt in range(3):
        s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM);s.settimeout(2)
        try:
            s.sendto(pkt,(random.choice(SERVERS),53));d,_=s.recvfrom(4096)
        except socket.timeout: continue
        finally: s.close()
        if struct.unpack('>H',d[:2])[0]!=tid: continue
        fl,qd,an,ns,ar=struct.unpack('>HHHHH',d[2:12]);rc=fl&15
        def rn(o):
            parts=[];j=None
            while True:
                l=d[o]
                if l==0: o+=1;break
                if l>=192:
                    if j is None:j=o+2
                    o=((l&63)<<8)|d[o+1];continue
                parts.append(d[o+1:o+1+l].decode());o+=l+1
            return '.'.join(parts).lower(),(j if j is not None else o)
        o=12
        for _ in range(qd): _,o=rn(o);o+=4
        hosts=[]
        for _ in range(an+ns):
            _,o=rn(o);t,c,ttl,rl=struct.unpack('>HHIH',d[o:o+10]);o+=10
            if t==2: hosts.append(rn(o)[0])
            o+=rl
        return rc,hosts
    return -1,[]
out=open(sys.argv[2],'w')
for i,line in enumerate(open(sys.argv[1])):
    k,n=line.split()
    rc,h=q(n); out.write(f'{k}\t{n}\t{rc}\t{",".join(sorted(h))}\n')
    if i%500==0: out.flush();print(i,flush=True)
    time.sleep(0.025)
