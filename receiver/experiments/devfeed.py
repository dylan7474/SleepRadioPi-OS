#!/usr/bin/env python3
"""The DEV window's data (port 8077, JSON, read-only): everything the receiver's experiments have, as tables and logs.
And ships (AIS): 2 minutes in every 10 with the VHF dongle, when nobody wants it (radios, satellite passes, balloons first).
In memory only: written down when it's stopped (DATA/dev/memory.json), so that a restart or an update loses nothing.
A feed of your own that doesn't change: put a list of them in DATA/dev/extra.json. devfeed.py [--port N] [--no-ships]"""
import argparse,datetime as dt,glob,json,math,os,re,signal,subprocess,sys,threading,time
from http.server import ThreadingHTTPServer,BaseHTTPRequestHandler
from common import LAT,LON,S,RUN,ask,balloon_hours,borrow,claims,folder,in_hours,rtl_sdr
from common import utc as now
import rollcall
HERE=os.path.dirname(os.path.abspath(__file__)); CATCHER=os.environ.get('AIS_CATCHER',HERE+'/bin/AIS-catcher'); UTC=dt.timezone.utc
def sh(*a,t=20):
    try: return subprocess.run(a,capture_output=True,text=True,timeout=t).stdout
    except Exception as e: return f'({e})'
NOISE='^(?!.*Failed to open /run/systemd)'                      # (systemd grumbling about a finished one-off job: not news. NB journalctl -g with -n gives newest first)
# ---- ships
SHIPS={}; AIS=[]; RAW=[]; LOCK=threading.Lock()
KEEP={'shipname':'name','name':'name','shiptype_text':'type','aid_type_text':'type','destination':'to','status_text':'status','speed':'kn','course':'course','lat':'lat','lon':'lon','callsign':'call','draught':'draught','eta':'eta'}
def far(a,b):
    p,q,d=LAT,math.radians(a),math.radians(b)-LON; c=math.acos(max(-1,min(1,math.sin(p)*math.sin(q)+math.cos(p)*math.cos(q)*math.cos(d))))*6371/1.852
    return c,math.degrees(math.atan2(math.sin(d)*math.cos(q),math.cos(p)*math.sin(q)-math.sin(p)*math.cos(q)*math.cos(d)))%360
def heard(m,t):
    if not isinstance(m.get('mmsi'),int): return
    s=SHIPS.setdefault(m['mmsi'],{'n':0,'best':-99,'kinds':set()}); s['n']+=1; s['t']=t; s['best']=max(s['best'],m.get('signalpower',-99)); s['kinds'].add(m.get('type'))
    for k,v in KEEP.items():
        x=m.get(k)
        if x is None or x=='' or (k=='lat' and abs(x)>90) or (k=='lon' and abs(x)>180): continue
        s[v]=x.strip() if isinstance(x,str) else x
    if m.get('to_bow') is not None: s['len']=m['to_bow']+m.get('to_stern',0)
    if len(SHIPS)>400: del SHIPS[min(SHIPS,key=lambda k:SHIPS[k]['t'])]
def clear(sec):
    """may ships have the dongle for `sec` seconds from now? -> '' or why not"""
    n=now(); e=n+dt.timedelta(seconds=sec); h=balloon_hours()
    if in_hours(n,h) or in_hours(e,h): return "the balloons' hours"
    for a,_,what in claims():
        if a-dt.timedelta(seconds=60)<e: return f'a satellite pass ({what})'
    j=ask('/status')
    if 'error' in j: return 'the background service is not answering'
    return 'the dongle is in use' if j.get('receiver_busy') or j.get('borrowed_s') or j.get('job')=='sondes' else ''
def listen(sec):
    """one turn: the dongle into AIS-catcher -> (seconds, messages, ships)"""
    if not borrow('/borrow?s=30'): return None
    time.sleep(.5); r=rtl_sdr(162e6,288000,sec)
    c=subprocess.Popen(['nice',CATCHER,'-r','CU8','.','-s','288000','-o','5'],stdin=r.stdout,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,text=True,errors='replace'); r.stdout.close()
    w=threading.Timer(sec+20,lambda:(r.terminate(),c.terminate())); w.start(); t=time.time(); n=0; who=set()
    try:
        if not borrow(f'/borrow?s={sec+15}&pid={r.pid}'): return None
        for l in c.stdout:
            try: m=json.loads(l)
            except ValueError: continue
            with LOCK: heard(m,time.time()); RAW.insert(0,f"{now():%H:%M:%S} {' '.join(m.get('nmea',[]))}  type {m.get('type')} {m.get('mmsi')} {m.get('signalpower',0):.0f} dB"); del RAW[150:]
            n+=1; who.add(m.get('mmsi'))
        return time.time()-t,n,who
    finally:
        w.cancel(); r.terminate(); c.terminate(); r.wait(); c.wait()
        if ask('/status').get('borrowed_s') and not ask('/status','receiver').get('running'): borrow('/borrow?s=0')
