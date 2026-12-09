"""Bounded in-process WSGI watchdog; no request content or local variables.

Wrap the application once, then call start() explicitly. report() is read-only.
The watchdog emits a sanitized snapshot only when a request exceeds eight
seconds and at most once per minute. It does not cancel or retry application
work, change timeouts, call providers, or grant any HTTP access.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import math
import re
import sys
import threading
import time


MAX_ACTIVE = 6
MAX_FRAMES = 12
MAX_EVENT_BYTES = 32768
DEFAULT_PATHS = frozenset({
    '/', '/healthz', '/login', '/logout', '/register', '/terms', '/privacy',
    '/dashboard', '/analysis', '/position', '/trade', '/guide', '/reports',
    '/settings', '/admin', '/intelligence', '/recommendations', '/model-research',
    '/research', '/backtests', '/account-history',
    '/api/me', '/api/signals', '/api/candles', '/api/candles/history', '/api/live-price',
    '/api/intelligence', '/api/recommendations', '/api/history', '/api/history/detail',
    '/api/account/settings', '/api/account/password', '/api/account/watchlist',
    '/api/account/risk-policy', '/api/account/risk-check', '/api/trades/open',
    '/api/trades/close', '/api/trade-memory', '/api/execution-snapshot',
    '/api/evidence', '/api/scenario-research', '/api/trade-research',
    '/api/prospective-evaluation', '/api/backtests', '/api/exit-comparison',
    '/api/exit-comparison/backtest', '/api/agents/status', '/api/agents/analyze',
    '/api/agents/settings', '/api/ai/model-review', '/api/ai/independent-review',
    '/api/public/membership', '/api/register/start', '/api/register/verify-email',
    '/api/register/confirm-payment', '/api/notifications/signal', '/api/webhook/tradingview',
    '/api/admin/launch-readiness', '/api/admin/workers', '/api/admin/users',
    '/api/admin/membership', '/api/admin/membership-report', '/api/admin/smtp',
    '/api/admin/market-data', '/api/admin/oanda', '/api/admin/deepseek-key',
    '/api/admin/ai-models', '/api/admin/ai-test', '/api/admin/external-ai-policy',
    '/api/admin/execution-profile', '/api/admin/telegram', '/api/admin/webhook-secret',
})


@dataclass
class _Request:
    identifier: int
    thread_id: int
    started: float
    path: str
    tracked: bool
    finished: bool = False


def _metadata_name(value):
    return re.sub(r'[^A-Za-z0-9_.<>-]', '?', str(value))[:80]


def _stack_metadata(frame, limit):
    """Use code metadata only: no traceback formatter, source lines or f_locals."""
    rows=[]
    try:
        while frame is not None and len(rows)<limit:
            code=frame.f_code
            rows.append({'file':_metadata_name(code.co_filename.replace('\\','/').rsplit('/',1)[-1]),
                         'function':_metadata_name(code.co_name),'line':int(frame.f_lineno)})
            frame=frame.f_back
        return rows
    finally:
        del frame


class _Response:
    def __init__(self, owner, request, source):
        self.owner,self.request,self.source=owner,request,source
        self.iterator=iter(source)
        self.closed=False

    def __iter__(self):return self

    def __next__(self):
        if self.closed:raise StopIteration
        self.owner._iteration_thread(self.request)
        try:return next(self.iterator)
        except StopIteration:
            self.owner._finish(self.request,'complete')
            raise
        except BaseException:
            self.owner._finish(self.request,'iteration_error')
            raise

    def close(self):
        if self.closed:return
        self.closed=True
        try:
            close=getattr(self.source,'close',None) or getattr(self.iterator,'close',None)
            if close is not None:close()
        finally:
            self.owner._finish(self.request,'closed')
            self.source=self.iterator=None


class RequestDiagnostics:
    def __init__(self, application, *, clock=time.monotonic, emit=None,
                 current_frames=sys._current_frames, slow_after=8., log_interval=60.,
                 poll_interval=1., max_active=MAX_ACTIVE, max_frames=MAX_FRAMES,
                 allowed_paths=DEFAULT_PATHS):
        if (type(max_active)is not int or not 1<=max_active<=MAX_ACTIVE
                or type(max_frames)is not int or not 1<=max_frames<=MAX_FRAMES):
            raise ValueError('diagnostic_bounds_invalid')
        values=(slow_after,log_interval,poll_interval)
        if any(type(v)not in(int,float)or not math.isfinite(v)for v in values):
            raise ValueError('diagnostic_timing_invalid')
        if slow_after<.1 or log_interval<60 or not .1<=poll_interval<=60:
            raise ValueError('diagnostic_timing_invalid')
        paths=frozenset(allowed_paths)
        if (len(paths)>256 or any(not isinstance(p,str)or len(p)>160
                or not re.fullmatch(r'/[A-Za-z0-9_./-]*',p)for p in paths)):
            raise ValueError('diagnostic_paths_invalid')
        self.application,self.clock,self.emit=application,clock,emit or self._stderr
        self.current_frames=current_frames
        self.slow_after,self.log_interval,self.poll_interval=map(float,values)
        self.max_active,self.max_frames,self.allowed_paths=max_active,max_frames,paths
        self._lock=threading.Lock()
        self._active={}
        self._sequence=self._active_count=self._overflow=self._logger_errors=0
        self._finished={name:0 for name in ('complete','closed','application_error','iteration_error','iterable_error')}
        self._last_emit=None
        self._stop=threading.Event()
        self._thread=None

    @staticmethod
    def _stderr(value):
        print('request_watchdog '+json.dumps(value,sort_keys=True,separators=(',',':')),file=sys.stderr,flush=True)

    def _path(self,environ):
        path=environ.get('PATH_INFO','')
        if not isinstance(path,str):return '/[other]'
        if path in self.allowed_paths:return path
        if path.startswith('/static/'):return '/static/[asset]'
        return '/[other]'

    def _begin(self,environ):
        now=float(self.clock())
        path=self._path(environ)
        with self._lock:
            self._sequence+=1;self._active_count+=1
            tracked=len(self._active)<self.max_active
            request=_Request(self._sequence,threading.get_ident(),now,path,tracked)
            if tracked:self._active[request.identifier]=request
            else:self._overflow+=1
            return request

    def _iteration_thread(self,request):
        identifier=threading.get_ident()
        if identifier!=request.thread_id:
            with self._lock:request.thread_id=identifier

    def _finish(self,request,outcome):
        with self._lock:
            if request.finished:return
            request.finished=True;self._active_count-=1
            self._active.pop(request.identifier,None)
            self._finished[outcome]+=1

    def __call__(self,environ,start_response):
        request=self._begin(environ)
        try:source=self.application(environ,start_response)
        except BaseException:
            self._finish(request,'application_error');raise
        try:return _Response(self,request,source)
        except BaseException:
            self._finish(request,'iterable_error');raise

    def report(self, *, include_stacks=False):
        now=float(self.clock())
        with self._lock:
            active=[{'request_id':r.identifier,'path':r.path,'thread_id':r.thread_id,
                     'age_seconds':round(max(0.,now-r.started),3)}
                    for r in sorted(self._active.values(),key=lambda r:r.started)]
            value={'revision':'bounded_request_watchdog_v59','active_count':self._active_count,
                   'tracked_count':len(active),'tracking_capacity':self.max_active,
                   'overflow_observations':self._overflow,'slow_after_seconds':self.slow_after,
                   'completed':dict(self._finished),'logger_errors':self._logger_errors,
                   'watchdog_running':bool(self._thread and self._thread.is_alive()),'requests':active}
        if include_stacks:
            try:
                frames=self.current_frames()
                try:
                    for row in active:
                        if row['age_seconds']>=self.slow_after:
                            row['stack']=_stack_metadata(frames.get(row['thread_id']),self.max_frames)
                finally:del frames
            except Exception:
                value['stack_capture_unavailable']=True
        return value

    def inspect_slow(self):
        """One bounded watchdog tick; callable for tests or trusted diagnostics."""
        now=float(self.clock())
        with self._lock:
            slow=any(now-r.started>=self.slow_after for r in self._active.values())
            if not slow or (self._last_emit is not None and now-self._last_emit<self.log_interval):return False
            self._last_emit=now
        value=self.report(include_stacks=True)
        if not any(r['age_seconds']>=self.slow_after for r in value['requests']):return False
        value['event']='slow_wsgi_requests'
        try:
            # Metadata bounds make the event small; never fall back to dumping
            # an object or exception if an unexpected size/encoding occurs.
            if len(json.dumps(value,separators=(',',':')).encode())>MAX_EVENT_BYTES:
                raise ValueError('diagnostic_event_too_large')
            self.emit(value)
        except Exception:
            with self._lock:self._logger_errors+=1
        return True

    def _watch(self):
        while not self._stop.wait(self.poll_interval):
            try:self.inspect_slow()
            except Exception:
                with self._lock:self._logger_errors+=1

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():return self
            self._stop.clear()
            self._thread=threading.Thread(target=self._watch,name='arash-request-watchdog',daemon=True)
            self._thread.start()
        return self

    def stop(self,timeout=1.):
        self._stop.set()
        thread=self._thread
        if thread and thread is not threading.current_thread():thread.join(timeout=max(0.,min(float(timeout),2.)))
