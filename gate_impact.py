"""Observed gate facts joined to the existing prospective tracker; no retrospective AI."""
import hashlib
import json
import math
import sqlite3
from performance import qualify_closed_outcome
from trade_tracker import parse_utc_timestamp

REVISION='prospective_gate_impact_v43'
ROLES=('news','research','critic','coordinator')
GATES=('technical','model','news','agents','final_selection')


def _json(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False)
def _hash(v):return hashlib.sha256(_json(v).encode()).hexdigest()
def init_tables(con):
    con.execute('CREATE TABLE IF NOT EXISTS performance_gate_events(id TEXT PRIMARY KEY,observation_id TEXT NOT NULL,observed_at REAL NOT NULL,facts_json TEXT NOT NULL,facts_digest TEXT NOT NULL)')
    con.execute('CREATE INDEX IF NOT EXISTS performance_gate_observation ON performance_gate_events(observation_id,observed_at)')
    con.execute('CREATE TABLE IF NOT EXISTS performance_context_ablation_reports(cohort_id TEXT PRIMARY KEY,dataset_digest TEXT NOT NULL,computed_at REAL NOT NULL,report_json TEXT NOT NULL,report_digest TEXT NOT NULL)')


def gate_facts(status,scope=None):
    model=status.get('ml') or {};news=status.get('news') or {};candidate=status.get('agent_original_plan') or status.get('candidate') or {}
    def boolean(value):return 'PASS' if value is True else 'REJECT' if value is False else 'UNKNOWN'
    technical=boolean(status.get('technical_ready'))
    if (status.get('entry_model') or {}).get('basis')=='trade_outcome':
        from entry_validation import approved_entry_model
        # A validated final plan cannot lend its approval to a different ORIGINAL
        # geometry. This parity is diagnostic only and grants no new entry.
        predicted='PASS' if approved_entry_model(status,candidate) else 'REJECT'
    else:
        predicted=('PASS' if model.get('approved') is True and model.get('signal')==candidate.get('side') else 'REJECT') if model.get('available') is True else 'UNKNOWN'
    gates={'technical':{'decision':technical,'observed_evidence':technical},
      'model':{'decision':predicted if technical=='PASS' else 'NOT_REACHED','observed_evidence':predicted},
      'news':{'decision':boolean(news.get('allow_entry')) if technical==predicted=='PASS' else 'NOT_REACHED','observed_evidence':boolean(news.get('allow_entry'))}}
    upstream=technical==predicted=='PASS' and news.get('allow_entry') is True
    required=status.get('agent_lab_enabled') is not False
    run=status.get('agent_analysis') or {};roles={r:'NOT_REACHED' for r in ROLES}
    scope=scope or candidate
    current=(run.get('state')=='complete' and bool(run.get('id')) and run.get('symbol')==(scope.get('symbol') or status.get('symbol'))
      and str(run.get('timeframe'))==str(scope.get('timeframe') or status.get('timeframe'))
      and run.get('closed_candle_time')==status.get('last_closed_time') and run.get('input_digest')==status.get('input_digest')
      and (not status.get('agent_evidence_hash') or status['agent_evidence_hash']==run.get('evidence_hash')))
    if upstream and required:
        for role in ROLES:
            worker=(run.get('agents') or {}).get(role) or {}
            roles[role]=({'support':'PASS','oppose':'REJECT','uncertain':'UNKNOWN'}.get(worker.get('assessment'),'UNKNOWN')
                         if current and worker.get('state')=='complete' else 'UNKNOWN')
        decision='REJECT' if 'REJECT' in roles.values() else 'PASS' if set(roles.values())=={'PASS'} else 'UNKNOWN'
    else:decision='NOT_REACHED'
    gates['agents']={'decision':decision,'roles':roles,'bound_complete_run':current,'run_id':run.get('id') if current else None}
    final=status.get('external_decision') or {}
    gates['final_selection']={'decision':({'APPROVE':'PASS','REJECT':'REJECT','CAUTION':'REJECT'}.get(final.get('decision'),'UNKNOWN')
        if upstream and (decision=='PASS' or not required) else 'NOT_REACHED')}
    return {'revision':REVISION,'gates':gates,'input_digest':status.get('input_digest'),
      'reason':str(status.get('reason') or '')[:100],'interpretation':'observed_pipeline_states_not_causal_gate_effect'}


def record_event(con,identifier,status,observed):
    try:return _record_event(con,identifier,status,observed)
    except (KeyError,ValueError,TypeError,OverflowError,sqlite3.Error):return False