def ships():
    why=None
    while True:
        try:
            why2=clear(135)
            if why2:
                if why2!=why: AIS.insert(0,f'{now():%d %b %H:%M:%S} waiting: {why2}')
                why=why2; time.sleep(20); continue
            why=None; at=now(); g=listen(120)
            if g is None: time.sleep(20); continue
            TURNS.append([at.replace(tzinfo=UTC).timestamp(),at.replace(tzinfo=UTC).timestamp()+g[0],f'{g[1]} messages, {len(g[2])} ships',int(g[1]>0)]); del TURNS[:-200]
            with LOCK: ds=[far(SHIPS[k]['lat'],SHIPS[k]['lon'])[0] for k in g[2] if 'lat' in SHIPS.get(k,{})]
            AIS.insert(0,f'{at:%d %b %H:%M:%S} listened {g[0]:.0f} s: {g[1]} messages from {len(g[2])} stations'+(f', furthest {max(ds):.1f} nm' if ds else '')+(' (cut short: something else wanted the dongle)' if g[0]<110 else '')); del AIS[140:]
            time.sleep(max(20,480+120-g[0]))
        except Exception as e: AIS.insert(0,f'{now():%H:%M:%S} {type(e).__name__}: {e}'); time.sleep(60)
# ---- the timeline: which mode had a dongle, when, and what came of it
DAY=86400; TURNS=[]                                             # (the ships' turns: [start, end, label, collected])
def hist(unit):
    """[(epoch, words)] of a unit's log over the last day, web requests left out"""
    o=sh('journalctl','-u',unit,'--since','-24h','-o','short-unix','--no-pager','-g','receiving|nobody listening|scan433|sondes:|stopping|Stopped |listening|stopped after|started 2026|CALL',t=30); out=[]
    for l in o.splitlines():
        m=re.match(r'(\d+\.\d+) \S+ [^:]+: (.*)',l)
        if m: out.append((float(m[1]),m[2]))
    return out
def receiver_spans(unit):
    S=[]; cur=None
    for t,w in hist(unit):
        g=re.match(r'receiving (.+)',w)
        if g or 'nobody listening' in w or w.startswith('Stopped'):
            if cur: S.append([cur[0],t,cur[1],1]); cur=None
            if g: cur=(t,g[1])
    return S+([[cur[0],None,cur[1],1]] if cur else [])
def job_spans():
    S={'scan433':[],'sondes':[]}; cur={}
    def close(j,t):
        if j in cur: S[j].append([cur.pop(j),t,'',1])
    for t,w in hist('sleepradio-background'):
        g=re.match(r'(starting|stopping) (scan433|sondes)',w)
        if w.startswith('Stopped'): [close(j,t) for j in list(cur)]
        elif g and g[1]=='stopping': close(g[2],t)
        elif g:
            if g[2] in cur and t-cur[g[2]]<60: cur.pop(g[2])       # (it started and died: the dongle was somebody else's)
            else: close(g[2],t)
            cur[g[2]]=t
    for j,t in cur.items(): S[j].append([t,None,'',1])
    return S
BEGAN={}
def began(p,a):
    """when a pass was really listened to from (it may have waited for a radio to finish): its spectrum says"""
    if p not in BEGAN:
        try:
            import numpy as np
            with np.load(p[:-5]+'.npz') as z: BEGAN[p]=dt.datetime.fromisoformat(str(z['t0'])).replace(tzinfo=UTC).timestamp()
        except Exception: BEGAN[p]=a
    return BEGAN[p]
def logs(since=0):
    return sorted(p for p in glob.glob(folder('rollcall')+'/*.json') if os.path.getmtime(p)>since)
