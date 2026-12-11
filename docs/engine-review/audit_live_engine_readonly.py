import json,os,sqlite3,statistics
from datetime import datetime,timezone
from zoneinfo import ZoneInfo
from collections import Counter
build_start="2026-12-06T10:48:23.614290+00:00"
cut=datetime.fromisoformat(build_start).timestamp()
now=datetime.now(timezone.utc).timestamp()
con=sqlite3.connect("file:/app/data/arash_ai.db?mode=ro",uri=True,timeout=2)
con.row_factory=sqlite3.Row
con.execute("PRAGMA query_only=ON")
con.execute("BEGIN")
symbol="BINANCE:ETHUSDT"
def q(sql,params=()): return [dict(row) for row in con.execute(sql,params)]
def ts(t):
 return datetime.fromtimestamp(t,ZoneInfo('Asia/Tehran')).isoformat(timespec='seconds') if t not in (None,0) else None
def view(d,keys):
 return {k:d.get(k) for k in keys}
def groups(rows,key):
 return dict(Counter(key(row) for row in rows))
def by(arr,key,fn):
 result={}
 for row in arr:
  result.setdefault(key(row),[]).append(row)
 return {k:fn(v) for k,v in result.items()}
def load_side(name):
 try:
  with open("/app/data/"+name) as f:return json.load(f)
 except (OSError,ValueError,TypeError):
  return {}
report={
 'checked_at_utc':datetime.fromtimestamp(now,timezone.utc).isoformat(timespec='seconds'),
 'checked_at_tehran':ts(now),
 'build_started_at_utc':build_start,
 'entrypoint':'low_tf_wsgi:application',
 'symbol':symbol,
 'source':'read-only SQLite snapshot of active server data',
}
report['config']={k:os.getenv(k) for k in ('ARASH_SIGNAL_COVERAGE','ARASH_SIGNAL_DEADLINE_SCHEDULER',
 'ARASH_AI_USER_DAILY_REQUESTS','ARASH_AI_DAILY_REQUESTS','ARASH_TRACKER_INTERVAL','ARASH_ENTRY_RELAXATION','ARASH_ML_GATE_MODE')}
external=load_side("external_ai_settings.json")
report['config']['external_ai_opt_in']=isinstance(external,dict) and external.get('enabled') is True
report['ai_quota_counts']=q("""SELECT scope,MIN(count) min,MAX(count) max,SUM(count) total,COUNT(*) n
   FROM request_limits WHERE scope IN ('ai_user_day','ai_central_day','ai_independent_day','ai_agent_day')
   AND expires_at>? GROUP BY 1""",(now,))
report['provider_health_all_markets']=q("""SELECT provider,ok,error,source,COUNT(*) n,MAX(checked_at) last
   FROM provider_health_events WHERE checked_at>=? GROUP BY 1,2,3,4""",(cut,))
report['signals_scope']='count of persisted unique signal rows anchored to created_at during this build'
report['signals_all_markets']=q("""SELECT signal_source,COUNT(*) n FROM signals
   WHERE datetime(created_at)>=datetime(?,'unixepoch') GROUP BY 1""",(int(cut)+1,))
report['signal_shadow_outcomes_all_markets']={}
signalrows=q("""SELECT s.created_at,s.signal_source,s.symbol,s.timeframe,s.data_provider,
 ROUND(s.round_trip_cost_bps,2) cost_bps,t.status,t.target_stage,t.exact_source,t.ambiguous,t.close_reason,
 t.last_error, t.entry_hit_at,s.expires_at, t.gross_r,t.entry_fill,s.stop
 FROM signals s LEFT JOIN signal_tracking t ON s.id=t.signal_id
 WHERE datetime(s.created_at)>=datetime(?,'unixepoch') AND s.signal_source='server_shadow'""",(int(cut)+1,))
