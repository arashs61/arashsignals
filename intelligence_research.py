"""Read-only research view, scoped to the exact current market and source.

The bundled price-only experiments are historical exploration, never a current
forecast. Prospective gate and context measurements use existing frozen plans.
"""
from functools import lru_cache
import hashlib
import json
from pathlib import Path
import sqlite3
from gate_impact import report as gate_report

@lru_cache(maxsize=1)
def historical():
    path=Path(__file__).resolve().parent/'research_evidence'/'ready43.json'
    try:
        if path.stat().st_size>400000:raise ValueError()
        value=json.loads(path.read_text(encoding='utf-8'));digest=value.pop('digest')
        if hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()!=digest:raise ValueError()
        return value
    except (OSError,ValueError,KeyError,TypeError):return {}

@lru_cache(maxsize=1)
def lifecycle_history():
    """A bundled historical experiment is only valid for its recorded code."""
    root=Path(__file__).resolve().parent
    try:
        path=root/'research_evidence'/'ready50.json'
        if path.stat().st_size>400000:raise ValueError()
        value=json.loads(path.read_text(encoding='utf-8'));digest=value.pop('digest')
        if hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()!=digest:raise ValueError()
        members=value['source_sha256']
        required={'signal_engine.py','decision_policy.py','trade_research.py','trade_entry_model.py',
            'trade_outcome_model.py','holding_policy.py','lifecycle_backtest.py','trade_tracker.py',
            'stop_policy.py','target_horizon.py','timeframes.py','requirements.txt'}
        if set(members)!=required:raise ValueError()
        if any(hashlib.sha256((root/name).read_bytes()).hexdigest()!=members[name] for name in required):raise ValueError()
        return value.get('experiments',[])
    except (OSError,ValueError,KeyError,TypeError):return []

@lru_cache(maxsize=1)
def entry_path_history():
    root=Path(__file__).resolve().parent
    try:
        path=root/'research_evidence'/'ready51.json'
        if path.stat().st_size>400000:raise ValueError()
        value=json.loads(path.read_text(encoding='utf-8'));digest=value.pop('digest')
        if hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()!=digest:raise ValueError()
        required={'entry_model_comparison.py','entry_research_data.py','entry_path_model.py','entry_execution_quality.py','trade_entry_model.py',
            'trade_outcome_model.py','target_path_model.py','trade_research.py','trade_tracker.py','lifecycle_backtest.py','timeframes.py'}
        if set(value['source_sha256'])!=required:raise ValueError()
        if any(hashlib.sha256((root/name).read_bytes()).hexdigest()!=value['source_sha256'][name] for name in required):raise ValueError()
        return value['experiments']
    except (OSError,ValueError,KeyError,TypeError):return []

@lru_cache(maxsize=16)
def entry_path_report(service,run_id,report_digest):
    report=service.report(run_id) or {}
    comparison=report.get('entry_path_comparison')
    if not comparison:return None
    from entry_model_comparison import compact_comparison
    return {**compact_comparison(comparison),'created_at':report.get('created_at')}

def latest_entry_path(service,context,cost):
    if not service or not callable(getattr(service,'connection',None)):return None
    with service.connection() as con:
        rows=con.execute('SELECT id,context,round_trip_cost_bps,report_digest FROM research_runs ORDER BY created_at DESC,id DESC LIMIT 100').fetchall()
    for row in rows:
        if json.loads(row['context'])!=context or row['round_trip_cost_bps']!=cost:continue
        return entry_path_report(service,row['id'],row['report_digest'])
    return None

@lru_cache(maxsize=16)
def outcome_report(service,run_id,report_digest):
    # The durable digest is part of the cache key; report() still verifies the
    # artifact on first read. Never enumerate or hash candle archives here.
    report=service.report(run_id) or {}
    return {'comparison':report.get('outcome_challenger'),'created_at':report.get('created_at')}

