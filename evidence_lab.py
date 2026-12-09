"""Execution-cost settings and read-only numerical evidence, without AI calls."""
import copy
import hashlib
import json
import math
import os
from pathlib import Path
import threading
import time
import uuid
from execution_costs import normalize_profile
from execution_cost_service import ExecutionCostService
from forward_comparison import ForwardComparison

REVISION='execution_and_future_evidence_v47'
BROKER_PREFERENCE={'venue':'OPOFINANCE','market_type':'cfd','account_type':None,
                   'source':'user_confirmed_broker','live_quote_connected':False}

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(',',':'),allow_nan=False).encode()).hexdigest()

class ExecutionSettings:
    def __init__(self,data_dir):
        self.path=Path(data_dir)/'execution_profile.json'
        self.lock=threading.RLock()

    def read(self):
        try:
            if not self.path.is_file():return None
            if self.path.stat().st_size>16384:return None
            value=json.loads(self.path.read_text(encoding='utf-8'))
            return normalize_profile(value) if value is not None else None
        except (ValueError,TypeError,OSError):return None

    def fingerprint(self):return digest(self.read())

    def state(self):
        if not self.path.is_file():return 'missing'
        try:
            if self.path.stat().st_size>16384:return 'invalid'
            value=json.loads(self.path.read_text(encoding='utf-8'))
            if value is None:return 'cleared'
            normalize_profile(value)
            return 'valid'
        except (ValueError,TypeError,OSError):return 'invalid'

    def save(self,profile,now=None):
        now=time.time() if now is None else float(now)
        if not math.isfinite(now) or now<=0:raise ValueError('invalid_profile_time')
        if profile is not None:
            if not isinstance(profile,dict):raise ValueError('invalid_execution_profile')
            profile={**profile,'declared_at':now}
            profile=normalize_profile(profile,now=now)
        with self.lock:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            temporary=self.path.with_name(self.path.name+'.'+uuid.uuid4().hex+'.tmp')
            try:
                temporary.write_text(json.dumps(profile,ensure_ascii=False,sort_keys=True,allow_nan=False)+'\n',encoding='utf-8')
                os.replace(temporary,self.path)
            finally:
                if temporary.exists():temporary.unlink()
        return copy.deepcopy(profile)

def budget_receipt(receipt,profile):
    value=copy.deepcopy(receipt)
    effective=float(value['effective_round_trip_bps'])
    # A fixed, conservative 5bps bucket prevents penny quote fluctuations from
    # generating a fresh model/cohort on every request. It never lowers costs.
    budget=math.ceil(effective/5)*5. if profile is not None else effective
    value.update(model_budget_bps=budget,model_budget_rule='round_up_to_5bps' if profile is not None else 'configured_fallback',
                 profile_digest=digest(profile),broker_preference=copy.deepcopy(BROKER_PREFERENCE))
    return value

def cost_policy(policy,receipt):
    result=copy.deepcopy(policy)
    result['round_trip_cost_bps']=receipt['model_budget_bps']
    result['execution_cost_evidence']=REVISION
    result['execution_profile_digest']=receipt['profile_digest']
    result['execution_cost_budget_rule']=receipt['model_budget_rule']
    result.pop('policy_id',None)
    result['policy_id']=digest(result)
    return result

class EvidenceLab:
    def __init__(self,core,*,costs=None,clock=time.time):
        self.core,self.clock=core,clock
        self.settings=ExecutionSettings(core.DB_PATH.parent)
        self.costs=costs or ExecutionCostService(clock=clock)
        self.forward=ForwardComparison(core.DB_PATH.parent)
        self.cache={};self.guard=threading.RLock()
        self.study=None

    def execution(self,symbol,frame,provider,source_id,now=None):
        profile=self.settings.read()
        value=self.costs.snapshot(symbol,frame,provider,source_id,profile=profile,
            fallback_bps=self.core.configured_engine_cost_bps(),now=self.clock() if now is None else now)
        value=budget_receipt(value,profile)
        value['profile_state']=self.settings.state()
        value['usable_for_decision']=value['profile_state']!='invalid'
        if not value['usable_for_decision']:value['reason']='invalid_execution_profile'
        return value

    def latest_context(self,symbol,frame):
        with self.core.db() as con:
            row=con.execute('SELECT status_json,checked_at FROM analysis_snapshots WHERE symbol=? AND timeframe=?',(symbol,frame)).fetchone()
        if not row:return {'symbol':symbol,'timeframe':frame,'provider':'','source_id':''},{}
        value=json.loads(row['status_json'])
        return {'symbol':symbol,'timeframe':frame,'provider':self.core.provider_key(value.get('provider','')),
                'source_id':value.get('source_id',''),'checked_at':row['checked_at']},value

    def _display_costs(self,raw,context,profile,now):
        from execution_costs import cost_breakdown
        raw=raw if isinstance(raw,dict) else {}
        observed=raw.get('observed') or {}
        quote=observed if observed.get('available') is True else None
        result=budget_receipt(cost_breakdown(quote,context,profile,
            fallback_bps=self.core.configured_engine_cost_bps(),now=now,
            quote_reason=observed.get('reason') or 'fresh_analysis_required'),profile)
        binding=(raw.get('profile_binding') or {}).get('candle_context') or {}
        same=raw.get('profile_digest')==digest(profile) and all(
            str(binding.get(k,''))==str(context.get(k,'')) for k in ('symbol','timeframe','provider','source_id'))
        if same:result['last_analysis_budget_bps']=raw.get('model_budget_bps')
        result['profile_state']=self.settings.state()
        result['usable_for_decision']=result['profile_state']!='invalid'
        if not result['usable_for_decision']:result['reason']='invalid_execution_profile'
        return result

    def report(self,symbol,frame):
        context,status=self.latest_context(symbol,frame)
        profile=self.settings.read();profile_digest=digest(profile)
        key=(symbol,frame,context.get('source_id'),profile_digest,self.settings.state())
        now=self.clock()
        with self.guard:
            old=self.cache.get(key)
            if old and 0<=now-old[0]<15:
                result=copy.deepcopy(old[1])
                result['execution_costs']=self._display_costs(status.get('execution_costs'),context,profile,now)
                return result
        from outcome_diagnostics import load_rows,report
        rows=load_rows(self.core.db,symbol,frame,provider=context['provider'] or None,
                       source_id=context['source_id'] or None)
        # Always revalidate source and quote TTL, even on a cached GET. No I/O.
        costs=self._display_costs(status.get('execution_costs'),context,profile,now)
        forward=self.forward.report(symbol,frame,source_id=context['source_id'] or None,now=now) if frame in {'30','60'} and symbol.endswith(':ETHUSDT') else {'available':False,'reason':'study_scope_ETH30_60','cohorts':[],'entry_authority':False}
        diagnostics=report(rows,now=now)
        ordered=sorted(diagnostics.get('cohorts') or [],key=lambda item:(item.get('last_observed_at',0),item['cohort_id']))
        diagnostics.update(total_cohorts=len(ordered),omitted_cohorts=max(0,len(ordered)-8),cohorts=ordered[-8:])
        result={'revision':REVISION,'context':context,'execution_costs':costs,
                'outcome_diagnostics':diagnostics,'forward_comparison':forward,
                'study_runtime':self.study.state() if self.study else {'enabled':False,'state':'not_started'},
                'entry_authority':False,'paid_api_calls':0}
        with self.guard:
            self.cache[key]=(now,copy.deepcopy(result))
            while len(self.cache)>32:self.cache.pop(next(iter(self.cache)))
        return result
