"""Bounded diagnostic escalation of a saved independent disagreement; no entry."""
import copy
import hashlib
import math
import threading
import time

_SLOT=threading.BoundedSemaphore(1)


def init_tables(con):
    con.execute('''CREATE TABLE IF NOT EXISTS independent_conflict_reviews(
      review_id TEXT PRIMARY KEY,actor_hash TEXT NOT NULL,symbol TEXT NOT NULL,timeframe TEXT NOT NULL,
      state TEXT NOT NULL,reason TEXT NOT NULL,run_id TEXT NOT NULL DEFAULT '',
      created_at REAL NOT NULL,updated_at REAL NOT NULL,reused_cached INTEGER NOT NULL DEFAULT 0)''')


def important(receipt):
    """Rank a research disagreement, never decide whether a user should trade."""
    opinion=receipt.get('ai_opinion') or {};status=receipt.get('server_status') or {}
    direction=opinion.get('direction');confidence=opinion.get('confidence')
    if direction not in {'LONG','SHORT'} or type(confidence) not in (int,float) or not math.isfinite(confidence) or confidence<65:
        return False
    candidate=status.get('candidate') or {};ml=status.get('ml') or {}
    def opposite(value):return value in {'LONG','SHORT'} and value!=direction
    score=candidate.get('score');strength=ml.get('confidence')
    candidate_conflict=(opposite(candidate.get('side')) and type(score) in (int,float) and math.isfinite(score) and score>=55)
    model_conflict=(opposite(ml.get('signal')) and type(strength) in (int,float) and math.isfinite(strength) and strength>=0.46)
    return bool(candidate_conflict or model_conflict)


def _save(core,review_id,state,reason,run_id='',reused=False):
    with core.db() as con:
        con.execute('UPDATE independent_conflict_reviews SET state=?,reason=?,run_id=?,updated_at=?,reused_cached=? WHERE review_id=?',
                    (state,str(reason)[:120],str(run_id)[:128],time.time(),int(reused),review_id))


def current(core,receipt):
    """Validate the durable source snapshot, without changing lab.contexts."""
    try:
        from model_review_api import ModelReviewApplication
        engine=receipt['server_status'];symbol=receipt['symbol'];frame=receipt['timeframe'];actor=receipt['actor']
        lab=getattr(core,'AGENT_LAB',None)
        if lab is None:return False
        fresh=ModelReviewApplication(core,clock=lab.clock).analysis_snapshot(actor,symbol,frame)
        if fresh.get('exact') is not True or fresh.get('sources_consistent') is False:return False
        keys=('input_digest','last_closed_time','source_id','configuration_id','recipe_id')
        if not all(fresh.get(key)==engine.get(key) for key in keys):return False
        if (fresh.get('news') or {}).get('signature')!=(engine.get('news') or {}).get('signature'):return False
        with lab.guard:
            bound=lab.contexts.get((symbol,frame))
            if bound and any(bound.get(k)!=v for k,v in {
                'input_digest':engine.get('input_digest'),'closed_candle_time':engine.get('last_closed_time'),
                'source_id':engine.get('source_id'),'configuration_id':engine.get('configuration_id'),
                'news_signature':(engine.get('news') or {}).get('signature')}.items()):return False
        return bool(lab and lab.enabled() and lab._fresh(fresh,frame)
                    and lab._news_current(symbol,(engine.get('news') or {}).get('signature')))
    except Exception:return False