report['signal_shadow_outcomes_all_markets']={
 'status':groups(signalrows,lambda r:r['status'] or 'untracked'),
 'provider':groups(signalrows,lambda r:r['data_provider'] or 'missing'),
 'close_reason':groups(signalrows,lambda r:r['close_reason'] or 'no_close_reason'),
 'observed_entry':sum(r['entry_hit_at'] not in (None,0,'','0') for r in signalrows),
 'stops_before_tp1':sum(r['status']=='STOPPED' and not r['target_stage'] for r in signalrows),
 'stops_after_tp1':sum(r['status']=='STOPPED' and r['target_stage'] for r in signalrows),
 'missing_source':sum(not r['exact_source'] for r in signalrows),
 'ambiguous':sum(bool(r['ambiguous']) for r in signalrows),
}
report['signal_shadow_past_deadline_pending_all_markets']=q("""SELECT symbol,timeframe,data_provider,t.exact_source,
 t.last_error,COUNT(*) n
 FROM signals s JOIN signal_tracking t ON t.signal_id=s.id
 WHERE datetime(s.created_at)>=datetime(?,'unixepoch') AND s.signal_source='server_shadow' AND t.status='PENDING_ENTRY'
 AND datetime(s.expires_at)<datetime(?,'unixepoch') GROUP BY 1,2,3,4,5""",(int(cut)+1,now))
report['catalog_snapshot_coverage']=q("""SELECT timeframe,COUNT(*) markets, SUM(checked_at>=?) with_current_build_observation,
 SUM(due_at>0 AND due_at<? AND checked_at>=?) past_due_now
 FROM analysis_snapshots WHERE timeframe IN ('1','5','15','30') GROUP BY 1""",(cut,now,cut))
