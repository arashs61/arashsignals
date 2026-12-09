"""Independent comparison ledger. Caller owns every SQLite transaction."""
from collections import defaultdict
import hashlib
import json
import math
import time
import uuid

from exit_comparison import (MIN_PAIRS, REVISION, VARIANTS, advance_pair,
                             historical_pair, paired_metrics, validate_plan)
from paper_tracking import PROTOCOL
from timeframes import TIMEFRAME_SECONDS
from trade_archive import source_context, validate_closed_bars
from trade_tracker import TERMINAL_STATES


def _json(value):
    return json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False)


def _hash(value):
    return hashlib.sha256(_json(value).encode()).hexdigest()


def init_tables(con,*,now=None):
    statements=(
        'CREATE TABLE IF NOT EXISTS exit_comparison_meta(revision TEXT PRIMARY KEY,activated_at REAL NOT NULL)',
        '''CREATE TABLE IF NOT EXISTS exit_comparison_runs(
        id TEXT PRIMARY KEY,phase TEXT NOT NULL,signal_id INTEGER NOT NULL,
        symbol TEXT NOT NULL,timeframe TEXT NOT NULL,settled INTEGER NOT NULL DEFAULT 0,
        cohort_id TEXT NOT NULL,context_json TEXT NOT NULL,plan_json TEXT NOT NULL,
        states_json TEXT NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL,
        last_error TEXT NOT NULL DEFAULT '',input_hash TEXT NOT NULL,
        UNIQUE(phase,signal_id,input_hash))''',
        '''CREATE TABLE IF NOT EXISTS exit_comparison_bars(
        run_id TEXT NOT NULL,time INTEGER NOT NULL,payload TEXT NOT NULL,
        PRIMARY KEY(run_id,time))''',
        '''CREATE TABLE IF NOT EXISTS exit_comparison_jobs(
        id TEXT PRIMARY KEY,user_id INTEGER NOT NULL,symbol TEXT NOT NULL,timeframe TEXT NOT NULL,
        state TEXT NOT NULL,created_at REAL NOT NULL,updated_at REAL NOT NULL,
        counts_json TEXT NOT NULL DEFAULT '{}',reason TEXT NOT NULL DEFAULT '')''',
        'CREATE INDEX IF NOT EXISTS idx_exit_comparison_context ON exit_comparison_runs(phase,cohort_id)',
        'CREATE INDEX IF NOT EXISTS idx_exit_comparison_active ON exit_comparison_runs(phase,settled,updated_at)',
        'CREATE INDEX IF NOT EXISTS idx_exit_comparison_market ON exit_comparison_runs(symbol,timeframe,created_at)',
    )
    for sql in statements:con.execute(sql)
    con.execute('INSERT OR IGNORE INTO exit_comparison_meta VALUES(?,?)',
                (REVISION,float(time.time() if now is None else now)))


def _context(signal,source,recipe_id,input_type):
    source=source_context(source)
    if source['symbol']!=signal['source_symbol'] or source['timeframe']!=signal['timeframe']:
        raise ValueError('source_mismatch')
    if not recipe_id or not signal.get('policy_id'):
        raise ValueError('missing_recipe_identity')
    return {**source,'revision':REVISION,'policy_id':signal['policy_id'],
            'signal_source':signal['signal_source'],'model_version':signal['model_version'],
            'recipe_id':recipe_id,'cost_bps':float(signal['round_trip_cost_bps']),
            'input_type':input_type}


def _plan(signal,observed_at,first_eligible_open):
    plan={key:signal[key] for key in ('side','entry','stop','tp1','tp2','tp3','timeframe',
        'signal_time','created_at','expires_at','max_hold_bars','round_trip_cost_bps')}
    plan.update(tracking_protocol=PROTOCOL,tracking_observed_at=float(observed_at),
                first_eligible_open=int(first_eligible_open),source_symbol=signal['source_symbol'])
    validate_plan(plan)
    return plan


def _insert(con,phase,signal,context,plan,states,now,input_hash):
    cohort=_hash({'phase':phase,'context':context})
    identifier=_hash([REVISION,phase,int(signal['id']),input_hash])
    con.execute('''INSERT OR IGNORE INTO exit_comparison_runs
        (id,phase,signal_id,symbol,timeframe,settled,cohort_id,context_json,plan_json,states_json,created_at,updated_at,input_hash)
        VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)''',
        (identifier,phase,int(signal['id']),context['symbol'],context['timeframe'],int(phase=='backtest'),cohort,_json(context),_json(plan),_json(states),now,now,input_hash))
    return identifier


