#!/usr/bin/env python3
"""Satellite roll-call: listen to each good pass and note who was heard, how strongly and where in the sky.
rollcall.py [--until ISO, UTC] | --list. Leaves in DATA/rollcall: a .json for each pass (kept), its spectrum second by second
(.npz, about 300 kB) and a 30 s clip (.mp3, .iq8) if something was heard (both for "keep_days")."""
import argparse,datetime as dt,glob,json,os,subprocess,sys,time
import numpy as np
from common import S,Dongle,balloon_hours,claim,claims,doppler,folder,in_hours,look,passes,tle,utc
HERE=os.path.dirname(os.path.abspath(__file__)); AHEAD=dt.timedelta(hours=36)       # (passes are worked out this far on)
FS=288000; N=2048; OFF=70000; HALF=60000; BIN=FS/N
# name, number, centre Hz, half the band looked at, widths of signal looked for (Hz), how to listen to it
SATS=[('RS-44',44909,435.640e6,38000,(140,700),'usb'),('SO-50',27607,436.795e6,9000,(700,8000),'fm'),
 ('AO-73 FUNcube',39444,145.950e6,24000,(140,1500),'usb'),('FO-29',24278,435.840e6,48000,(140,700),'usb'),('AO-7',7530,145.950e6,31000,(140,700),'usb'),
 ('JO-97',43803,145.855e6,24000,(140,1500),'usb'),('AO-91',43017,145.960e6,9000,(700,8000),'fm'),('ISS',25544,437.810e6,24000,(700,8000),'fm'),
 ('Meteor M2-3',57166,137.900e6,45000,(76000,),None),('Meteor M2-4',59051,137.900e6,45000,(76000,),None)]