def f_time():
    t1=time.time(); t0=t1-DAY; ep=lambda x:dt.datetime.fromisoformat(x).replace(tzinfo=UTC).timestamp()
    J=job_spans(); sats=[]; heard_n=0; n=0
    for p in logs(t0-7200):
        r=json.load(open(p)); a=began(p,ep(r['start']))
        if r.get('seconds'): n+=1; heard_n+=bool(r.get('heard')); sats.append([a,a+r['seconds'],r['sat']+(': HEARD, %s dB'%r['db'] if r.get('heard') else ': maybe' if r.get('maybe') else ': not heard'),int(bool(r.get('heard')))])
    for a,b,what in claims():
        if ep(a.isoformat())<=t1<=ep(b.isoformat()): sats.append([ep(a.isoformat()),None,what+': listening now',0])
    ch=[]; cur=None; calls=0
    for t,w in hist('sleepradio-dsc'):
        if 'listening, for' in w: cur=[t,None,'nothing heard',0]; ch.append(cur)
        elif w.startswith('CALL') and cur: calls+=1; cur[3]=1; cur[2]='calls heard'
        elif 'stopped after' in w and cur: cur[1]=t; cur=None
    with LOCK: ns=len(SHIPS); msgs=sum(s['n'] for s in SHIPS.values())
    sc=ask('/433'); so=ask('/sondes'); rx=receiver_spans('sleepradio-receiver'); hf=receiver_spans('sleepradio-receiver@hf'); fl=len(so.get('flights') or []); names=list(dict.fromkeys(x[2] for x in rx[::-1])); dev=sc.get('devices') or []
    for x in J['sondes']: x[2]='no balloon now' if not fl else f'{fl} balloon'+'s'*(fl>1); x[3]=int(fl>0)
    L=[('Radio: DAB and VHF',rx,', '.join(names[:4]) or 'nobody listened'),('433 MHz sensors',J['scan433'],f"{sc.get('messages',0)} messages, {len(dev)} device{'s' if len(dev)!=1 else ''}"),
       ('Weather balloons',J['sondes'],f'{fl} heard lately'),('Satellites',sats,f'{heard_n} heard in {n} passes'),('Ships (AIS)',[list(x) for x in TURNS],f'{ns} ships, {msgs} messages'),
       ('Channel 70 calls',ch,f'{calls} calls'),('HF receiver (other dongle)',hf,', '.join(dict.fromkeys(x[2] for x in hf[::-1])) [:60] or 'nobody listened')]
    lanes=[]; rows=[]; log=[]; active=[]
    clock=lambda t:time.strftime('%H:%M:%S',time.gmtime(t)); dur=lambda s:f'{int(s//3600)}h {int(s%3600//60):02d}m' if s>=3600 else f'{int(s//60)}m {int(s%60):02d}s'
    for name,S,got in L:
        S=sorted([max(a,t0),min(b or t1,t1),l,c,b is None] for a,b,l,c in S if (b or t1)>t0 and (b is None or b-a>=2)); on=any(x[4] for x in S); tot=sum(x[1]-x[0] for x in S); last=S[-1] if S else None
        if on: active.append(name+(f' ({last[2]})' if last[2] else ''))
        lanes.append(dict(name=name,on=on,note=got,spans=[[round(a),round(b),l,c] for a,b,l,c,_ in S]))
        rows.append([name,'● ON NOW' if on else '–',('since ' if on else '')+clock(last[0] if on else last[1]) if last else 'not today',len(S),dur(tot) if S else '',round(100*tot/DAY,1),got]); log+=[(a,b,name,l,o) for a,b,l,c,o in S]
    return dict(key='time',title='Timeline',about='On now: '+(', '.join(active) or 'nothing: the dongles are resting')+'. The last 24 hours (UTC). A solid bar collected something, an outline did not. One VHF dongle does everything but HF, so only one of those runs at a time.',
        **{'from':round(t0),'to':round(t1)},lanes=lanes,columns=['mode','now','last on UTC','turns','time on','% of day','collected'],rows=rows,lines=[f"{clock(a)} to {'now     ' if o else clock(b)}  {dur(b-a):>8}  {n}{': '+l if l else ''}" for a,b,n,l,o in sorted(log,reverse=True)])
