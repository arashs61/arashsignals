"""Official FOMC meeting dates, receipt-timed and append-only; no invented release hour."""
import calendar
from contextlib import closing
from datetime import date,datetime,timezone
from html.parser import HTMLParser
import hashlib
import json
import math
from pathlib import Path
import re
import sqlite3
import time
import threading
from urllib.request import Request,build_opener,HTTPRedirectHandler
from urllib.error import HTTPError
from zoneinfo import ZoneInfo

URL='https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm'
REVISION='official_fomc_dates_shadow_v43'
MAX_BYTES=600000
VOID={'area','base','br','col','embed','hr','img','input','link','meta','param','source','track','wbr'}

def _time(value):
    if isinstance(value,bool) or not math.isfinite(float(value)) or float(value)<=0:raise ValueError('invalid_calendar_time')
    return float(value)


class CalendarParser(HTMLParser):
    def __init__(self):super().__init__();self.year=None;self.month=None;self.kind=None;self.depth=0;self.buffer=[];self.events=[]
    def handle_starttag(self,tag,attrs):
        attrs=dict(attrs);classes=attrs.get('class','').split()
        if tag in VOID:return
        if self.kind:self.depth+=1;return
        kind='year' if tag=='h4' else 'month' if 'fomc-meeting__month' in classes else 'days' if 'fomc-meeting__date' in classes else None
        if kind:self.kind=kind;self.depth=1;self.buffer=[]
    def handle_endtag(self,tag):
        if tag in VOID:return
        if not self.kind:return
        self.depth-=1
        if self.depth:return
        text=' '.join(''.join(self.buffer).split());kind=self.kind;self.kind=None
        if kind=='year':
            match=re.fullmatch(r'(20\d{2}) FOMC Meetings',text)
            self.year=int(match[1]) if match else None;self.month=None
        elif kind=='month':self.month=text
        elif kind=='days' and self.year and self.month:
            match=re.fullmatch(r'(\d{1,2})(?:\s*[-–]\s*(\d{1,2}))?\*?',text)
            months={name:i for i,name in enumerate(calendar.month_name) if i}
            if not match or self.month not in months:return
            try:
                start=date(self.year,months[self.month],int(match[1]));end=date(self.year,months[self.month],int(match[2] or match[1]))
                if not start<=end:return
            except ValueError:return
            identity=hashlib.sha256((URL+start.isoformat()+end.isoformat()).encode()).hexdigest()
            self.events.append({'id':identity,'event':'FOMC meeting','start_date':start.isoformat(),'end_date':end.isoformat(),
              'timezone':'America/New_York','release_time':None,'timing_precision':'meeting_dates_only','source_url':URL})
    def handle_data(self,data):
        if self.kind:self.buffer.append(data)
    def handle_startendtag(self,tag,attrs):
        if tag not in VOID:self.handle_starttag(tag,attrs);self.handle_endtag(tag)


def parse_calendar(document):
    if not isinstance(document,str) or len(document.encode())>MAX_BYTES:raise ValueError('calendar_document_invalid')
    parser=CalendarParser();parser.feed(document)
    events={e['id']:e for e in parser.events}
    if not events:raise ValueError('calendar_schema_unrecognized')
    return sorted(events.values(),key=lambda e:e['start_date'])


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):raise HTTPError(req.full_url,code,'redirect_refused',headers,fp)


def fetch_official():
    with build_opener(NoRedirect()).open(Request(URL,headers={'User-Agent':'ArashAI/43-calendar'}),timeout=5) as response:
        raw=response.read(MAX_BYTES+1)
    if len(raw)>MAX_BYTES:raise ValueError('calendar_document_too_large')
    return raw.decode('utf-8')


class EventCalendar:
    def __init__(self,path,*,clock=time.time,fetcher=fetch_official):self.path=Path(path);self.clock=clock;self.fetcher=fetcher;self.thread=None;self.lock=threading.Lock()
    def start(self,stop,*,on_tick=None):
        with self.lock:
            if self.thread and self.thread.is_alive():return self.thread
            def worker():
                while not stop.is_set():
                    try:self.refresh_once()
                    except (OSError,sqlite3.Error,ValueError):pass
                    if on_tick:
                        try:on_tick()
                        except (OSError,sqlite3.Error,ValueError,TypeError,KeyError):pass
                    stop.wait(300)
            self.thread=threading.Thread(target=worker,name='official-fomc-calendar',daemon=True)
            self.thread.start();return self.thread
    def refresh_once(self):
        now=_time(self.clock());self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path,timeout=10)) as c,c:
            c.execute('CREATE TABLE IF NOT EXISTS calendar_receipts(id INTEGER PRIMARY KEY,requested_at REAL NOT NULL,received_at REAL NOT NULL,state TEXT NOT NULL,document_digest TEXT,events_json TEXT,error TEXT)')
            c.execute('BEGIN IMMEDIATE')
            last=c.execute('SELECT max(requested_at) FROM calendar_receipts').fetchone()[0]
            count=c.execute('SELECT count(*) FROM calendar_receipts WHERE requested_at>=?',(int(now//86400)*86400,)).fetchone()[0]
            if last is not None and now-last<21600 or count>=4:return {'state':'scheduled','http_requests':0}
            ident=c.execute("INSERT INTO calendar_receipts(requested_at,received_at,state) VALUES(?,?,'pending')",(now,now)).lastrowid
        try:
            body=self.fetcher();events=parse_calendar(body)
            digest=hashlib.sha256(body.encode()).hexdigest();state='complete';error=''
        except Exception:events=[];digest=None;state='error';error='official_calendar_unavailable'
        received=_time(self.clock())
        with closing(sqlite3.connect(self.path,timeout=10)) as c,c:
            c.execute('UPDATE calendar_receipts SET received_at=?,state=?,document_digest=?,events_json=?,error=? WHERE id=?',
              (max(now,received),state,digest,json.dumps(events),error,ident))
        return {'state':state,'http_requests':1,'events':len(events),'error':error}
    def context(self,*,as_of,now=None):
        as_of=_time(as_of)
        result={'revision':REVISION,'mode':'shadow','entry_authority':False,'available':False,'reason':'calendar_not_collected',
          'source_url':URL,'coverage':'FOMC_meeting_dates_only','release_hour_known':False,'unknown_is_not_clear':True}
        if not self.path.exists():return result
        with closing(sqlite3.connect('file:'+str(self.path.resolve()).replace('\\','/')+'?mode=ro',uri=True)) as c:
            try:row=c.execute("SELECT received_at,document_digest,events_json FROM calendar_receipts WHERE state='complete' AND received_at<=? ORDER BY received_at DESC,id DESC LIMIT 1",(float(as_of),)).fetchone()
            except sqlite3.OperationalError:return result
        if not row:return result
        if float(as_of)-row[0]>7*86400:result['reason']='calendar_stale';return result
        today=datetime.fromtimestamp(float(as_of),timezone.utc).astimezone(ZoneInfo('America/New_York')).date().isoformat()
        events=[e for e in json.loads(row[2]) if e['end_date']>=today][:4]
        if not events:result['reason']='calendar_future_coverage_unavailable';return result
        result.update(available=True,reason='official_dates_received_before_decision',received_at=row[0],document_digest=row[1],
          events=events,meeting_day=any(e['start_date']<=today<=e['end_date'] for e in events),market_date=today)
        return result
