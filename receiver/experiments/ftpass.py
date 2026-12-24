"""FT4 and FT8 messages in a whole satellite pass. ftpass.py PASS.iq8 PASS.npz DEADLINE(unix): prints a JSON list.
The I/Q is rollcall.py's: 96 kHz, signed 8-bit, round f0. The downlink's Doppler is taken off, then every slot is cut out and
each 5.5 kHz of the band given to decode_ft8 (ft8_lib, built by install.sh to look at 100-5900 Hz) as a 12 kHz sound."""
import sys,os,json,time,wave,subprocess,tempfile,numpy as np,datetime as dt
from concurrent.futures import ThreadPoolExecutor
DECODE=os.environ.get('DECODE_FT8',os.path.dirname(os.path.abspath(__file__))+'/bin/decode_ft8'); FS=96000; LATE=.6      # (t0 is noted after the first second is in: too late by this)
STEP=5500; EDGE=44000; MODES=(('FT4',7.5,['-ft4']),('FT8',15.,[]))
def main(iqp,npz,deadline,half=EDGE,workers=2):
    z=np.load(npz); dop=z['dop'].astype(float); f0=float(z['f0']); t0=dt.datetime.fromisoformat(str(z['t0'])).replace(tzinfo=dt.timezone.utc).timestamp()-LATE
    secs=os.path.getsize(iqp)//(2*FS); raw=np.memmap(iqp,np.int8,'r'); got={}; ph=np.concatenate([[0],np.cumsum((dop[1:]+dop[:-1])/2)])   # cycles at each second
    jobs=[]
    for mode,slot,args in MODES:
        k=int(np.ceil(t0/slot))
        while (k+1)*slot<=t0+secs+.8: jobs.append((k*slot,mode,slot,args)); k+=1
    half=min(half,EDGE); mid=t0+secs/2; jobs.sort(key=lambda j:(abs(j[0]+j[2]/2-mid),j[1]))      # (the middle of the pass first, in case the time runs out)
    done=0; tmp=tempfile.mkdtemp(prefix='ftpass',dir='/tmp')
    def one(a):
        i,args,snd=a; p=f'{tmp}/{i}.wav'
        with wave.open(p,'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(12000); w.writeframes(snd.tobytes())
        return i,subprocess.run([DECODE,*args,p],capture_output=True,text=True,timeout=60).stdout
    with ThreadPoolExecutor(workers) as ex:
        for at,mode,slot,args in jobs:
            if time.time()>deadline: break
            n=int(slot*FS); i0=int(round((at-t0)*FS)); lo,hi=max(0,i0),min(i0+n,secs*FS); x=np.zeros(n,np.complex64)
            b=np.asarray(raw[2*lo:2*hi],np.float32); x[lo-i0:hi-i0]=b[::2]+1j*b[1::2]; t=(np.arange(i0,i0+n)/FS)
            sec=np.arange(len(dop)); c=np.interp(t,sec,ph)      # (straight lines between seconds: under 0.02 of a turn out)
            j=np.clip(t.astype(int),0,len(dop)-2); u=t-j; c=ph[j]+dop[j]*u+(dop[j+1]-dop[j])*u*u/2
            F=np.fft.fft(x*np.exp(-2j*np.pi*(c%1)).astype(np.complex64)); m=int(slot*12000); batch=[]
            for lo_f in range(-half,half,STEP):          # this window's sound is 200 Hz up from lo_f
                k0=int(round((lo_f-200)*slot)); s=np.fft.irfft(np.concatenate([F[np.arange(k0,k0+m//2)%n],[0]]),m); pk=abs(s).max()
                batch.append((lo_f,args,(s/(pk+1e-9)*20000).astype('<i2')))
            for lo_f,out in ex.map(one,batch):
                for l in out.splitlines():
                    if '~' not in l: continue
                    h,msg=l.split('~',1); q=h.split(); msg=' '.join(msg.split()); key=(mode,int(at),msg)
                    r={'at':dt.datetime.fromtimestamp(at,dt.timezone.utc).strftime('%Y-%m-%d %H:%M:%S'),'mode':mode,'text':msg,'mhz':round((f0+lo_f-200+float(q[3]))/1e6,4),'score':float(q[1]),'dt':float(q[2])}
                    if key not in got or got[key]['score']<r['score']: got[key]=r
            done+=1
    subprocess.run(['rm','-r',tmp]); return {'messages':sorted(got.values(),key=lambda r:r['at']),'slots':done,'of':len(jobs)}
if __name__=='__main__': print(json.dumps(main(sys.argv[1],sys.argv[2],float(sys.argv[3]),*map(int,sys.argv[4:]))))