def _record_event(con,identifier,status,observed):
    """Append only if the current input and ORIGINAL geometry match the frozen observation."""
    row=con.execute('SELECT snapshot_json,snapshot_digest,plan_json,plan_digest FROM performance_supervisor_observations WHERE id=?',(identifier,)).fetchone()
    if not row:return False
    snapshot=json.loads(row[0]);plan=json.loads(row[2]);candidate=status.get('agent_original_plan') or status.get('candidate') or {}
    if _hash(snapshot)!=row[1] or _hash(plan)!=row[3] or not plan:return False
    if snapshot.get('input_digest')!=hashlib.sha256(str(status.get('input_digest') or '').encode()).hexdigest():return False
    try:
        if candidate.get('side')!=plan.get('side') or any(float(candidate[k])!=float(plan[k]) for k in ('entry','stop','tp1','tp2','tp3')):return False
    except (KeyError,TypeError,ValueError):return False
    run=status.get('agent_analysis') or {}
    if run.get('completed_at') and float(run['completed_at'])>observed:return False
    from context_ablation import capture
    facts=gate_facts(status,plan);facts['context_features']=capture(status,plan,observed)
    digest=_hash(facts);key=_hash([identifier,digest])
    return bool(con.execute('INSERT OR IGNORE INTO performance_gate_events VALUES(?,?,?,?,?)',(key,identifier,observed,_json(facts),digest)).rowcount)


def _metrics(values):
    n=len(values);equity=peak=dd=0.;pos=neg=0.
    for value in values:
        equity+=value;peak=max(peak,equity);dd=max(dd,peak-equity);pos+=max(value,0);neg+=max(-value,0)
    return {'samples':n,'net_r':sum(values),'expectancy_r':sum(values)/n if n else None,
      'profit_factor':pos/neg if neg else None,'max_drawdown_r':dd,'sample_sufficient':n>=30}