MOST=4                                                         # (passes a satellite a day)
KEEP=int(HALF/BIN); W=np.hanning(N).astype(np.float32)
def spectra(d,iq):
    """a row a second (dB, +-60 kHz of the centre), and the +-48 kHz itself into iq (96 kHz, signed 8-bit)"""
    rows=[]; h=np.sinc(2*46000/FS*(np.arange(31)-15))*np.hamming(31); h=(h/h.sum()).astype(np.float32); tail=np.zeros(30,np.complex64); k=0
    mix=np.exp(-2j*np.pi*OFF/FS*np.arange(FS)).astype(np.complex64)            # (OFF is a whole number of turns a second)
    while True:
        b=d.read(FS*2)
        if len(b)<FS*2: break
        x=np.frombuffer(b,np.uint8).astype(np.float32)-127.4; x=(x[::2]+1j*x[1::2]).astype(np.complex64)*mix
        P=np.fft.fftshift(np.mean(np.abs(np.fft.fft(x[:FS//N*N].reshape(-1,N)*W,axis=1))**2,axis=0)); rows.append(10*np.log10(P[N//2-KEEP:N//2+KEEP+1]+1e-9))
        z=np.concatenate([tail,x]); tail=z[-30:]; y=np.lib.stride_tricks.sliding_window_view(z,31)[::3]@h
        iq.write(np.clip(np.stack([y.real,y.imag],1)*6,-127,127).astype(np.int8).tobytes())
    return np.array(rows,np.float32)
def smooth(a,n):
    if n<2: return a
    c=np.cumsum(np.pad(a,((0,0),(n//2+1,n-n//2-1)),mode='edge'),axis=1); return (c[:,n:]-c[:,:-n])/n
def find(D,dop,half,widths,span=40):
    """Something moving with the satellite's Doppler. -> dict: heard, db, at (s), hz, secs. A steady birdie stays put, so it's
    taken away first; and what's found must be clearly stronger along the right Doppler than along none, or the wrong way round."""
    T,B=D.shape; f=(np.arange(B)-B//2)*BIN; wide=widths[0]>20000; best=dict(heard=False,db=0.0,at=None,hz=None,secs=0,control=0.0)
    if T<60: return best
    X=D-np.percentile(D,25,axis=0)
    X=X-(np.median(X[:,abs(f)>50000],axis=1) if wide else np.median(X,axis=1))[:,None]; X=np.clip(X,-3,12)
    if not wide:                                              # blank what stays put for 90 s, on and off or steadily (narrow, against its neighbours)
        R=X-np.median(np.lib.stride_tricks.sliding_window_view(np.pad(X,((0,0),(3,3)),mode='edge'),7,axis=1),axis=2)
        n=min(90,T); c=np.cumsum(np.vstack([np.zeros(B),R]),axis=0); bad=((c[n:]-c[:-n])/n).max(0)>.45
        bad=np.convolve(bad,np.ones(3),'same')>0; X[:,bad]=0
    def along(sign):
        Y=np.empty_like(X)
        for i in range(T): Y[i]=np.roll(X[i],-int(round(sign*dop[i]/BIN)))
        return Y
    def peak(Y,w):
        Z=smooth(Y,max(1,int(w/BIN))); n=min(span,T); c=np.cumsum(np.vstack([np.zeros(B),Z]),axis=0); M=(c[n:]-c[:-n])/n
        ok=abs(f)<(3000 if wide else half); M=M-(0 if wide else np.median(M,axis=1)[:,None]); M=M[:,ok]; i=np.unravel_index(M.argmax(),M.shape); return M[i],i[0],f[ok][i[1]],Z
    for w in widths:
        v,i,hz,Z=peak(along(1),w); others=[] if wide else [peak(along(q),w) for q in (0,-1)]; ctl=max([q[0] for q in others],default=0.0)
        need={True:0.8,False:1.6 if w<300 else 1.0 if w<2000 else 0.6}[wide]
        tens=lambda Z,hz:(lambda col:np.array([col[j:j+10].mean() for j in range(0,T-9,10)]))(Z[:,int(np.argmin(abs(f-hz)))])
        c10=tens(Z,hz); secs=10*np.sum(c10>need*.8); still=max([10*np.sum(tens(q[3],q[2])>need*.8) for q in others],default=0)
        ok=bool(v>need and (wide or v>1.4*ctl or (secs>=40 and secs>1.4*still)))      # (stronger in step with the satellite, or in step for longer)
        r=dict(heard=ok,maybe=bool(v>need and not ok),db=round(float(v),1),at=int(i+span//2),hz=round(float(hz)),secs=int(secs),still=int(still),control=round(float(ctl),1),each10s=[round(float(q),1) for q in c10])
        if (ok,v/need)>(best['heard'],best.get('_',0)): best={**r,'_':v/need}
    best.pop('_',None); return best
def clip(iqpath,base,at,hz,dop,mode):
    """30 s round `at`: the 24 kHz round what was heard, still in Doppler: straightened out, and as sound"""
    a=max(0,at-15); x=np.fromfile(iqpath,np.int8,count=30*192000,offset=a*192000).astype(np.float32); x=x[::2]+1j*x[1::2]; n=len(x)//96000
    if n<5: return
    x=x[:n*96000]; t=np.arange(len(x))/96000; d=np.interp(t+a,np.arange(len(dop)),dop)+hz; x=x*np.exp(-2j*np.pi*np.cumsum(d)/96000)
    h=np.sinc(2*9000/96000*(np.arange(95)-47))*np.hamming(95); h/=h.sum(); y=np.convolve(x,h,'same')[::4]; m=np.percentile(abs(y),99.5)
    np.clip(np.stack([y.real,y.imag],1)/m*110,-127,127).astype(np.int8).tofile(base+'.iq8')
    if mode=='fm': g=np.angle(y[1:]*np.conj(y[:-1]))*6000; lo,hi=280,3300
    else: g=np.real(y*np.exp(2j*np.pi*900/24000*np.arange(len(y))))/m*20000; lo,hi=200,2700                  # (the strongest part at 900 Hz: near enough for Morse)
    k=np.arange(121)-60; q=(2*hi/24000*np.sinc(2*hi/24000*k)-2*lo/24000*np.sinc(2*lo/24000*k))*np.hamming(121)
    subprocess.run(['nice','lame','--quiet','-r','-s','24','--bitwidth','16','-m','m','-b','48','-',base+'.mp3'],input=np.clip(np.convolve(g,q,'same'),-32000,32000).astype('<i2').tobytes(),stderr=subprocess.DEVNULL)
def messages(tmp,base,half,until):
    """FT4 and FT8 callers in the whole pass (ftpass.py), before the next one is due. The I/Q is only in memory, and goes afterwards."""
    try:
        out=subprocess.run(["chrt","-i","0","python3",HERE+"/ftpass.py",tmp,base+".npz",str(until),str(half)],capture_output=True,text=True,timeout=max(60,until-time.time()+60))
        r=json.loads(out.stdout or "null")
        if r is None: raise RuntimeError(out.stderr.strip()[-200:])
        json.dump(r,open(base+".messages.txt","w"),indent=1)
        print(f"  messages: {len(r['messages'])}, {r['slots']} of {r['of']} slots looked at",flush=True)
        for m in r["messages"]: print(f"  MESSAGE {m['at']} {m['mode']} {m['mhz']} MHz: {m['text']}",flush=True)
    except Exception as e: print(f"  messages: {type(e).__name__}: {e}",flush=True)
def one(sat,s,a,b,top,log=None,until=None):
    name,num,f0,half,widths,mode=sat; log=log or folder('rollcall'); base=f"{log}/{a:%m%d-%H%M}-{name.replace(' ','_')}"
    d=Dongle(f0-OFF,FS,b); tmp='/tmp/rollcall.iq8'
    if d.p is None: json.dump({'sat':name,'start':a.isoformat(),'top':round(top),'heard':None,'why':'the dongle was in use'},open(base+'.json','w')); print(f'{name}: the dongle was in use',flush=True); return
    try:
        with open(tmp,'wb') as iq: D=spectra(d,iq)
    finally: d.close()
    try:
        ts=[d.t0+dt.timedelta(seconds=i+.0) for i in range(len(D))] if d.t0 else []; dop=np.array([doppler(s,t,f0) for t in ts]); r=find(D,dop,half,widths) if len(D) else {'heard':None}
        r.update(sat=name,start=a.isoformat(),top=round(top),seconds=len(D),cut_short=d.cut,sky=[[round(v) for v in look(s,t)] for t in ts[5::10]])
        if len(D): np.savez_compressed(base+'.npz',db2=np.clip(D*2,0,255).astype(np.uint8),dop=dop.astype(np.float32),t0=str(d.t0),f0=f0)
        if r['heard'] and mode: clip(tmp,base,r['at'],r['hz'],dop,mode)
        json.dump(r,open(base+'.json','w')); w=look(s,ts[r['at']]) if r.get('at') and r['at']<len(ts) else (0,0)
        print(f"{name} ({top:.0f} deg): "+(f"HEARD {r['db']} dB at {f0/1e6+r['hz']/1e6:.4f} MHz for about {r['secs']} s, best {w[0]:.0f} up, bearing {w[1]:.0f}" if r['heard'] else ("maybe" if r.get("maybe") else "not heard")+f" ({len(D)} s, {r.get('db')} dB, control {r.get('control')})")+(' [cut short]' if d.cut else ''),flush=True)
        if mode=='usb' and len(D)>60 and not d.cut: messages(tmp,base,half,until() if until else time.time()+1200)
    finally: os.remove(tmp)
BOOK={}
def book(sat,now,end):
    """Its passes from now to the end, worked out once for each orbit fetched (it takes a Pi 2 some seconds)"""
    k=sat[1]
    if k not in BOOK or BOOK[k][2]<time.time()-12*3600 or BOOK[k][3]<min(end,now+dt.timedelta(hours=20)):
        s=tle(k); to=min(end,now+AHEAD); BOOK[k]=(s,passes(s,now,max(0,(to-now).total_seconds()/3600),10,20) if s else [],time.time(),to)
    return BOOK[k][0],BOOK[k][1]
def plan(now,end,done,avoid=()):
    """The next pass to listen to: soonest first; of ones that overlap, the satellite tried least, then the higher.
    None in the balloons' hours, nor when another experiment has asked for the dongle (avoid)."""
    c=[]; hours=balloon_hours(before=0,after=20)          # (a balloon may still be coming down)
    for sat in SATS:
        s,ps=book(sat,now,end)
        for a,b,top in ps:
            if b>end or a<now or in_hours(a,hours) or in_hours(b,hours) or done.get((sat[0],a.date()),0)>=MOST or any(a<y and b>x for x,y,_ in avoid): continue
            c.append((a,b,top,sat,s))
    if not c: return None
    c.sort(key=lambda q:q[0]); first=c[0]; same=[q for q in c if q[0]<first[1]]
    return min(same,key=lambda q:(sum(v for (n,_),v in done.items() if n==q[3][0]),-q[2]))
def tried():
    """how often each satellite has been listened to, by day (what is in the log)"""
    done={}
    for p in glob.glob(folder('rollcall')+'/*.json'):
        with open(p) as f: r=json.load(f)
        k=(r['sat'],dt.datetime.fromisoformat(r['start']).date()); done[k]=done.get(k,0)+1
    return done
def coming(end):
    """the passes still to be listened to in the next day, as main() will choose them: [(start, end, highest, name)]"""
    t=utc(); done=tried(); out=[]; to=min(end,t+dt.timedelta(hours=24)); avoid=claims('rollcall')
    while t<to and (p:=plan(t,to,done,avoid)):
        a,b,top,sat,_=p; out.append((a,b,round(top),sat[0])); k=(sat[0],a.date()); done[k]=done.get(k,0)+1; t=b+dt.timedelta(seconds=20)
    return out
def track(s,a,b,n=8):
    """the way across the sky, for a chart: n places evenly in time, "degrees up bearing;..." (60 characters at most)"""
    return ';'.join('%d %d'%(max(0,round(e)),round(z)%360) for e,z in (look(s,a+(b-a)*i/(n-1)) for i in range(n)))
def everyone(end,hours=24):
    """every good pass in the next day, listened to or not: [(start, end, highest, name, track, listened to)], soonest first"""
    t=utc(); to=t+dt.timedelta(hours=hours); books=[(sat,*book(sat,t,to)) for sat in SATS]; out=[]          # (first, so that coming() uses the same)
    mine={(name,a) for a,_,_,name in coming(end)} if t<end else set()
    for sat,s,ps in books:
        out+=[(a,b,round(top),sat[0],track(s,a,b),(sat[0],a) in mine) for a,b,top in ps if b>t and a<to]
    return sorted(out,key=lambda q:q[0])
def tidy():
    """the big files go after a while (keep_days; 0: never); what was heard, the .json, stays"""
    old=time.time()-S['keep_days']*86400
    for p in glob.glob(folder('rollcall')+'/*') if S['keep_days'] else ():
        if p.endswith(('.npz','.iq8','.mp3')) and os.path.getmtime(p)<old: os.remove(p)
def ends(text=None):
    return dt.datetime.fromisoformat(text) if (text:=text or S['rollcall_until']) else dt.datetime(9000,1,1)
def main():
    p=argparse.ArgumentParser(); p.add_argument('--until',help='UTC, 2026-12-24T23:00 (else "rollcall_until" in the settings; else for good)')
    p.add_argument('--list',action='store_true',help='print the passes to come, and stop'); o=p.parse_args(); end=ends(o.until)
    if o.list:
        for a,b,top,name in coming(end): print(f'{a:%a %H:%M}-{b:%H:%M} {name} {top}')
        return
    done=tried()
    while utc()<end:
        n=plan(utc()+dt.timedelta(seconds=5),end,done,claims('rollcall'))
        if n is None:
            claim('rollcall')
            if (end-utc()).total_seconds()<1800: break
            time.sleep(900); continue
        a,b,top,sat,s=n; claim('rollcall',a,b,sat[0]); print(f'next: {sat[0]} at {a:%d %b %H:%M} UTC, {top:.0f} deg',flush=True)
        while (w:=(a-utc()).total_seconds())>0:
            time.sleep(min(w,60))
            if any(a<y and b>x for x,y,_ in claims('rollcall')): break                       # (somebody has asked for that time since)
        if w>0: continue
        def until():                      # (the next pass, less half a minute; at most 40 minutes)
            n=plan(utc()+dt.timedelta(seconds=5),end,{**done,(sat[0],a.date()):done.get((sat[0],a.date()),0)+1},claims('rollcall'))
            return time.time()+min(2400,max(0,(n[0]-utc()).total_seconds()-30) if n else 2400)
        try: one(sat,s,a,b,top,until=until); tidy()
        except Exception as e: print(f'{sat[0]}: {type(e).__name__}: {e}',flush=True); time.sleep(30)
        done[(sat[0],a.date())]=done.get((sat[0],a.date()),0)+1
    print('roll-call over',flush=True)
if __name__=='__main__': main()
