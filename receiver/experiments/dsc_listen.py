#!/usr/bin/env python3
"""Channel 70 (marine DSC calls) in the gaps: dsc_listen.py. Borrows the VHF dongle when nobody wants it. A radio that asks gets
it at once; it's out of the way a minute before each satellite pass and in the weather balloons' hours, and takes turns with the
ships (AIS). Leaves in DATA/dsc calls.jsonl, and a 2 s clip (24 kHz I/Q, 16-bit) of each call and of anything that sounds like
one but can't be read (clips/, 80 at most a run). For interest only: never to be relied on for safety."""
import datetime as dt,json,multiprocessing as mp,os,sys,time
import numpy as np
import dsc
from common import S,Dec,ask,balloon_hours,borrow,claims,fir,folder,in_hours,rtl_sdr,utc
FS=240000; OFF=60000; F=156.525e6; R=24000; BLOCK=20; LAP=2; TONES=5.0; SPELL=8*60; SHIPS=150    # (with the ships on: a spell of 8 minutes, then time for theirs)
def tones(z):
    """the best 0.4 s: dB of sound at 1.1-2.3 kHz over the hiss at 4-8 kHz (which a signal quietens) -> (score, sample)"""
    f=np.angle(z[1:]*np.conj(z[:-1])); f=f[:len(f)//240*240].reshape(-1,240); P=np.abs(np.fft.rfft((f-f.mean(1)[:,None])*np.hanning(240),axis=1))**2
    m=lambda x:np.convolve(x,np.ones(40),'valid'); r=10*np.log10((m(P[:,11:24].mean(1))+1e-9)/(m(P[:,40:81].mean(1))+1e-9)); i=int(r.argmax()); return float(r[i]),i*240
def worker(q,out):
    os.nice(5); os.makedirs(out+'/clips',exist_ok=True); seen=[]; n=0; secs=0; top=-99; hour=None; calls=0
    def clip(t,z,i,why):
        nonlocal n
        if n<80: a=max(0,i-R//2); y=z[a:a+2*R]; np.clip(np.stack([y.real,y.imag],1),-32000,32000).astype('<i2').tofile(f'{out}/clips/{t:%m%d-%H%M%S-%f}-{why}.s16'); n+=1
    while (j:=q.get()) is not None:
        t0,z=j; ms,weak,score=dsc.decode(z); lim=(BLOCK+LAP/2)*R; secs+=BLOCK; v,i=tones(z); top=max(top,v)
        at=lambda x:t0+dt.timedelta(seconds=float(x))
        for x,c,m in ms:
            t=at(x)
            if any(abs((t-u).total_seconds())<.5 for u in seen): continue
            seen=seen[-20:]+[t]; calls+=1; r=dict(t=t.isoformat(timespec='milliseconds'),q=round(c,2),**m)
            open(out+'/calls.jsonl','a').write(json.dumps(r)+'\n'); clip(t,z,int(x*R),'call'); print('CALL',json.dumps(r),flush=True)
        for x in weak:
            if x*R<lim: clip(at(x),z,int(x*R),'unread'); print('heard, not readable',at(x),flush=True)
        if v>TONES and not ms and not weak and i<lim: clip(at(i/R),z,i,'tones'); print(f'sounds like the two tones, no start found {at(i/R)} ({v:.2f})',flush=True)
        if hour is None: hour=t0
        if (t0-hour).total_seconds()>1800: print(f'{secs/60:.0f} min listened, {calls} calls, nearest to the tones {top:.2f}',flush=True); hour=t0; top=-99
    print(f'over: {secs/60:.0f} min listened, {calls} calls',flush=True)
def run(src,q,t0=None):
    """one spell: src's bytes to 24 kHz, handed over in 20 s pieces that overlap by 2 s"""
    d1,d2=Dec(fir(18000,FS,41),5,np.complex64),Dec(fir(8500,48000,61),2,np.complex64); n=FS//2; osc=np.exp(-2j*np.pi*OFF*np.arange(n)/FS).astype(np.complex64)
    buf=[]; have=0; k=0
    while True:
        b=src.read(n*2)
        if len(b)<n*2: break
        if t0 is None: t0=utc()-dt.timedelta(seconds=.5)
        x=np.frombuffer(b,np.uint8).astype(np.float32)-127.4; buf.append(d2(d1((x[::2]+1j*x[1::2])*osc))*200); have+=len(buf[-1]); k+=1
        if have>=(BLOCK+LAP)*R:
            z=np.concatenate(buf); q.put((t0+dt.timedelta(seconds=k/2-len(z)/R),z)); z=z[BLOCK*R:]; buf=[z]; have=len(z)
    if have>3*R: z=np.concatenate(buf); q.put((t0+dt.timedelta(seconds=k/2-len(z)/R),z))
    return k/2
def room():
    """seconds it may listen for from now (15 minutes at most: longer, and it borrows again)"""
    now=utc(); h=balloon_hours()
    if in_hours(now,h): return 0
    most=dt.timedelta(seconds=SPELL if S['ships'] else 900); lim=[now+most]+[a-dt.timedelta(seconds=60) for a,_,_ in claims()]
    m=now.replace(hour=0,minute=0,second=0,microsecond=0); lim+=[t for a,_ in h for t in [m+dt.timedelta(minutes=a)] if t>now]
    return (min(lim)-now).total_seconds()
def main():
    out=folder('dsc'); ctx=mp.get_context('fork'); q=ctx.Queue(6); w=ctx.Process(target=worker,args=(q,out)); w.start(); why=None
    def say(x):
        nonlocal why
        if x!=why: print(f'{utc():%H:%M:%S} {x}',flush=True); why=x
    try:
        while True:
            try:
                s=room(); j=ask('/status')
                if 'error' in j: say('waiting: the background service is not answering'); time.sleep(15); continue
                if s<90 or j['borrowed_s'] or j['receiver_busy'] or j['job']=='sondes': say('waiting: '+("a pass, or the balloons' hours" if s<90 else 'a radio, a pass, a balloon or the ships have the dongle')); time.sleep(15); continue
                if not borrow('/borrow?s=60'): time.sleep(15); continue
                time.sleep(.5); p=rtl_sdr(F-OFF,FS,s)
                if not borrow(f'/borrow?s={s+30:.0f}&pid={p.pid}'): p.terminate(); p.wait(); time.sleep(15); continue
                say(f'listening, for up to {s/60:.0f} min')
                try: got=run(p.stdout,q)
                finally: p.terminate(); p.wait()
                mine=got>s-5
                if mine: borrow('/borrow?s=0')
                say(f'stopped after {got/60:.1f} min'+('' if mine else ' (a radio wanted the dongle)' if got else ' (nothing came from the dongle: is it there, and free?)')); time.sleep(SHIPS if mine and S['ships'] else 5 if mine else 30)
            except Exception as e: print(f'{type(e).__name__}: {e}',flush=True); time.sleep(30)
            if not w.is_alive(): sys.exit('the decoder died')
    finally:
        q.put(None); w.join(60)
if __name__=='__main__': main()