def report(db_factory,symbol,frame,*,source_id=None,provider=None,compute_context=False):
    result={'revision':REVISION,'symbol':symbol,'timeframe':frame,'entry_authority':False,'paid_ai_calls':0,
      'available':False,'reason':'awaiting_new_prospective_gate_observations','live_promotion':False,
      'scope':'same_original_plan_qualified_future_outcomes_descriptive_not_causal',
      'missing_review_is_not_rejection':True,'historical_ai_replayed':False}
    with db_factory() as con:
        tables={r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if 'performance_gate_events' not in tables:return result
        cohort=con.execute('SELECT id,context_json FROM performance_supervisor_cohorts WHERE symbol=? AND timeframe=? ORDER BY last_observed_at DESC LIMIT 1',(symbol,frame)).fetchone()
        if not cohort:return result
        context=json.loads(cohort[1])
        if source_id is not None and (context.get('source_id'),context.get('provider'))!=(source_id,provider):
            result['reason']='current_source_cohort_not_observed';return result
        result['context']=context
        rows=con.execute('''SELECT o.id,o.plan_json,o.plan_digest,o.plan_exclusion,t.status,t.state_json,t.exclusion_reason
          FROM performance_supervisor_observations o JOIN performance_supervisor_tracking t ON o.id=t.observation_id
          WHERE o.id IN (SELECT id FROM performance_supervisor_observations WHERE cohort_id=? ORDER BY observed_at DESC,id DESC LIMIT 5000)
          ORDER BY o.observed_at,o.id''',(cohort[0],)).fetchall()
        observations=events=qualified=late=missing=0;context_rows=[];busy=0;groups={g:{s:{'observations':0,'returns':[],'stress':[]} for s in ('PASS','REJECT','UNKNOWN','NOT_REACHED')} for g in GATES}
        role_counts={role:{s:0 for s in ('PASS','REJECT','UNKNOWN','NOT_REACHED')} for role in ROLES}
        role_groups={role:{s:{'returns':[],'stress':[]} for s in ('PASS','REJECT','UNKNOWN','NOT_REACHED')} for role in ROLES}
        for row in rows:
            records=con.execute('SELECT observed_at,facts_json,facts_digest FROM performance_gate_events WHERE observation_id=? ORDER BY observed_at,id',(row[0],)).fetchall()
            if not records:missing+=1;continue
            observations+=1;events+=len(records);plan=json.loads(row[1]);state=json.loads(row[5]);returns=None;stress=None
            if _hash(plan)!=row[2]:continue
            # A later review may not be credited with an entry that already happened.
            fill_time=parse_utc_timestamp(state.get('entry_hit_at'))
            timely=[r for r in records if not fill_time or r[0]<=fill_time]
            late+=len(records)-len(timely)
            chosen=(timely or records[:1])[-1];facts=json.loads(chosen[1])
            if _hash(facts)!=chosen[2]:continue
            independent=bool(plan and plan['recorded_at']>=busy)
            if independent:
                from timeframes import TIMEFRAME_SECONDS
                busy=plan['signal_time']+plan['max_hold_bars']*TIMEFRAME_SECONDS[plan['timeframe']]
            if timely and not row[3] and not row[6]:
                assessment=qualify_closed_outcome({**plan,**state})
                if assessment['eligible'] and assessment['net_r'] is not None:
                    try:
                        cost=float(plan['round_trip_cost_bps'])*float(state['entry_fill'])/10000/abs(float(state['entry_fill'])-float(plan['stop']))
                        if not math.isfinite(cost) or cost<0:raise ValueError()
                        returns=assessment['net_r'];stress=returns-cost;qualified+=int(independent)
                    except (KeyError,ValueError,TypeError,ZeroDivisionError):pass
            first=json.loads(records[0][1])
            if plan and _hash(first)==records[0][2]:
                context_rows.append({'id':row[0],'observed_at':plan['recorded_at'],'plan':plan,
                  'capture':first.get('context_features') if timely and records[0] in timely else None,
                  'net_r':returns,'cost_r':returns-stress if returns is not None and stress is not None else None,
                  'label_end_time':parse_utc_timestamp(state.get('closed_at')) if returns is not None else None})
            for gate in GATES:
                decision=facts['gates'][gate]['decision'];group=groups[gate][decision];group['observations']+=1
                if returns is not None and independent:group['returns'].append(returns);group['stress'].append(stress)
            for role,decision in facts['gates']['agents']['roles'].items():
                role_counts[role][decision]+=1
                if returns is not None and independent:
                    role_groups[role][decision]['returns'].append(returns);role_groups[role][decision]['stress'].append(stress)
        for gate in GATES:
            for decision,group in groups[gate].items():
                group['metrics']=_metrics(group.pop('returns'));group['double_cost_metrics']=_metrics(group.pop('stress'))
        for role in ROLES:
            for group in role_groups[role].values():
                group['metrics']=_metrics(group.pop('returns'));group['double_cost_metrics']=_metrics(group.pop('stress'))
    from context_ablation import evaluate
    context_result=evaluate(context_rows,fit=compute_context);dataset_digest=_hash(context_rows)
    context_result.update(dataset_digest=dataset_digest,cohort_id=cohort[0])
    if not compute_context:
        with db_factory() as con:
            if 'performance_context_ablation_reports' in tables:
                cached=con.execute('SELECT report_json,report_digest,computed_at FROM performance_context_ablation_reports WHERE cohort_id=? AND dataset_digest=?',(cohort[0],dataset_digest)).fetchone()
                if cached:
                    value=json.loads(cached[0])
                    if _hash(value)==cached[1]:context_result={**value,'computed_at':cached[2]}
    result.update(context_ablation=context_result,available=bool(observations),reason='prospective_gate_facts_recorded' if observations else result['reason'],
      frozen_observations=observations,gate_events=events,qualified_closed_outcomes=qualified,late_review_events=late,
      independence='first_origin_per_declared_max_hold_window_before_outcome_and_gate_selection',
      legacy_without_gate_events=missing,groups=groups,agent_role_counts=role_counts,agent_role_groups=role_groups,
      limitations=['No inference that gate differences are causal or recoverable account profit.',
        'Only reviews actually observed before a common simulated fill can contribute outcome metrics.',
        'Open, ambiguous, missing-cost and late-reviewed cases do not become failures or approved entries.'])
    return result

def refresh_context(db_factory,symbol,frame,now):
    """Only the separate bounded observer worker calls this fitting path."""
    value=report(db_factory,symbol,frame,compute_context=True).get('context_ablation')
    if not value:return
    with db_factory() as con:
        init_tables(con)
        con.execute('INSERT INTO performance_context_ablation_reports VALUES(?,?,?,?,?) ON CONFLICT(cohort_id) DO UPDATE SET dataset_digest=excluded.dataset_digest,computed_at=excluded.computed_at,report_json=excluded.report_json,report_digest=excluded.report_digest',
          (value['cohort_id'],value['dataset_digest'],now,_json(value),_hash(value)))
