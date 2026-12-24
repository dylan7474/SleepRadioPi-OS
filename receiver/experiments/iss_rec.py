#!/usr/bin/env python3
"""Record the space station's voice repeater (437.800 MHz FM) over the next pass: iss_rec.py, or iss_rec.py --list.
sleepradio-iss.timer runs it a few minutes before a pass you choose. It works out the pass, waits for the VHF dongle to be free
(it never takes it from someone listening), follows the Doppler shift, and leaves in DATA/iss an MP3, the narrow I/Q (48 kHz,
signed 8-bit: to have another go at) and a .json saying when a signal was heard."""
import datetime as dt,json,subprocess,sys,time
import numpy as np
from common import Dec,Dongle,claim,doppler,fir,folder,look,passes,tle,utc
F0=437.800e6; TUNE=437.740e6; FS=240000
def next_pass(s,now,mins):
    t=now; a=None; top=0
    while t<now+dt.timedelta(minutes=mins) or a:
        el=look(s,t)[0]
        if el>2: a=a or t; top=max(top,el)
        elif a:
            if top>8: return a,t,top
            a=None; top=0
        t+=dt.timedelta(seconds=5)
def demod(src,dop,base):
    """src: a file of rtl_sdr's bytes; dop(seconds in) -> Hz. -> the hiss in each half second"""
    d1,d2=Dec(fir(18000,FS,41),5,np.complex64),Dec(fir(7500,48000,61),2,np.complex64)
    au=Dec((fir(3300,24000,81)-fir(280,24000,81)),1,np.float32); hi=np.hanning(1024)
    iq=open(base+'.iq8','wb'); mp3=subprocess.Popen(['nice','lame','--quiet','-r','-s','24','--bitwidth','16','-m','m','-b','48','-',base+'.mp3'],stdin=subprocess.PIPE)
    ph=0.0; last=np.complex64(1); n=FS//2; k=0; heard=[]
    while True:
        b=src.read(n*2)
        if len(b)<n*2: break
        x=np.frombuffer(b,np.uint8).astype(np.float32)-127.4; x=x[::2]+1j*x[1::2]
        a,z=(F0-TUNE)+dop(k/2),(F0-TUNE)+dop(k/2+.5); t=np.arange(n)/FS
        p=ph+2*np.pi*(a*t+(z-a)*t*t); ph=(ph+2*np.pi*(a+z)/2*.5)%(2*np.pi)
        y=d1((x*np.exp(-1j*p)).astype(np.complex64)); y48=np.clip(np.stack([y.real,y.imag],1)*4,-127,127).astype(np.int8); iq.write(y48.tobytes())
        c=d2(y); q=np.concatenate([[last],c]); last=c[-1]; f=np.angle(q[1:]*np.conj(q[:-1])).astype(np.float32)
        P=np.mean(np.abs(np.fft.rfft(f[:len(f)//1024*1024].reshape(-1,1024)*hi,axis=1))**2,axis=0); fr=np.arange(513)*24000/1024
        noise=float(P[(fr>5000)&(fr<7500)].mean())            # (a carrier quiets the hiss above speech)
        heard.append(noise); g=au(f)*6500; mp3.stdin.write(np.clip(g,-32000,32000).astype('<i2').tobytes()); k+=1
    mp3.stdin.close(); mp3.wait(); iq.close()
    return heard
def signal_at(h):
    """the half seconds (in s) with a carrier: much less hiss than the noisiest"""
    ref=float(np.percentile(h,90)) if h else 0; return [i/2 for i,v in enumerate(h) if v<ref/4]
def main():
    s=tle(25544); now=utc()
    if s is None: sys.exit('no orbit for the space station: is this computer on the internet?')
    if '--list' in sys.argv:
        for a,b,top in passes(s,now,72,2,20): print(f'{a:%a %d %b %H:%M}-{b:%H:%M} UTC, {top:.0f} degrees up')
        return
    p=next_pass(s,now,30)
    if not p: print('no pass in the next half hour'); return
    a,b,top=p; print('pass %s to %s UTC, %d degrees up'%(a.strftime('%H:%M:%S'),b.strftime('%H:%M:%S'),top),flush=True)
    a-=dt.timedelta(seconds=20); b+=dt.timedelta(seconds=20); claim('iss',a,b,'the space station')
    time.sleep(max(0,(a-utc()).total_seconds()))
    d=Dongle(TUNE,FS,b)
    if d.p is None: print('the dongle was in use for the whole pass: nothing recorded'); return
    base=folder('iss')+'/iss-'+a.strftime('%Y-%m-%d-%H%M')
    try: h=demod(d,lambda x:doppler(s,d.t0+dt.timedelta(seconds=x),F0),base)
    finally: d.close()
    on=signal_at(h)
    with open(base+'.json','w') as f: json.dump({'pass':[a.isoformat(),b.isoformat(),round(top)],'started':(d.t0 or a).isoformat(),'seconds':len(h)/2,'signal_at_s':on},f)
    print('recorded %.0f s; a signal for %.0f s of it -> %s.mp3'%(len(h)/2,len(on)/2,base),flush=True)
if __name__=='__main__': main()