def latest_outcome(service,symbol,frame,provider,source_id):
    if not service or not callable(getattr(service,'connection',None)):return None
    with service.connection() as con:
        rows=con.execute('SELECT id,context,report_digest FROM research_runs ORDER BY created_at DESC,id DESC LIMIT 100').fetchall()
    for row in rows:
        ctx=json.loads(row['context'])
        if (ctx.get('symbol'),ctx.get('timeframe'),ctx.get('provider'),ctx.get('source_id'))!=(symbol,frame,provider,source_id):continue
        value=outcome_report(service,row['id'],row['report_digest'])
        if value['comparison']:return {**value['comparison'],'historical_exploration':True,'current_prediction':False,'created_at':value['created_at']}
        return None
    return None

def view(core,status,symbol,frame,now):
    result={'revision':'intelligence_research_v43','symbol':symbol,'timeframe':frame,'entry_authority':False,
      'automatic_promotion':False,'additional_ai_requests':0,'profitability_verified':False,
      'direction':{'available':False,'reason':'no_matching_experiment'},'outcome':{'available':False,'reason':'no_matching_experiment'},
      'calendar':{'available':False,'reason':'calendar_not_collected'},'gate_impact':{'available':False},
      'lifecycle':{'available':False,'reason':'no_matching_lifecycle_experiment'},
      'entry_path_comparison':{'available':False,'reason':'no_matching_entry_path_experiment'},
      'news_semantics':(status.get('news') or {}).get('semantic_shadow') or {'available':False}}
    source=status.get('source_id');label=status.get('provider') or ''
    canonical=getattr(core,'provider_key',None)
    provider=canonical(label) if callable(canonical) else str(label).upper()
    for key in ('direction','outcome'):
        for item in historical().get(key,[]):
            ctx=item.get('context') or {}
            if (ctx.get('symbol'),ctx.get('timeframe'),ctx.get('provider'),ctx.get('source_id'))==(symbol,frame,provider,source):
                result[key]={**item,'historical_exploration':True,'current_prediction':False}
    try:
        configured=core.configured_engine_cost_bps()
        for item in lifecycle_history():
            ctx=item.get('context') or {}
            if ((ctx.get('symbol'),ctx.get('timeframe'),ctx.get('provider'),ctx.get('source_id'))
                    ==(symbol,frame,provider,source) and item.get('round_trip_cost_bps')==configured):
                result['lifecycle']={**item,'historical_exploration':True,'current_prediction':False}
    except (AttributeError,ValueError,TypeError):pass
    try:
        configured=core.configured_engine_cost_bps()
        for item in entry_path_history():
            ctx=item.get('context') or {}
            if ((ctx.get('symbol'),ctx.get('timeframe'),ctx.get('provider'),ctx.get('source_id'))
                    ==(symbol,frame,provider,source) and item.get('round_trip_cost_bps')==configured):
                result['entry_path_comparison']={**item,'historical_exploration':True,'current_prediction':False}
        cohort={'symbol':symbol,'timeframe':frame,'provider':provider,'source_id':source,
                'policy_id':(status.get('policy') or {}).get('policy_id')}
        latest=latest_entry_path(getattr(core,'TRADE_MODELS',None),cohort,configured)
        if latest:result['entry_path_comparison']={**latest,'historical_exploration':True,'current_prediction':False}
    except (AttributeError,ValueError,TypeError,OSError,sqlite3.Error):pass
    # Newly completed automatic research reports supersede only the outcome
    # experiment for this exact context. Reading never queues a training job.
    try:
        service=getattr(core,'TRADE_MODELS',None)
        latest=latest_outcome(service,symbol,frame,provider,source)
        if latest:result['outcome']=latest
    except (ValueError,TypeError,OSError,sqlite3.Error):pass
    try:
        calendar=getattr(core,'official_event_calendar',None)
        if calendar:result['calendar']=calendar().context(as_of=now)
    except (ValueError,TypeError,OSError,sqlite3.Error):pass
    try:
        if callable(getattr(core,'db',None)):result['gate_impact']=gate_report(core.db,symbol,frame,source_id=source or '',provider=provider)
    except (ValueError,TypeError,KeyError,OSError,sqlite3.Error):result['gate_impact']={'available':False,'reason':'gate_report_unavailable'}
    return result