report['frames']={}
tables={x['name'] for x in q("SELECT name FROM sqlite_master WHERE type='table'")}
report['ai_decision_audit_present']='ai_decision_audit' in tables
for frame in ('1','5','15','30'):
 seconds=int(frame)*60
 d=report['frames'][frame]={}
 d['signal_rows']=q("""SELECT s.signal_source,COUNT(*) n, MAX(s.created_at) latest FROM signals s
 WHERE COALESCE(NULLIF(s.source_symbol,''),s.symbol)=? AND s.timeframe=?
 AND datetime(s.created_at)>=datetime(?,'unixepoch') GROUP BY 1""",(symbol,frame,int(cut)+1))
 d['last_signal_before_or_since_start']=q("""SELECT s.signal_source,MAX(s.created_at) latest
 FROM signals s WHERE COALESCE(NULLIF(s.source_symbol,''),s.symbol)=? AND s.timeframe=? GROUP BY 1""",(symbol,frame))
 d['watchlist']=q("""SELECT COUNT(*) watches,SUM(w.pinned=1) pinned,
 SUM(u.active=1 AND (u.role='admin' OR u.membership_expires_at='' OR u.membership_expires_at>?)) eligible
 FROM analysis_watchlist w JOIN users u ON u.id=w.user_id WHERE w.symbol=? AND w.timeframe=?""",
 (datetime.fromtimestamp(now,timezone.utc).isoformat(),symbol,frame))[0]
 row=q("""SELECT checked_at,due_at,lease_until,status_json FROM analysis_snapshots
 WHERE symbol=? AND timeframe=?""",(symbol,frame))[0]
 status=json.loads(row.pop('status_json'))
 timing={key+'_tehran':ts(value) for key,value in row.items()}
 timing.update(last_closed_candle_open_tehran=ts(status.get('last_closed_time')),
               last_closed_candle_close_tehran=ts((status.get('last_closed_time') or -seconds)+seconds))
 d['latest_snapshot']={**timing,**view(status,('analysis_scope','state','reason','technical_ready','technical_reason','technical_score',
               'provider_key','exact','sources_consistent','entry_authority','confirmation_history_complete'))}
 d['latest_snapshot']['entry_freshness']=(status.get('entry_freshness') or {})
 d['latest_snapshot']['automatic_paper']=view(status.get('automatic_paper') or {},('created','eligible','reason','signal_id'))
 d['latest_snapshot']['agent_analysis']=view(status.get('agent_analysis') or {},('state','reason'))
 d['latest_snapshot']['agent_entry_review']=view(status.get('agent_entry_review') or {},('selection_reason','state','reason'))
 d['latest_snapshot']['latest_model_quality']=view((status.get('ml') or {}).get('validation',{}).get('quality_target') or {},
                ('samples','wins','minimum_samples','supported','failure_reasons'))
 d['latest_snapshot']['entry_model']=view(status.get('entry_model') or {},('basis','approved','reason'))
 o=q("""SELECT o.closed_bar,o.observed_at,o.reason,o.admitted,o.snapshot_json,p.facts_json,o.plan_exclusion,c.context_json
  FROM performance_supervisor_observations o JOIN performance_supervisor_cohorts c ON c.id=o.cohort_id
  LEFT JOIN performance_gate_events p ON p.observation_id=o.id
  WHERE c.symbol=? AND c.timeframe=? AND o.observed_at>=? ORDER BY o.observed_at""",(symbol,frame,cut))
 first_by_bar={}
 for row in o:first_by_bar.setdefault(row['closed_bar'],row)
 delay=sorted(round(row['observed_at']-row['closed_bar']-seconds,3) for row in first_by_bar.values())
 d['retained_observations']=len(o)
 d['distinct_closed_bars']=len(first_by_bar)
 d['technical_ready']=sum(json.loads(row['snapshot_json']).get('technical_ready') is True for row in o)
 d['technical_ready_missing_field']=sum('technical_ready' not in json.loads(row['snapshot_json']) for row in o)
 d['admitted']=sum(row['admitted'] or 0 for row in o)
 d['entry_approved']=sum(json.loads(row['snapshot_json']).get('entry_approved') is True for row in o)
 d['entry_approved_missing_field']=sum('entry_approved' not in json.loads(row['snapshot_json']) for row in o)
 d['reasons']=groups(o,lambda row:row['reason'])
 d['plan_exclusion']=groups(o,lambda row:row['plan_exclusion'] or 'no_exclusion')
 d['venue_counts']=groups(o,lambda row:json.loads(row['context_json']).get('provider','unknown'))
 d['plan_gate']=by(o,lambda row:str(bool(row['facts_json'])),
    lambda values:[groups(values,lambda row:(json.loads(row['facts_json'] or '{}').get('gates',{}).get(gate) or {}).get('decision','unknown'))
      for gate in ('technical','model','news','agents','final_selection')])
 d['closed_bar_observation_lag_s']=dict(median=statistics.median(delay) if delay else None,
      p90=delay[int((len(delay)-1)*.9)] if delay else None,max=max(delay) if delay else None,
      outside_one_bar_window=sum(x>=seconds for x in delay))
 d['missed_receipt_health']=q("""SELECT reason,SUM(attempts) n,COUNT(*) buckets,MIN(first_seen) first,MAX(last_seen) last
 FROM performance_supervisor_health WHERE symbol=? AND timeframe=? AND last_seen>=? GROUP BY 1""",(symbol,frame,cut))
 d['agent_claims']=q("""SELECT mode,state,reason,COUNT(*) n,SUM(actual_calls) calls,
 MAX(updated_at) last FROM agent_schedule_claims WHERE symbol=? AND timeframe=? AND created_at>=? GROUP BY 1,2,3""",(symbol,frame,cut))
 d['forward_observations_nonadditive']=q("""SELECT a.reason,a.accepted,COUNT(*) n,COUNT(DISTINCT a.bucket) distinct_buckets,
 MAX(a.observed_at) last FROM prospective_attempts a JOIN prospective_cohorts c ON c.id=a.cohort_id
 WHERE c.symbol=? AND c.timeframe=? AND a.observed_at>=? GROUP BY 1,2 ORDER BY n DESC""",(symbol,frame,cut))
print(json.dumps(report,ensure_ascii=True,default=str))