def register(con,signal,*,source,recipe_id,now=None):
    now=float(time.time() if now is None else now)
    if not math.isfinite(now) or now<=0:raise ValueError('invalid_observation_time')
    timing=con.execute('SELECT protocol,observed_at,first_eligible_open FROM signal_tracking_protocols WHERE signal_id=?',
                       (signal['id'],)).fetchone()
    activation=con.execute('SELECT activated_at FROM exit_comparison_meta WHERE revision=?',(REVISION,)).fetchone()
    if not timing or timing[0]!=PROTOCOL or not activation:
        return None
    if not isinstance(timing[1],(int,float)) or not math.isfinite(timing[1]) or timing[1]<=0 or timing[1]>now:
        raise ValueError('invalid_observation_time')
    if timing[1]<activation[0]:return None
    seconds=TIMEFRAME_SECONDS[signal['timeframe']]
    if int(timing[2])!=(int(timing[1])//seconds+1)*seconds:
        raise ValueError('invalid_publication_timing')
    plan=_plan(signal,timing[1],timing[2]);context=_context(signal,source,recipe_id,'closed_ohlc')
    existing=con.execute("SELECT id FROM exit_comparison_runs WHERE phase='forward' AND signal_id=?",(signal['id'],)).fetchone()
    if existing:return existing[0]
    return _insert(con,'forward',signal,context,plan,{},now,_hash({'plan':plan,'context':context}))


def active(con,limit=64):
    rows=con.execute("SELECT * FROM exit_comparison_runs WHERE phase='forward' AND settled=0 ORDER BY updated_at LIMIT ?",(max(1,min(64,int(limit))),)).fetchall()
    result=[]
    for row in rows:
        item=dict(row);states=json.loads(item['states_json'])
        if all((states.get(k) or {}).get('status') in TERMINAL_STATES for k in VARIANTS):continue
        item['plan']=json.loads(item['plan_json']);item['context']=json.loads(item['context_json'])
        result.append(item)
        if len(result)>=limit:break
    return result


def advance(con,run_id,candles,*,now,source,exact_source=True):
    row=con.execute('SELECT * FROM exit_comparison_runs WHERE id=?',(run_id,)).fetchone()
    if not row or row['phase']!='forward':raise ValueError('comparison_not_found')
    plan=json.loads(row['plan_json']);context=json.loads(row['context_json']);states=json.loads(row['states_json'])
    if not exact_source or source_context(source)!=source_context(context):
        con.execute("UPDATE exit_comparison_runs SET last_error='source_unverified',updated_at=? WHERE id=?",(now,run_id))
        return
    seconds=TIMEFRAME_SECONDS[plan['timeframe']]
    closed=[b for b in candles if int(b['time'])+seconds<=now and int(b['time'])>=plan['first_eligible_open']]
    closed=validate_closed_bars(closed,context,now=now)
    unique={}
    for bar in closed:
        if bar['time'] in unique and unique[bar['time']]!=bar:
            raise ValueError('conflicting_candles')
        unique[bar['time']]=bar
    closed=list(unique.values())
    # First observed bars are frozen for BOTH variants. A later feed correction
    # cannot selectively improve a previously settled experimental outcome.
    end=plan['first_eligible_open']+seconds*(plan['max_hold_bars']+4)
    for bar in closed:
        if bar['time']<end:
            con.execute('INSERT OR IGNORE INTO exit_comparison_bars VALUES(?,?,?)',(run_id,bar['time'],_json(bar)))
    frozen=[json.loads(r[0]) for r in con.execute('SELECT payload FROM exit_comparison_bars WHERE run_id=? ORDER BY time',(run_id,))]
    states,_,error=advance_pair(plan,states,frozen,now=now,expected_source=context,actual_source=source,exact_source=True)
    settled=int(all((states.get(k) or {}).get('status') in TERMINAL_STATES for k in VARIANTS))
    con.execute('UPDATE exit_comparison_runs SET states_json=?,last_error=?,updated_at=?,settled=? WHERE id=?',
                (_json(states),error,now,settled,run_id))


def queue_backtest(con,user_id,symbol,timeframe,*,now=None):
    now=float(time.time() if now is None else now)
    existing=con.execute("SELECT id FROM exit_comparison_jobs WHERE symbol=? AND timeframe=? AND state IN ('queued','running') ORDER BY created_at LIMIT 1",(symbol,timeframe)).fetchone()
    if existing:return existing[0]
    if con.execute("SELECT COUNT(*) FROM exit_comparison_jobs WHERE state IN ('queued','running')").fetchone()[0]>=8:
        raise ValueError('comparison_queue_full')
    identifier=uuid.uuid4().hex
    con.execute('INSERT INTO exit_comparison_jobs(id,user_id,symbol,timeframe,state,created_at,updated_at) VALUES(?,?,?,?,?,?,?)',
                (identifier,user_id,symbol,timeframe,'queued',now,now))
    return identifier


def run_backtest(con,job_id,*,now=None):
    """Recalculate qualified recorded exits; no market/LLM fetch and no replayed signals."""
    now=float(time.time() if now is None else now)
    job=con.execute('SELECT * FROM exit_comparison_jobs WHERE id=?',(job_id,)).fetchone()
    if not job or job['state'] not in {'queued','running'}:return
    con.execute("UPDATE exit_comparison_jobs SET state='running',updated_at=? WHERE id=?",(now,job_id))
    rows=con.execute('''SELECT s.*,t.status tracking_status,t.target_stage,t.entry_fill,t.entry_hit_at,
        t.tp1_hit_at,t.tp2_hit_at,t.tp3_hit_at,t.closed_at,t.exit_price,t.gross_r,t.result,
        t.bars_held,t.last_candle_time,t.provider,t.exact_source,t.ambiguous,t.close_reason,
        p.protocol tracking_protocol,p.observed_at,p.first_eligible_open
        FROM signals s JOIN signal_tracking t ON t.signal_id=s.id
        LEFT JOIN signal_tracking_protocols p ON p.signal_id=s.id
        WHERE s.source_symbol=? AND s.timeframe=?
        AND s.signal_source IN ('server_native','server_shadow','tradingview_webhook')
        AND t.status IN ('TARGET_COMPLETE','STOPPED','TIME_EXIT') ORDER BY s.signal_time DESC,s.id DESC LIMIT 2000''',
        (job['symbol'],job['timeframe'])).fetchall()
    eligible=0;excluded=defaultdict(int)
    for row in rows:
        signal=dict(row)
        try:
            signal['policy_snapshot']=json.loads(signal.get('policy_json') or '{}')
            states=historical_pair(signal)
            provider=str(signal.get('data_provider') or '').upper()
            if not provider:raise ValueError('source_binding_unavailable')
            # Recorded-event comparisons do not assert an unavailable historical
            # OHLC/configuration binding. Their source class is explicit.
            source={'symbol':signal['source_symbol'],'timeframe':signal['timeframe'],'provider':provider,
                    'source_id':'ledger-'+_hash([provider,signal['source_symbol'],signal['timeframe']])}
            ml=json.loads(signal.get('ai_payload') or '{}')
            recipe=_hash({'policy':signal['policy_snapshot'],'predictor_revision':ml.get('predictor_revision','unrecorded')})
            context=_context(signal,source,recipe,'recorded_events')
            plan=_plan(signal,signal['observed_at'],signal['first_eligible_open'])
            _insert(con,'backtest',signal,context,plan,states,now,_hash({'plan':plan,'states':states,'context':context}))
            eligible+=1
        except (ValueError,TypeError,KeyError) as exc:
            reason=str(exc) if isinstance(exc,ValueError) and str(exc).replace('_','').isalnum() else 'invalid_recorded_plan'
            excluded[reason]+=1
    counts={'eligible':eligible,'excluded':sum(excluded.values()),'exclusion_reasons':dict(excluded),'received':len(rows),'limit':2000}
    con.execute("UPDATE exit_comparison_jobs SET state='complete',counts_json=?,updated_at=? WHERE id=?",(_json(counts),now,job_id))


def report(con,symbol,timeframe,*,now=None):
    now=float(time.time() if now is None else now)
    activation=con.execute('SELECT activated_at FROM exit_comparison_meta WHERE revision=?',(REVISION,)).fetchone()
    rows=con.execute('SELECT * FROM exit_comparison_runs WHERE symbol=? AND timeframe=? ORDER BY created_at DESC,id LIMIT 5000',(symbol,timeframe)).fetchall()
    total=con.execute('SELECT COUNT(*) FROM exit_comparison_runs WHERE symbol=? AND timeframe=?',(symbol,timeframe)).fetchone()[0]
    groups=defaultdict(list)
    for row in rows:
        item=dict(row);context=json.loads(item['context_json'])
        if context['symbol']!=symbol or context['timeframe']!=timeframe:continue
        item.update(context=context,plan=json.loads(item['plan_json']),states=json.loads(item['states_json']))
        groups[item['cohort_id']].append(item)
    cohorts=[]
    for cohort,group in groups.items():
        records=[{'id':item['signal_id'],'plan':item['plan'],'states':item['states']} for item in group]
        metrics=paired_metrics(records)
        cohorts.append({'cohort_id':cohort,'phase':group[0]['phase'],'context':group[0]['context'],
                        'registered_n':len(group),'open_n':sum(not all((i['states'].get(k) or {}).get('status') in TERMINAL_STATES for k in VARIANTS) for i in group),
                        'data_errors_n':sum(bool(i['last_error']) for i in group),**metrics})
    job=con.execute('SELECT * FROM exit_comparison_jobs WHERE symbol=? AND timeframe=? ORDER BY created_at DESC LIMIT 1',(symbol,timeframe)).fetchone()
    backtest={'state':job['state'],'job_id':job['id'],'reason':job['reason'] or None,'updated_at':job['updated_at'],
              'counts':json.loads(job['counts_json']),'input_type':'recorded_events'} if job else {'state':'idle','job_id':None,'counts':{},'input_type':'recorded_events'}
    return {'revision':REVISION,'symbol':symbol,'timeframe':timeframe,'activated_at':activation[0] if activation else None,
            'generated_at':now,'scope':'same_entries_exit_comparison','entry_authority':False,'automatic_promotion':False,
            'minimum_paired_samples':MIN_PAIRS,'backtest':backtest,'cohorts':cohorts,
            'report_limit':5000,'report_truncated':total>len(rows),'total_registered':total,
            'summary':{'registered_n':sum(c['registered_n'] for c in cohorts),'paired_eligible_n':sum(c['paired_eligible_n'] for c in cohorts),
                       'cohort_count':len(cohorts),'heterogeneous_cohorts_not_pooled':True}}
