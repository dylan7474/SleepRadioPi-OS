"""Marine VHF DSC (ITU-R M.493, channel 70) from I/Q at 24 kHz: dsc.py FILE.s16 [names.json]"""
import sys,json,numpy as np
FS=24000; SPB=20
def code(v):                                   # 7 bits, least significant first, then how many of them are 0 (most significant first)
    b=[(v>>i)&1 for i in range(7)]; z=7-sum(b); return b+[(z>>2)&1,(z>>1)&1,z&1]
CODE=np.array([code(v) for v in range(128)])*2.-1
PH=[s for i in range(6) for s in (125,111-i)]
TPL=np.concatenate([CODE[s] for s in PH])
def soft(iq):                                  # -> for each sample, how much a bit starting there looks like a 1 (1300 Hz) and not a 0 (2100 Hz), -1..1
    f=np.angle(iq[1:]*np.conj(iq[:-1])); f=np.append(f,0); out=[]
    k=np.ones(201)/201; f=f-np.convolve(f,k,'same'); t=np.arange(len(f))/FS
    for hz in (1300,2100):
        c=np.cumsum(np.append(0,f*np.exp(-2j*np.pi*hz*t))); out.append(np.abs(c[SPB:]-c[:-SPB]))
    a,b=out; return (a-b)/(a+b+1e-9)
FMT={112:'DISTRESS',116:'all ships',114:'group',120:'individual',102:'area',123:'automatic'}
CAT={100:'routine',108:'safety',110:'URGENCY',112:'DISTRESS'}
TC={100:'voice',101:'voice (duplex)',103:'polling',104:'unable to comply',105:'end of call',106:'data',109:'SSB voice',110:'distress acknowledged',112:'distress relay',118:'test',121:'position',126:'-'}
NAT={100:'fire',101:'flooding',102:'collision',103:'grounding',104:'listing',105:'sinking',106:'adrift',107:'undesignated',108:'abandoning ship',109:'piracy',110:'man overboard',112:'EPIRB'}
EOS={117:'please acknowledge',122:'acknowledgement',127:'end'}
def message(s,p):
    """s: soft bits; p: sample where the phasing starts. -> list of symbols with a good check, or None"""
    def sym(i): q=p+SPB*10*i; return CODE@s[q:q+SPB*10:SPB] if q+SPB*10<=len(s) else None
    m=[]
    for i in range(6,60):                      # each symbol is sent twice, five places apart: add the two
        a,b=sym(2*i),sym(2*i+5)
        if a is None or b is None: return None
        m.append(int(np.argmax(a+b)))
        if len(m)>8 and m[-2] in EOS:
            if m[0]!=m[1] or m[0] not in FMT: return None
            x=0
            for v in m[1:-1]: x^=v
            if x==m[-1]: return m[1:-1]
    return None
def sane(m):
    b=m[1:-1]
    if m[0]==112: return len(b)>=14 and all(v<100 for v in b[:5]) and 100<=b[5]<=112
    if m[0]!=116:
        if m[0]!=102 and not all(v<100 for v in b[:5]): return False
        b=b[5:]
    return len(b)>=8 and b[0] in CAT and all(v<100 for v in b[1:6]) and b[5]%10==0 and b[6]>=100 and b[7]>=100
dig=lambda l:''.join('%02d'%v if v<100 else '??' for v in l)
def explain(m):
    r={'format':FMT[m[0]],'end':EOS[m[-1]],'raw':m}; b=m[1:-1]
    if m[0]==112: r.update(cat='DISTRESS',frm=dig(b[:5])[:9],nature=NAT.get(b[5],b[5]),pos=dig(b[6:11]),time=dig(b[11:13])); return r
    if m[0]!=116: r['to']=dig(b[:5])[:9]; b=b[5:]
    r['cat']=CAT.get(b[0],b[0]); r['frm']=dig(b[1:6])[:9]; b=b[6:]
    r['what']=[TC.get(v,v) for v in b[:2]]; b=b[2:]
    if len(b)>=3 and b[0]//10==9 and b[0]<100: r['channel']=int(dig(b[:3])[2:])
    r['rest']=b; return r
def decode(iq,t0=0):
    s=soft(iq); L=len(TPL)*SPB; T=np.zeros(L); T[::SPB]=TPL; n=1<<int(np.ceil(np.log2(len(s)+L)))
    c=np.fft.irfft(np.fft.rfft(s,n)*np.conj(np.fft.rfft(T,n)),n)[:max(0,len(s)-L)]/len(TPL); out=[]; last=-1e9; stat=[float(c.max())]
    tried=[]
    for p in np.argsort(-c)[:4000]:
        if c[p]<.28: break
        if any(abs(p-q)<FS*.3 for q in tried): continue
        tried.append(p)                        # (one go at each call, a hair either side: retrying till a check passes gives wrong answers)
        for d in (0,-2,2):
            m=message(s,max(0,p+d))
            if m and sane(m): out.append((int(p),m)); break
    # preambles that were plainly there but didn't decode
    weak=[]; 
    for p in np.argsort(-c)[:4000]:
        if c[p]<.28: break
        if not any(abs(p-q)<FS*.6 for q,_ in out) and not any(abs(p-q)<FS*.6 for q in weak): weak.append(int(p))
    return [(t0+p/FS,float(c[p]),explain(m)) for p,m in sorted(out)],[t0+p/FS for p in weak],stat[0]
if __name__=='__main__':
    import multiprocessing as mp; Pool=mp.get_context('fork').Pool
    a=np.memmap(sys.argv[1],'<i2','r'); N=len(a)//2; B=60*FS
    def job(i): z=a[2*i:2*min(N,i+B+FS)].astype(np.float32); return decode(z[::2]+1j*z[1::2],i/FS)
    seen=[]
    with Pool(3) as P: R=P.map(job,range(0,N-FS,B))
    names=json.load(open(sys.argv[2])) if len(sys.argv)>2 else {}
    for ms,w,top in R:
        for t,c,m in ms:
            if any(abs(t-u)<.3 for u in seen): continue
            seen.append(t); print('%7.1f s q%.2f'%(t,c),{k:v for k,v in m.items()},'| from',names.get(m['frm'].lstrip('0'),''),'to',names.get(m.get('to','').lstrip('0'),''))
        for t in w: print('%7.1f s heard, not readable'%t)
    print(len(seen),'calls in %.1f min; best preamble score by minute:'%(N/FS/60),' '.join('%.2f'%r[2] for r in R))