def schedule(core,receipt):
    if not important(receipt):return {'state':'not_needed','reason':'no_strong_disagreement','entry_authority':False}
    actor=receipt.get('actor');review_id=receipt.get('review_id');symbol=receipt.get('symbol');frame=receipt.get('timeframe')
    if (not isinstance(actor,int) or isinstance(actor,bool) or not isinstance(review_id,str) or len(review_id)>128
            or receipt.get('exact') is not True or receipt.get('sources_consistent') is False):
        return {'state':'blocked','reason':'untrusted_conflict_receipt','entry_authority':False}
    with core.db() as con:
        con.execute('BEGIN IMMEDIATE');init_tables(con)
        cursor=con.execute('INSERT OR IGNORE INTO independent_conflict_reviews(review_id,actor_hash,symbol,timeframe,state,reason,run_id,created_at,updated_at) VALUES(?,?,?,?,?,?,?,?,?)',
            (review_id,hashlib.sha256(str(actor).encode()).hexdigest(),symbol,frame,'queued','independent_disagreement','',time.time(),time.time()))
        added=bool(cursor.rowcount)
    if not added:return status(core,review_id)
    if not _SLOT.acquire(blocking=False):
        _save(core,review_id,'holding','conflict_worker_busy');return status(core,review_id)
    frozen=copy.deepcopy(receipt)
    def worker():
        try:
            lab=getattr(core,'AGENT_LAB',None)
            if lab is None or not lab.enabled():
                _save(core,review_id,'disabled','agent_lab_disabled');return
            engine=frozen['server_status'];bars=frozen.get('bars') or frozen.get('closed_candles') or []
            if not current(core,frozen):
                _save(core,review_id,'stale','analysis_input_changed');return
            previous=lab.runtime.latest(symbol,frame)
            run=lab._request(actor,engine,symbol,frame,bars,mode='conflict',still_current=lambda:current(core,frozen))
            run_id=run.get('id') or run.get('run_id') or ''
            reused=bool(run.get('cached') or (run_id and isinstance(previous,dict) and previous.get('id')==run_id))
            _save(core,review_id,run.get('state','unavailable'),run.get('reason','independent_disagreement'),run_id,reused)
        except Exception:
            _save(core,review_id,'unavailable','conflict_review_unavailable')
        finally:_SLOT.release()
    threading.Thread(target=worker,daemon=True,name='independent-conflict-review').start()
    return {'state':'queued','reason':'independent_disagreement','entry_authority':False}


def status(core,review_id):
    empty={'state':'not_requested','reason':'no_strong_disagreement','entry_authority':False}
    if not review_id:return empty
    with core.db() as con:
        if not con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='independent_conflict_reviews'").fetchone():return empty
        row=con.execute('SELECT state,reason,run_id,created_at,updated_at,reused_cached FROM independent_conflict_reviews WHERE review_id=?',(review_id,)).fetchone()
        if row is None:return empty
        out=dict(row)
        if out['run_id'] and con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='agent_runs'").fetchone():
            run=con.execute('SELECT state,reason,total_llm_calls FROM agent_runs WHERE id=?',(out['run_id'],)).fetchone()
            if run is not None:out.update(state=run['state'],reason=run['reason'],physical_calls=run['total_llm_calls'])
    out['reused_cached']=bool(out['reused_cached'])
    if out['reused_cached']:out['new_physical_calls']=0
    return {**out,'entry_authority':False,'scope':'independent_disagreement_diagnostic'}


def initialize(core):
    from independent_ai_forward import init_tables as forward_tables
    with core.db() as con:
        forward_tables(con);init_tables(con)


def observe(core,receipt):
    """Postpaid effects are independent; none can retry or approve the AI call."""
    result={}
    try:
        from independent_ai_forward import register
        result['forward']=register(core,receipt)
    except Exception:result['forward']={'state':'unavailable','reason':'independent_forward_unavailable'}
    try:result['escalation']=schedule(core,receipt)
    except Exception:result['escalation']={'state':'unavailable','reason':'conflict_review_unavailable'}
    return result


def enrich(core,actor,value):
    """Read-only supplemental metrics; never schedule a call from a GET."""
    out=dict(value);review_id=out.get('id');symbol=out.get('symbol');frame=out.get('timeframe')
    if not symbol or not frame:return out
    try:
        from independent_ai_forward import report
        out['forward']=report(core,symbol,frame,review_id=review_id)
    except Exception:
        out['forward']={'state':'unavailable','reason':'independent_forward_unavailable','entry_authority':False}
    try:out['escalation']=status(core,review_id)
    except Exception:out['escalation']={'state':'unavailable','reason':'conflict_status_unavailable','entry_authority':False}
    return out