# ---- the feeds
def f_log():
    o=sh('journalctl',*[x for u in ('sleepradio-rollcall','sleepradio-dsc','sleepradio-iss') for x in ('-u',u)],'-g',NOISE,'-o','short-iso','-n','250','--no-pager').splitlines()
    out=[]
    for l in o:
        m=re.match(r'\d+-(\d+)-(\d+)T(\d+:\d+:\d+)\S* \S+ ([^\[:]+)\[?\d*\]?: (.*)',l)
        if m and not re.search(r'librtl|zero-copy|Consumed|Reading samples|WARNING: libsnd|Compile without',m[5]): out.append(f'{m[2]}/{m[1]} {m[3]} {m[5]}')
    return dict(key='log',title='Everything',about='What every experiment on the receiver has said, newest first (UTC).',lines=out+['Ships: '+x for x in AIS[:20]])
BARS=' ▁▂▃▄▅▆▇█'
def thin(sky,n=8):
    """a pass's places (one each 10 s) -> as rollcall.track() has them"""
    return ';'.join('%d %d'%tuple(sky[round(i*(len(sky)-1)/(n-1))]) for i in range(n)) if len(sky)>=n else ''
def f_sats():
    rows=[]; lines=[]
    for p in logs()[:-200:-1]:
        try: r=json.load(open(p))
        except ValueError: continue
        s=dt.datetime.fromisoformat(r['start']); v='HEARD' if r.get('heard') else 'maybe' if r.get('maybe') else 'not run' if r.get('heard') is None else 'no'; k=r.get('at'); sky=r.get('sky') or []; w=sky[min(len(sky)-1,k//10)] if k and sky else ['','']
        rows.append([f'{s:%d/%m %H:%M}',r['sat'],r.get('top'),v,r.get('db'),r.get('control'),r.get('secs'),r.get('hz'),w[0],w[1],r.get('seconds'),'yes' if r.get('cut_short') else '',thin(sky)])
        e=r.get('each10s') or []; lines.append(f"{s:%d/%m %H:%M} {r['sat']:<13} |{''.join(BARS[max(0,min(8,int(x*3)))] for x in e)}| {v}")
    n=sum(r[3]=='HEARD' for r in rows); nx=[f'Next: {w} at {a:%H:%M} UTC. ' for a,_,w in claims() if a>now()][:1]
    return dict(key='sats',title='Satellites',about=f"{n} heard in {len(rows)} passes. {''.join(nx)}dB: over the noise, in step with the satellite's own Doppler; control: the same measured out of step (heard = clearly more). The strips: strength every 10 s of each pass, rise to set.",
        columns=['UTC','satellite','top deg','heard','dB','control','for s','Hz off','at deg up','bearing','listened s','cut','track'],rows=rows,lines=lines)
PLAN=[0,[],False]; CALLING=lambda:os.path.isdir(RUN+'/sleepradio-rollcall')              # (the folder is there while its service runs)
def recordings():
    """when the space station's recorder is set to start"""
    out=[]
    for x in re.findall(r'next_elapse=\w+ (\d+-\d+-\d+ \d+:\d+:\d+)',sh('env','TZ=UTC','systemctl','show','sleepradio-iss.timer','-p','TimersCalendar')): out.append(dt.datetime.fromisoformat(x))
    return out
def work_out():
    """the next day's passes, once an hour, in a thread of its own (a Pi 2 takes a minute, and the radios wait 6 s)"""
    try:
        had={(q[3],q[0]):q[5] for q in PLAN[1]}; t=now(); ends=rollcall.ends() if CALLING() else t
        PLAN[1]=[(*q[:5],had.get((q[3],q[0]),q[5]) if q[0]<=t else q[5]) for q in rollcall.everyone(ends)]      # (one going on now: as it was planned)
    except Exception as e: print(f'passes: {type(e).__name__}: {e}',flush=True)
    finally: PLAN[2]=False; CACHE['t']=0; WAKE.set()             # (told at once, not at the next asking but one)
def plan_passes():
    if not PLAN[2] and time.time()-PLAN[0]>3600: PLAN[0]=time.time(); PLAN[2]=True; threading.Thread(target=work_out,daemon=True).start()
def f_next():
    t=now(); rec=recordings() if PLAN[1] else []; rows=[]
    for a,b,top,name,path,mine in PLAN[1]:
        if b<t: continue
        taped=name=='ISS' and any(a-dt.timedelta(minutes=30)<=x<=a for x in rec)
        rows.append([f'{a:%d/%m %H:%M:%S}',f'{b:%H:%M:%S}',name,top,'recorded' if taped else 'yes' if mine and CALLING() else 'no',path])
    return dict(key='next',title='Next passes',about='Every good satellite pass in the next day, and whether it will be listened to (worked out once an hour).'+('' if CALLING() else ' The roll-call is not running.')+' Track: degrees up and bearing, evenly in time.',
        columns=['starts UTC','ends','satellite','top deg','listening','track'],rows=rows)
def f_heard():
    """the FT4 and FT8 messages taken from the passes, newest first"""
    rows=[]
    for p in sorted(glob.glob(folder('rollcall')+'/*.messages.txt'),reverse=True)[:60]:
        try:
            with open(p) as f: ms=json.load(f)['messages']
            with open(p[:-13]+'.json') as f: sat=json.load(f)['sat']
        except (OSError,ValueError,KeyError): continue
        rows+=[[m['at'],sat,m['mode'],m['mhz'],m['text']] for m in sorted(ms,key=lambda m:m['at'],reverse=True)]
    return dict(key='heard',title='Satellite messages',about='FT4 and FT8 messages heard through the amateur satellites (UTC).',columns=['UTC','satellite','mode','MHz','message'],rows=rows[:200])
def f_ships():
    with LOCK: S=[(k,dict(v)) for k,v in SHIPS.items()]; raw=RAW[:]
    rows=[]
    for k,s in S:
        d=far(s['lat'],s['lon']) if 'lat' in s and 'lon' in s else (None,None); r=lambda x,n=1:None if x is None else round(x,n)
        rows.append([s.get('name'),k,s.get('type'),r(d[0]),r(d[1],0),r(s.get('kn')),r(s.get('course'),0),s.get('status'),s.get('to'),s.get('len') or None,s.get('call'),s.get('draught') or None,r(s.get('lat'),4),r(s.get('lon'),4),s['n'],r(s['best'],0),round((time.time()-s['t'])/60),','.join(map(str,sorted(x for x in s['kinds'] if x)))])
    rows.sort(key=lambda r:(r[16]>30,r[3] is None,r[3] or 0))
    return dict(key='ships',title='Ships',about=f'{len(rows)} ships and stations, nearest first (those not heard for half an hour, last). Listening 2 minutes in every 10, when nobody else wants the dongle.',
        columns=['name','MMSI','type','nm','bearing','kn','course','status','to','length m','callsign','draught','lat','lon','messages','best dB','min ago','kinds'],rows=rows,lines=AIS[:40]+(['--- as received'] if raw else [])+raw)
def f_calls():
    rows=[]
    try:
        for l in open(folder('dsc')+'/calls.jsonl'):
            c=json.loads(l); nm=lambda x:(SHIPS.get(int(x)) or {}).get('name') if x and x.isdigit() else None
            rows.append([c['t'][5:19].replace('T',' '),c.get('format'),str(c.get('cat')),c.get('frm'),nm(c.get('frm')),c.get('to'),nm(c.get('to')),' '.join(map(str,c.get('what',[]))),c.get('channel'),c.get('end'),c.get('q'),' '.join(map(str,c['raw']))])
    except OSError: pass
    o=[l for l in sh('journalctl','-u','sleepradio-dsc','-g',NOISE,'-o','cat','-n','120','--no-pager').splitlines() if not l.startswith('CALL')]
    return dict(key='calls',title='Ship calls',about=f'{len(rows)} calls on marine channel 70 (DSC, 156.525 MHz). For interest only: never to be relied on for safety.',
        columns=['UTC','kind','category','from','name','to','name','what','channel','ends','quality','symbols'],rows=rows[::-1],lines=o+['clip: '+os.path.basename(x) for x in sorted(glob.glob(folder('dsc')+'/clips/*'),reverse=True)])
def f_iss():
    rows=[[os.path.basename(p)[4:-5]]+[json.load(open(p)).get(k) for k in ('seconds',)]+[len(json.load(open(p)).get('signal_at_s',[]))/2] for p in sorted(glob.glob(folder('iss')+'/iss-2*.json'))]
    return dict(key='iss',title='Space station',about='437.800 MHz voice repeater: passes recorded (sleepradio-iss.timer says when).',columns=['recording','seconds','signal for s'],rows=rows,
        lines=sh('systemctl','list-timers','sleepradio-iss.timer','--no-pager').splitlines()[:2]+sh('journalctl','-u','sleepradio-iss','-o','short','-n','30','--no-pager').splitlines()[::-1])
def f_dongle():
    rows=[]; W=[('background',ask('/status')),('VHF receiver',ask('/status','receiver'))]+([('HF receiver',ask('/status','second_receiver'))] if S['second_receiver'] else [])
    for n,d in W: rows+=[[n,k,v if isinstance(v,(int,float)) and not isinstance(v,bool) else json.dumps(v)[:58]] for k,v in d.items() if k!='bands']
    sysl=[sh('uptime').strip(),sh('vcgencmd','measure_temp').strip(),sh('vcgencmd','get_throttled').strip(),*sh('free','-m').splitlines()[:2],*sh('df','-h','/').splitlines(),'',*sh('ps','-eo','pcpu,pmem,etime,args','--sort=-pcpu').splitlines()[:12]]
    return dict(key='dongle',title='Receiver',about='What each dongle is doing now, and how the Pi is.',columns=['which','what','value'],rows=rows,lines=sysl)
def static(): 
    try: return json.load(open(folder('dev')+'/extra.json'))
    except (OSError,ValueError): return []
WAKE=threading.Event(); CACHE={'t':0,'d':None}; ASKED=[0]; BL=threading.Lock()
def build():
    with BL:
        if CACHE['d'] and time.time()-CACHE['t']<15: return
        F=[]
        for f in (f_time,f_log,f_sats,f_next,f_heard,f_ships,f_calls,f_iss,f_dongle):
            try: F.append(f())
            except Exception as e: F.append(dict(key=f.__name__[2:],title=f.__name__[2:],about=f'This one went wrong: {type(e).__name__}: {e}'))
        CACHE.update(d=json.dumps({'feeds':F[:8]+static()+F[8:]},ensure_ascii=False).encode(),t=time.time())
class Web(BaseHTTPRequestHandler):
    def do_GET(s):
        ASKED[0]=time.time()
        if not CACHE['d']: build()                               # (what there is, at once: a radio only waits 6 s; the thread below freshens it)
        WAKE.set()
        s.send_response(200); s.send_header('Content-Type','application/json; charset=utf-8'); s.send_header('Content-Length',str(len(CACHE['d']))); s.end_headers(); s.wfile.write(CACHE['d'])
    def log_message(s,*a): pass
def keep_memory():
    """what is only in memory, put away (the service is stopping)"""
    with LOCK: m=dict(t=time.time(),ships={k:dict(v,kinds=sorted(x for x in v['kinds'] if x)) for k,v in SHIPS.items()},ais=AIS[:],raw=RAW[:],turns=TURNS[:])
    p=folder('dev')+'/memory.json'
    with open(p+'.new','w') as f: json.dump(m,f)
    os.replace(p+'.new',p)
def remember():
    try:
        with open(folder('dev')+'/memory.json') as f: m=json.load(f)
        if time.time()-m['t']<DAY: SHIPS.update({int(k):dict(v,kinds=set(v['kinds'])) for k,v in m['ships'].items()}); AIS.extend(m['ais']); RAW.extend(m['raw']); TURNS.extend(m['turns'])
    except (OSError,ValueError,KeyError): pass
def main():
    p=argparse.ArgumentParser(); p.add_argument('--port',type=int,default=8077); p.add_argument('--no-ships',action='store_true'); a=p.parse_args()
    remember(); signal.signal(signal.SIGTERM,lambda *_:sys.exit(0))
    if S['ships'] and not a.no_ships:
        if os.path.exists(CATCHER): threading.Thread(target=ships,daemon=True).start()
        else: AIS.insert(0,'no AIS-catcher here (install.sh builds it): no ships')
    def keep():
        while True:
            WAKE.wait(); WAKE.clear()                            # (only when a radio asks)
            plan_passes(); build(); time.sleep(5)
    build(); web=ThreadingHTTPServer(('',a.port),Web); web.daemon_threads=True; threading.Thread(target=keep,daemon=True).start(); print('serving on',a.port,flush=True)
    try: web.serve_forever()
    finally: keep_memory()
if __name__=='__main__': main()
