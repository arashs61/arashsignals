"""Agent Lab integration: authoritative snapshots, typed tools, learning and WSGI.

The agents collect evidence; only the existing deterministic entry policy owns
permission and exact price plans. All public API inputs identify a watched
market, never a provider key, SQL statement, arbitrary URL or trading command.
"""
import copy
from functools import partial
import hashlib
import json
import math
import os
from pathlib import Path
import re
import threading
import time
from urllib.parse import parse_qs, urlparse

from ai_client import AIError
from ai_decision import plans
from agent_news import NewsTools
from agent_runtime import AgentRuntime, ROLES, REVISION, fingerprint
from agent_transport import request_action
from learning_cycle import LearningCycle
from learning_history import LearningHistory
from performance_supervisor import PerformanceSupervisor
from intelligence_supervisor import IntelligenceSupervisor
from agent_schedule import BudgetScheduler
from request_limits import RequestLimits
from performance import qualify_closed_outcome
from model_review import public_evidence
from model_review_api import ModelReviewApplication
from timeframes import TIMEFRAME_SECONDS, SIGNAL_TIMEFRAMES, normalize_timeframe
from trade_research import research_policy_id
from decision_policy import technical_window_bars
from trade_model_service import maximum_research_bars, minimum_research_history, research_history_targets
from entry_validation import approved_entry_model

SETTINGS_NAME='agent_lab_settings.json'
DEFAULT_SETTINGS={'enabled':True,'automatic':True,'daily_calls':60}
EMPTY_SCHEMA={'type':'object','properties':{},'additionalProperties':False}
PENDING_SCHEDULE_REASONS = frozenset({
    'schedule_run_in_progress', 'schedule_input_already_claimed', 'schedule_input_already_pending',
})


def observation(name,data,status='ok',summary=''):
    clean=copy.deepcopy(data)
    identifier=name+':'+fingerprint(clean)
    value={'status':status,'summary':summary or name,'data':clean,'evidence_id':identifier,
           'artifacts':[identifier],'next_actions':[],'entry_authority':False}
    from agent_report_projection import project_observation
    return project_observation(name,value)


def canonical_evidence(status,symbol,frame,bars):
    value=copy.deepcopy(status)
    value['state']=value.get('agent_base_state',value.get('state'))
    value['reason']=value.get('agent_base_reason',value.get('reason'))
    result=public_evidence(value,symbol,frame,bars,outcome_memory=value.get('public_outcome_memory'))
    # These polling timestamps do not identify a new analysis. News content,
    # state, first-seen dates and its signature remain part of the frozen input.
    result['analysis'].pop('evaluated_at',None)
    result['news'].pop('checked_at',None)
    result['news']['signature']=(value.get('news') or {}).get('signature','')
    result['configuration_id']=value.get('configuration_id','')
    result['policy_id']=(value.get('policy') or {}).get('policy_id','')
    candidate={**(value.get('candidate') or {}), **(value.get('agent_original_plan') or {})}
    result['technical_plan']={k:candidate.get(k) for k in ('symbol','timeframe','signal_time','data_provider',
        'round_trip_cost_bps','side','entry','stop','tp1','tp2','tp3','score','entry_mode')}
    try:result['plans']=plans(candidate)
    except (ValueError,TypeError,KeyError,OverflowError):result['plans']={}
    if result['entry_model'].get('basis')=='trade_outcome':
        result['plans']={key:plan for key,plan in result['plans'].items() if key=='original'}
    result['limits']['live_order_tools_available']=False
    return result


def project_selection(run,evidence):
    """Project a current complete advisory assessment into a bounded choice."""
    if not isinstance(run, dict):
        raise AIError('agent_review_unavailable')
    if run.get('state') != 'complete':
        pending = run.get('state') in {'pending', 'busy'} or (
            run.get('state') == 'holding' and run.get('reason') in PENDING_SCHEDULE_REASONS
        )
        raise AIError('agent_review_pending' if pending else 'agent_review_unavailable')
    if (run.get('symbol')!=evidence['symbol'] or run.get('timeframe')!=evidence['timeframe']
            or run.get('closed_candle_time')!=evidence['closed_candle_time']
            or run.get('input_digest')!=evidence['input_digest']
            or run.get('evidence_hash')!=fingerprint(evidence)):
        raise AIError('agent_review_stale')
    analysis=evidence.get('analysis') or {};model=evidence.get('internal_model') or {}
    entry=evidence.get('entry_model') or {}
    if entry.get('basis')=='trade_outcome':
        model_ready=approved_entry_model({'entry_model':entry,'candidate':evidence.get('technical_plan') or {},
            'source_id':(evidence.get('observed_source') or {}).get('source_id')})
    else:
        model_ready=(model.get('available') is True and model.get('approved') is True
            and model.get('signal')==evidence.get('technical_plan',{}).get('side'))
    if (analysis.get('state')!='ready' or analysis.get('technical_ready') is not True or analysis.get('exact') is not True
            or analysis.get('sources_consistent') is False
            or evidence.get('confirmation_evidence',{}).get('reported_history_complete') is not True
            or not model_ready
            or evidence.get('news',{}).get('allow_entry') is not True):
        raise AIError('agent_entry_conditions_incomplete')
    workers=run.get('agents') or {}
    if any((workers.get(role) or {}).get('state')!='complete' for role in ROLES):
        raise AIError('agent_review_unavailable')
    coordinator=workers['coordinator']
    opposed=[name for name in ROLES[:-1] if workers[name].get('assessment')=='oppose']
    plan_id=coordinator.get('plan_id')
    certain=all(workers[name].get('assessment')=='support' for name in ROLES[:-1])
    support=coordinator.get('assessment')=='support' and certain and not opposed and plan_id in evidence.get('plans',{})
    reason=coordinator.get('summary') or 'Agent evidence is incomplete.'
    return {'decision':'APPROVE' if support else 'REJECT' if opposed or coordinator.get('assessment')=='oppose' else 'CAUTION',
            'plan_id':plan_id if support else None,'confidence':round(float(coordinator.get('confidence') or 0)),
            'reason':reason[:1200],'warnings':['Opposed evidence: '+', '.join(opposed)] if opposed else [],
            'agent_run_id':run['id']}


class AgentApplication:
    def __init__(self,core,delegate,*,clock=time.time,runtime=None,learning=None,news=None,history=None,supervisor=None,intelligence=None,scheduler=None):
        self.core,self.delegate,self.clock=core,delegate,clock
        self.snapshot_api=ModelReviewApplication(core,clock=clock)
        self.guard=threading.RLock();self.contexts={};self.inputs={}
        self.runtime=runtime or AgentRuntime(core.db,
            partial(request_action,validate_url=core.validate_external_provider_url),core.record_ai_connection,clock=clock)
        self.learning=learning or LearningCycle(core.DB_PATH.parent,core.TRADE_MODELS,core.PROSPECTIVE,clock=clock,direction_replay=True)
        self.news=news or NewsTools(core.db,clock=clock)
        self.settings_path=core.DB_PATH.parent/SETTINGS_NAME
        self.supervisor=supervisor if supervisor is not None else (None if learning is not None else
            PerformanceSupervisor(core.db,core.TRADE_MODELS.archive,clock=clock,
                entry_pair_scorer=getattr(core.TRADE_MODELS,'entry_research_pair',None)))
        self.intelligence=intelligence if intelligence is not None else (None if learning is not None else
            IntelligenceSupervisor(core.db,self.learning,self.supervisor,clock=clock))
        self.scheduler=scheduler if scheduler is not None else (None if learning is not None else BudgetScheduler(core.db,clock=clock))
        self.history=history if history is not None else (None if learning is not None else
            LearningHistory(core.DB_PATH.parent,core.TRADE_MODELS,self._collect_history,clock=clock,
                            on_complete=self._history_complete))

    def settings(self):
        try:
            value=json.loads(self.settings_path.read_text(encoding='utf-8'))
            if not isinstance(value,dict):raise ValueError()
            return {'enabled':value.get('enabled',True) is True,'automatic':value.get('automatic',True) is True,
                    'daily_calls':max(0,min(100,int(value.get('daily_calls',60))))}
        except FileNotFoundError:return dict(DEFAULT_SETTINGS)
        except (OSError,ValueError,TypeError):return {'enabled':False,'automatic':False,'daily_calls':0}

    def enabled(self):return self.settings()['enabled']

    def _actor(self,symbol,frame):
        with self.core.db() as con:
            row=con.execute("SELECT u.id FROM analysis_watchlist w JOIN users u ON u.id=w.user_id WHERE w.symbol=? AND w.timeframe=? AND u.active=1 AND u.role='admin' ORDER BY u.id LIMIT 1",(symbol,frame)).fetchone()
            if row:return row['id']
            if (symbol,frame)==('BINANCE:ETHUSDT','30') and os.getenv('ARASH_PROSPECTIVE_AUTO_START','0')=='1':
                row=con.execute("SELECT id FROM users WHERE active=1 AND role='admin' ORDER BY id LIMIT 1").fetchone()
                return row['id'] if row else None
        return None

    def _contexts(self,status,symbol,frame):
        policy=status.get('policy') or self.core.live_policy()
        return {'symbol':symbol,'timeframe':frame,'provider':self.core.provider_key(status.get('provider','')),
                'source_id':status.get('source_id',''),'policy_id':policy['policy_id'],
                'configuration_id':self.core.recommendation_context(),'model_version':self.core.SIGNAL_MODEL_VERSION,
                'recipe_id':self.core.prospective_recipe_id(),'cost_bps':policy.get('round_trip_cost_bps',self.core.configured_engine_cost_bps())}

    @staticmethod
    def _trusted(status):
        return (status.get('exact') is True and status.get('sources_consistent') is not False
                and status.get('confirmation_history_complete') is True and bool(status.get('source_id'))
                and isinstance(status.get('input_digest'),str) and bool(re.fullmatch('[a-f0-9]{64}',status['input_digest'])))

    def _fresh(self,status,frame,now=None):
        try:
            stamp=float(status.get('last_closed_time') or 0);seconds=TIMEFRAME_SECONDS[frame]
            moment=self.clock() if now is None else now
            return math.isfinite(stamp) and stamp>0 and stamp+seconds<=moment<stamp+2*seconds
        except (ValueError,TypeError,KeyError,OverflowError):return False

    def _bind(self,status,symbol,frame):
        bound={'input_digest':status.get('input_digest'),'closed_candle_time':status.get('last_closed_time'),
               'source_id':status.get('source_id'),'configuration_id':status.get('configuration_id'),
               'news_signature':(status.get('news') or {}).get('signature'),'bound_at':self.clock()}
        with self.guard:self.contexts[(symbol,frame)]=bound
        return bound

    def remember_input(self,status,symbol,frame,bars):
        if not self._trusted(status):return
        self._freeze_outcome_memory(status,symbol,frame)
        evidence=canonical_evidence(status,symbol,frame,bars)
        status['agent_evidence_hash']=fingerprint(evidence)
        with self.guard:
            self.inputs[(symbol,frame)]={'input_digest':status['input_digest'],'source_id':status['source_id'],
                'bars':copy.deepcopy(bars[-technical_window_bars(frame):])}
            if len(self.inputs)>40:
                first=next(iter(self.inputs));self.inputs.pop(first,None);self.contexts.pop(first,None)

    def _news_current(self,symbol,signature):
        intelligence=getattr(self.core,'MARKET_INTELLIGENCE',None)
        if intelligence is None:return True  # Isolated dependency-injected fixtures.
        try:return intelligence.news(symbol,self.clock()).get('signature')==signature
        except Exception:return False

    def _current(self,symbol,frame,bound):
        with self.guard:current=self.contexts.get((symbol,frame))
        keys=('input_digest','closed_candle_time','source_id','configuration_id','news_signature')
        return (current is not None and all(current.get(k)==bound.get(k) for k in keys)
                and self.enabled() and self.core.recommendation_context()==bound['configuration_id']
                and self._news_current(symbol,bound['news_signature'])
                and self.clock()<bound['closed_candle_time']+2*TIMEFRAME_SECONDS[frame])

    def _outcomes(self,symbol,frame,context):
        groups={name:{'samples':0,'wins':0,'net_r':0.,'excluded':0} for name in ('current_native','historical_native','paper_scenarios')}
        with self.core.db() as con:
            scols={r[1] for r in con.execute('PRAGMA table_info(signals)')}
            tcols={r[1] for r in con.execute('PRAGMA table_info(signal_tracking)')}
            if not {'side','stop','tp1','round_trip_cost_bps'}<=scols or not {'entry_fill','status','gross_r','closed_at','ambiguous','exact_source'}<=tcols:
                return {'available':False,'reason':'outcomes_evidence_schema_incomplete','groups':groups,'future_profitability_verified':False}
            protocols=con.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='signal_tracking_protocols'").fetchone()
            timing="p.protocol" if protocols else "NULL"
            join='LEFT JOIN signal_tracking_protocols p ON p.signal_id=s.id' if protocols else ''
            rows=[dict(r) for r in con.execute(f'''SELECT s.*,t.status tracking_status,t.entry_fill,t.result,t.gross_r,
                t.closed_at,t.exact_source,t.ambiguous,{timing} tracking_protocol
                FROM signals s JOIN signal_tracking t ON s.id=t.signal_id {join}
                WHERE s.symbol=? AND s.timeframe=? AND t.status IN ('TARGET_COMPLETE','STOPPED','TIME_EXIT')
                ORDER BY t.closed_at DESC LIMIT 100''',(symbol,frame))]
        exclusions={}
        for row in rows:
            if row['signal_source']=='server_shadow':name='paper_scenarios'
            elif row['signal_source']=='server_native':name='current_native' if row['policy_id']==context['policy_id'] and row['data_provider']==context['provider'] else 'historical_native'
            else:continue
            qualified=qualify_closed_outcome(row)
            if not qualified['eligible']:
                groups[name]['excluded']+=1
                reason=qualified['exclusion_reason'];exclusions[reason]=exclusions.get(reason,0)+1
                continue
            groups[name]['samples']+=1;groups[name]['wins']+=int(qualified['net_r']>0);groups[name]['net_r']+=qualified['net_r']
        return {'available':True,'groups':groups,'selection':'closed_exact_unambiguous_costed_with_verified_timing',
                'costs_included':True,'exclusion_reasons':exclusions,
                'current_validation_minimum_samples':30,'paper_scenarios_are_not_confirmed_signals':True,
                'future_profitability_verified':False}

    def _tools(self,actor,status,symbol,frame,context):
        tools={};bound=self.news.bound(symbol)
        # Share one frozen public history across both async worker turns.
        memory=copy.deepcopy(status.get('public_outcome_memory'))
        if memory is None:
            from outcome_memory import load_snapshot,decision_cutoff
            memory=load_snapshot(self.core.db,context,as_of=decision_cutoff(status,frame))
        def performance():
            report=copy.deepcopy(self._performance_report(symbol,frame))
            report['public_outcome_memory']=copy.deepcopy(memory)
            return report
        for spec in bound.definitions:
            name=spec['name']
            handler=bound.handlers[name]
            tools[name]={'description':spec['description'],'parameters':spec['parameters'],'roles':['news'],
                         'handler':lambda args,evidence,handler=handler:handler(**args)}
        def add(name,roles,description,handler):
            tools[name]={'description':description,'parameters':copy.deepcopy(EMPTY_SCHEMA),'roles':roles,
                         'handler':lambda args,evidence:handler(evidence)}
        add('inspect_validation',['research','critic'],'Read the frozen internal model Validation and reference comparison.',
            lambda evidence:observation('validation',evidence['internal_model']))
        add('inspect_forecast',['research','critic'],'Read the frozen price-forecast limitations.',
            lambda evidence:observation('forecast',evidence['price_forecast']))
        add('decision_gates',['research','critic'],'Inspect deterministic technical, data, model and news entry conditions.',
            lambda evidence:observation('gates',{'analysis':evidence['analysis'],'model_approved':evidence['internal_model'].get('approved') is True,
                'model_gates':evidence['internal_model'].get('gates'), 'entry_model':evidence.get('entry_model',{}),
                'news':evidence['news'],'confirmation':evidence['confirmation_evidence']}))
        add('compare_plan',['critic'],'Inspect fixed plan prices and calculate risk/reward without editing levels.',
            lambda evidence:observation('plan',self._plan_stats(evidence)))
        add('paper_outcomes',['research','critic'],'Read qualified aggregate historical and PAPER outcomes, explicitly separated.',
            lambda evidence:observation('outcomes',self._outcomes(symbol,frame,context)))
        add('training_status',['research'],'Read exact-source training progress and held-out baseline comparison.',
            lambda evidence:observation('training',self._training_status(symbol,frame,context)))
        add('request_training',['research'],'Queue a bounded, idempotent local research training run for this exact source; no promotion.',
            lambda evidence:observation('training_request',self._auto_training(actor,symbol,frame,context)))
        add('collect_history',['research'],'Collect up to twelve pages of verified older candles from this exact source for research.',
            lambda evidence:observation('history',self.history.request(actor,context,target_bars=self._history_target(symbol,frame,context)) if self.history else {'state':'unavailable','reason':'history_service_unavailable'}))
        add('forward_status',['research','critic'],'Read Forward cohort status and observed metrics without inventing results.',
            lambda evidence:observation('forward',self._forward_status(symbol,frame)))
        add('inspect_performance',['research'],'Read numerical Performance Supervisor and frozen public outcome memory: exact-context loss patterns, matched successes, coverage and sample limits. Assess current evidence using these facts; distinguish observed outcomes from unverified causes. Required first tool for Research. No entry or promotion authority.',
            lambda evidence:observation('performance',performance()))
        tools['inspect_performance']['required_first']=True
        add('performance_status',['critic'],'Read numerical performance and the same frozen public outcome memory as Research. Test loss claims against matched successful counterexamples; missing history means uncertainty and a stop is not proof of a cause. No entry authority.',
            lambda evidence:observation('performance',performance()))
        tools['performance_status']['required_first']=True
        add('inspect_learning_health',['research','critic'],'Read measured error clusters, model quality failures, drift, evidence requirements and bounded retraining conditions. No model promotion or entry authority.',
            lambda evidence:observation('learning_health',self._intelligence_report(symbol,frame)))
        return tools

    def _freeze_outcome_memory(self,status,symbol,frame):
        from outcome_memory import load_snapshot,decision_cutoff
        status['public_outcome_memory']=load_snapshot(self.core.db,self._contexts(status,symbol,frame),
            as_of=decision_cutoff(status,frame))

    def _published_learning(self,symbol,frame):
        service=getattr(self.core,'FEEDBACK_LEARNER',None)
        if service is None:return {'state':'not_initialized','entry_authority':False}
        try:return service.report(symbol,frame)
        except Exception:return {'state':'unavailable','reason':'published_learning_unavailable','entry_authority':False}

    def _performance_report(self,symbol,frame):
        service=getattr(self,'supervisor',None)
        if service is None:return {'available':False,'reason':'performance_not_initialized','entry_authority':False}
        try:return service.report(symbol,frame)
        except Exception:return {'available':False,'reason':'performance_service_unavailable','entry_authority':False}

    def advance_performance(self,now=None):
        if getattr(self.core,'TRADE_MODELS',None) is not None:
            try:
                from independent_ai_forward import advance as advance_independent
                advance_independent(self.core,limit=8,now=self.clock() if now is None else now)
            except Exception:
                # Independent observation failures cannot alter native tracking.
                pass
        service=getattr(self,'supervisor',None)
        if service is None:return None
        return service.advance(now=self.clock() if now is None else now)

    def _intelligence_report(self,symbol,frame):
        service=getattr(self,'intelligence',None)
        if service is None:return {'state':'not_initialized','entry_authority':False}
        try:return service.report(symbol,frame)
        except Exception:return {'state':'unavailable','reason':'intelligence_service_unavailable','entry_authority':False}

    def advance_intelligence(self,now=None):
        service=getattr(self,'intelligence',None)
        return service.advance(now=self.clock() if now is None else now) if service is not None else None

    def _refresh_feedback(self,symbol,frame):
        service=getattr(self,'intelligence',None)
        if service is None:return {}
        try:return service.feedback(symbol,frame)
        except Exception:return {}

    def _watched(self,actor,symbol,frame):
        with self.core.db() as con:
            rows=[{'symbol':r['symbol'],'timeframe':r['timeframe']} for r in con.execute(
                'SELECT DISTINCT symbol,timeframe FROM analysis_watchlist WHERE user_id=? ORDER BY symbol,timeframe',(actor,))]
        if os.getenv('ARASH_PROSPECTIVE_AUTO_START','0')=='1' and self._actor('BINANCE:ETHUSDT','30')==actor:
            rows.append({'symbol':'BINANCE:ETHUSDT','timeframe':'30'})
        return rows or [{'symbol':symbol,'timeframe':frame}]

    def _schedule_report(self,actor):
        service=getattr(self,'scheduler',None)
        if service is None:return {'state':'not_initialized'}
        try:return service.report(actor,user_day=int(os.getenv('ARASH_AI_USER_DAILY_REQUESTS','20')),
            central_day=int(os.getenv('ARASH_AI_DAILY_REQUESTS','100')),agent_day=self.settings()['daily_calls'])
        except Exception:return {'state':'unavailable','reason':'schedule_status_unavailable'}

    def _runtime_quality(self,symbol,frame):
        try:
            result=self.runtime.quality_metrics(symbol,frame)
            return result if isinstance(result,dict) else {}
        except Exception:return {'state':'unavailable','reason':'runtime_quality_unavailable'}

    def _collect_history(self,context,progress,*,target_bars=None):
        from market_feeds import history_source_id,fetch_bars,FeedError
        from market_history import history_bars
        from trade_archive import source_context
        source=source_context(context);config=self.core.get_market_data_config()
        floor = minimum_research_history(source['timeframe'])
        if target_bars is None:
            target_bars = floor
        legacy_floor = min(12000, floor)
        if type(target_bars) is not int or not legacy_floor <= target_bars <= maximum_research_bars(source['timeframe']):
            raise ValueError('invalid_history_target')
        def current():
            return self.enabled() and history_source_id(source['symbol'],source['timeframe'],source['provider'],self.core.get_market_data_config())==source['source_id']
        if not current():raise ValueError('history_source_changed')
        calls=0
        def bounded(venue,symbol,seconds,options):
            nonlocal calls
            if calls>=12 or not current():raise FeedError('history_time_budget')
            calls+=1;progress(min(90,calls*7))
            return fetch_bars(venue,symbol,seconds,options)
        seconds=TIMEFRAME_SECONDS[source['timeframe']]
        existing=self.core.TRADE_MODELS.archive.read(source, end=int(self.clock())//seconds*seconds)
        recent=list(existing[-target_bars:])
        for index in range(len(recent)-1,0,-1):
            if int(recent[index]['time'])-int(recent[index-1]['time'])!=seconds:
                recent=recent[index:];break
        end=int(recent[0]['time'])-1 if recent else None
        missing = target_bars - len(recent)
        bars, warnings = [], []
        if missing:
            bars,warnings=history_bars(source['provider'],source['symbol'],source['timeframe'],missing,
                {**config,'_history_deadline':time.monotonic()+75},now=self.clock(),fetcher=bounded,end_time=end)
        if not current():raise ValueError('history_source_changed')
        return {'context':source,'candles':bars,'pages':calls,'warnings':warnings}

    def _history_complete(self,actor,source,result):
        from market_feeds import history_source_id
        if not self.enabled() or history_source_id(source['symbol'],source['timeframe'],source['provider'],self.core.get_market_data_config())!=source['source_id']:return
        with self.core.db() as con:
            owner=con.execute('SELECT 1 FROM users WHERE id=? AND active=1',(actor,)).fetchone()
        if not owner:return
        context={**source,'policy_id':self.core.live_policy()['policy_id'],'cost_bps':self.core.configured_engine_cost_bps()}
        self.learning.ensure_training(actor,source['symbol'],source['timeframe'],context,
            authoritative=True,round_trip_cost_bps=context['cost_bps'],
            refresh_feedback=self._refresh_feedback(source['symbol'],source['timeframe']))
        self.core.ANALYSIS_SCHEDULER.wake.set()

    def _history_target(self,symbol,frame,context,training=None):
        targets = research_history_targets(frame)
        floor = targets[0]
        if len(targets) == 1:
            return floor
        training=training if training is not None else self.learning.training_status(symbol,frame,context,round_trip_cost_bps=context['cost_bps'])
        comparison=training.get('comparison') or {}
        # Expand only for too few samples, on a declared fixed ladder. Neither
        # profit nor which variant won influences how much history is requested.
        sparse={'insufficient_mature_outcomes','insufficient_after_label_end_purge','no_independent_eligible_audit',
                'insufficient_train','insufficient_development','insufficient_calibration','insufficient_independent_audit'}
        try:bars=int(comparison.get('bars') or 0)
        except (ValueError,TypeError,OverflowError):bars=0
        if comparison.get('model_reason') not in sparse or bars<floor:return floor
        return next((target for target in targets if target > bars), targets[-1])

    def _auto_training(self,actor,symbol,frame,context):
        if self.history:
            history=self.history.request(actor,context,target_bars=self._history_target(symbol,frame,context))
            if history.get('ready_for_training') is not True:
                return {'status':'WAITING_DATA','reason':'history_collecting' if history.get('state') in {'queued','running'} else history.get('reason') or 'history_incomplete',
                        'history':history,'entry_authority':False}
        return self.learning.ensure_training(actor,symbol,frame,context,authoritative=True,
            round_trip_cost_bps=context['cost_bps'],refresh_feedback=self._refresh_feedback(symbol,frame))

    def _training_status(self,symbol,frame,context,*,include_references=True):
        archive_revision=None
        revision_method=getattr(type(self.learning),'training_status_with_archive_revision',None)
        if self.history and callable(revision_method):
            value,archive_revision=revision_method(self.learning,symbol,frame,context,
                round_trip_cost_bps=context['cost_bps'],include_references=include_references)
        else:
            value=self.learning.training_status(symbol,frame,context,round_trip_cost_bps=context['cost_bps'],
                                                include_references=include_references)
        if self.history:
            target=self._history_target(symbol,frame,context,value)
            if type(archive_revision) is int and isinstance(value.get('dataset'),dict):
                value['history']=self.history.status(context,target_bars=target,
                    archive=value['dataset'],archive_revision=archive_revision)
            else:
                value['history']=self.history.status(context,target_bars=target)
            if value['history'].get('state') in {'queued','running'}:value['reason']='history_collecting'
        return value

    @staticmethod
    def _plan_stats(evidence):
        candidate=evidence.get('technical_plan') or {}
        try:
            entry,stop=float(candidate['entry']),float(candidate['stop']);risk=abs(entry-stop)
            if not math.isfinite(entry+stop+risk) or entry<=0 or risk<=0:raise ValueError()
            direction=1 if candidate['side']=='LONG' else -1 if candidate['side']=='SHORT' else 0
            if not direction or (entry-stop)*direction<=0:raise ValueError()
            targets=[float(candidate[k]) for k in ('tp1','tp2','tp3')]
            if not all(math.isfinite(t) and (t-entry)*direction>0 for t in targets):raise ValueError()
            return {'plan':candidate,'risk_distance':risk,'target_r':[(t-entry)*direction/risk for t in targets],
                    'confidence_is_not_win_rate':True,'plans':evidence.get('plans',{})}
        except (ValueError,TypeError,KeyError,OverflowError):return {'available':False,'reason':'no_complete_technical_plan'}

    def _forward_status(self,symbol,frame):
        summary=self.core.PROSPECTIVE.summary(now=self.clock(), symbol=symbol, timeframe=frame, limit=4)
        cohorts=summary.get('cohorts',[])
        return {'cohorts':[{**{k:item.get(k) for k in ('id','status','pause_reason','activated_at','scheduled_start','metrics')},
                'decision_coverage':item.get('decision_coverage',{})} for item in cohorts],
                'paper_only':True,'future_profitability_verified':False}

    def _request(self,actor,status,symbol,frame,bars,language='fa',*,mode='manual',still_current=None):
        if not self.enabled():return {'state':'disabled','reason':'agent_lab_disabled','entry_authority':False}
        if not self._trusted(status) or not self._fresh(status,frame):return {'state':'blocked','reason':'analysis_required','entry_authority':False}
        self._freeze_outcome_memory(status,symbol,frame)
        context=self._contexts(status,symbol,frame)
        if mode=='conflict':
            # Diagnostics must not rewind the live engine binding. SQL/source
            # freshness is rechecked before EVERY paid runtime dispatch.
            if not callable(still_current) or not still_current():
                return {'state':'stale','reason':'analysis_input_changed','entry_authority':False}
            current_check=still_current
        else:
            bound=self._bind(status,symbol,frame)
            current_check=lambda:self._current(symbol,frame,bound)
        evidence=canonical_evidence(status,symbol,frame,bars)
        config=copy.deepcopy(self.core.get_central_ai_config())
        status['agent_evidence_hash']=fingerprint(evidence)
        if config.get('provider')=='openai' and config.get('model')=='gpt-5.6-luna':config['reasoning_effort']='low'
        service=getattr(self,'scheduler',None)
        user_day=int(os.getenv('ARASH_AI_USER_DAILY_REQUESTS','20'))
        central_day=int(os.getenv('ARASH_AI_DAILY_REQUESTS','100'))
        max_calls=12;claim=None
        if service is not None:
            cached=self.runtime.latest(symbol,frame)
            if (isinstance(cached,dict) and cached.get('revision')==REVISION
                    and cached.get('language')==language
                    and cached.get('evidence_hash')==fingerprint(evidence)
                    and cached.get('context_hash')==fingerprint(context)
                    and cached.get('config_hash')==fingerprint(config)):
                return cached
            claim=service.claim(actor,symbol,frame,fingerprint({'evidence':evidence,'context':context,
                'config':fingerprint(config),'revision':REVISION,'language':language}),mode=mode,
                priority_reason='entry_ready' if mode=='entry' else 'independent_disagreement' if mode=='conflict' else '',watched=self._watched(actor,symbol,frame),
                user_day=user_day,central_day=central_day,agent_day=self.settings()['daily_calls'],
                deadline=status['last_closed_time']+2*TIMEFRAME_SECONDS[frame])
            if claim.get('admitted') is not True:
                return {key:value for key,value in claim.items() if key!='token'}
            max_calls=claim['max_calls']
        # An unexpected exception after claiming is left as an uncertain durable
        # claim; it must never permit a second paid run for the same frozen input.
        result=self.runtime.request(actor,config,evidence,language,tools=self._tools(actor,status,symbol,frame,context),
            context=context,still_current=current_check,
            user_day=user_day,central_day=central_day,agent_day=self.settings()['daily_calls'],max_calls=max_calls)
        if claim is not None:
            recorded=self.runtime.get(result['id']) if result.get('id') else None
            if isinstance(recorded,dict):service.bind(claim['token'],result['id'])
            else:
                reason=result.get('state')
                service.release(claim['token'],reason=reason if reason in {'busy','limit','disabled','unavailable','stale'} else 'not_started')
        return result

    def assess_entry(self,result,status,symbol,frame,bars):
        """Nonblocking gate called only when native preconditions already pass."""
        actor=self._actor(symbol,frame)
        if actor is None:return self._block(result,'agent_review_unavailable'),None,{'state':'unavailable','reason':'watched_admin_required'}
        run=self._request(actor,status,symbol,frame,bars,mode='entry')
        try:selection=project_selection(run,canonical_evidence(status,symbol,frame,bars))
        except AIError as exc:
            return self._block(result,exc.code),None,{**run,'selection_reason':exc.code}
        return result,selection,{**run,'selection_decision':selection['decision']}

    @staticmethod
    def _block(result,reason):
        out=copy.deepcopy(result);out.update(ready=False,reason=reason)
        if out.get('candidate'):out['candidate']['setup_reason']=reason
        return out

    def observe(self,symbol,frame,status,signal,completed,started_context,original):
        # Routine advice may replace agent_analysis later in this callback.
        # Keep the actual entry-stage outcome available for diagnosis.
        attempt=status.get('agent_analysis')
        if isinstance(attempt,dict):
            status.setdefault('agent_entry_review', {
                key:attempt[key] for key in ('id','state','reason','total_llm_calls','next_due_at',
                    'selection_reason','selection_decision') if key in attempt})
        actor=self._actor(symbol,frame)
        current_context=self.core.recommendation_context()
        current=(started_context==current_context and status.get('configuration_id')==current_context
                 and status.get('recipe_id')==self.core.prospective_recipe_id() and self._fresh(status,frame,completed))
        service=getattr(self,'supervisor',None)
        if actor and service is not None and self._trusted(status) and current:
            try:
                observation=service.observe(symbol,frame,self._contexts(status,symbol,frame),status,signal,observed_at=completed)
                with self.guard:cached=copy.deepcopy(self.inputs.get((symbol,frame),{}))
                if (observation.get('observation_id') and cached.get('input_digest')==status.get('input_digest')
                        and cached.get('source_id')==status.get('source_id')):
                    bars=cached.get('bars') or []
                    if observation.get('recorded'):
                        from outcome_diagnostics import init_tables,capture
                        with self.core.db() as con:
                            init_tables(con)
                            capture(con,observation['observation_id'],status,bars,completed)
                    # Each ledger owns its future-only receipt and immutable plan
                    # checks. Failures here cannot change the live entry decision.
                    try:
                        from agent_pairing import freeze as freeze_agent_pair
                        with self.core.db() as con:
                            freeze_agent_pair(con,observation['observation_id'],status,
                                canonical_evidence(status,symbol,frame,bars),status.get('agent_analysis') or {},completed)
                    except Exception:status['agent_pairing_observation_error']='paired_evidence_unavailable'
                    try:
                        from holding_policy_service import freeze as freeze_holding
                        with self.core.db() as con:
                            status['holding_policy_observation']=freeze_holding(
                                con,observation['observation_id'],status,bars,completed)
                    except Exception:status['holding_observation_error']='holding_evidence_unavailable'
            except Exception:status['performance_observation_error']='performance_service_unavailable'
        intelligence=getattr(self,'intelligence',None)
        if actor and intelligence is not None and self._trusted(status) and current:
            try:intelligence.observe(symbol,frame,self._contexts(status,symbol,frame),status,observed_at=completed,trusted=True)
            except Exception:status['intelligence_observation_error']='intelligence_service_unavailable'
        if actor and self.enabled() and self._trusted(status) and current:
            context=self._contexts(status,symbol,frame)
            status['learning_cycle']={}
            try:status['learning_cycle']['training']=self._auto_training(actor,symbol,frame,context)
            except Exception:status['learning_cycle']['training']={'status':'ERROR','reason':'learning_service_unavailable','entry_authority':False}
            try:status['learning_cycle']['forward']=self.learning.ensure_forward(actor,context,authorized_upgrade=True,trusted=True)
            except Exception:status['learning_cycle']['forward']={'ok':False,'reason':'forward_service_unavailable','entry_authority':False}
        original(symbol,frame,status,signal,completed,started_context)
        # Analysis snapshots are committed after this callback. Reuse the exact
        # already-downloaded bars rather than synchronously fetching from the UI.
        entry_pending = (status.get('agent_entry_review') or {}).get('selection_reason') == 'agent_review_pending'
        if actor and self.enabled() and self.settings()['automatic'] and self._trusted(status) and current and not entry_pending:
            with self.guard:cached=copy.deepcopy(self.inputs.get((symbol,frame),{}))
            bars=cached.get('bars',[])
            if (cached.get('input_digest')==status['input_digest'] and cached.get('source_id')==status['source_id']
                    and bars and int(bars[-1]['time'])==status['last_closed_time']):
                try:status['agent_analysis']=self._request(actor,status,symbol,frame,bars,mode='automatic')
                except Exception:status['agent_analysis']={'state':'error','reason':'agent_service_unavailable','entry_authority':False}

    def install_hooks(self):
        self.core.AGENT_LAB=self
        original=self.core.ANALYSIS_SCHEDULER.observe
        self.core.ANALYSIS_SCHEDULER.observe=lambda *args:self.observe(*args,original=original)
        extra=self.core.ANALYSIS_SCHEDULER.extra_watch
        def watched():
            rows=list(extra() if extra else [])
            if self.enabled() and os.getenv('ARASH_PROSPECTIVE_AUTO_START','0')=='1':
                with self.core.db() as con:
                    latest=con.execute("SELECT status,pause_reason FROM prospective_cohorts WHERE symbol='BINANCE:ETHUSDT' AND timeframe='30' ORDER BY activated_at DESC LIMIT 1").fetchone()
                if not latest or latest['status']=='ACTIVE' or latest['status']=='PAUSED' and latest['pause_reason']=='prospective_context_changed':rows.append({'symbol':'BINANCE:ETHUSDT','timeframe':'30'})
            return rows
        self.core.ANALYSIS_SCHEDULER.extra_watch=watched

    def _status(self,actor,symbol,frame):
        status=self.snapshot_api.analysis_snapshot(actor,symbol,frame)
        run=self.runtime.latest(symbol,frame)
        context=self._contexts(status,symbol,frame)
        config=copy.deepcopy(self.core.get_central_ai_config())
        if config.get('provider')=='openai' and config.get('model')=='gpt-5.6-luna':config['reasoning_effort']='low'
        fresh=bool(self._trusted(status) and self._fresh(status,frame) and run and status.get('input_digest')==run.get('input_digest')
            and status.get('last_closed_time')==run.get('closed_candle_time')
            and status.get('agent_evidence_hash')==run.get('evidence_hash')
            and self._news_current(symbol,(status.get('news') or {}).get('signature'))
            and run.get('context_hash')==fingerprint(context) and run.get('config_hash')==fingerprint(config))
        user_base=int(os.getenv('ARASH_AI_USER_DAILY_REQUESTS','20'))
        user_effective=RequestLimits(self.core.db,clock=self.clock).effective_limit('ai_user_day',actor,user_base,86400)
        return {'enabled':self.enabled(),'settings':self.settings(),'roles':list(ROLES),'run':run,'current':fresh,'attempt':status.get('agent_analysis'),
                'entry_review':status.get('agent_entry_review'),
                'provider_health':self.core.ai_connection_public(self.core.get_central_ai_config()) if hasattr(self.core,'ai_connection_public') else {'tested':False},
                'performance':self._performance_report(symbol,frame),
                'intelligence':self._intelligence_report(symbol,frame),'schedule':self._schedule_report(actor),
                'published_learning':self._published_learning(symbol,frame),
                'runtime_quality':self._runtime_quality(symbol,frame),
                'research_upgrades':__import__('intelligence_research').view(self.core,status,symbol,frame,self.clock()),
                'analysis_ready':self._trusted(status) and self._fresh(status,frame),'entry_authority':False,
                'learning':self._training_status(symbol,frame,context,include_references=False) if self._trusted(status) else {'reason':'analysis_required'},
                'forward':self._forward_status(symbol,frame),'limits':{'calls_per_full_run':12,'shared_user_daily':user_effective,'shared_user_daily_base':user_base,'temporary_bonus':user_effective-user_base,'temporary_bonus_expires_at':(int(self.clock()//86400)+1)*86400 if user_effective>user_base else None,'shared_central_daily':int(os.getenv('ARASH_AI_DAILY_REQUESTS','100'))}}

    def __call__(self,environ,start_response):
        path=urlparse(environ.get('PATH_INFO','/')).path
        if path not in {'/api/agents/status','/api/agents/analyze','/api/agents/settings'}:return self.delegate(environ,start_response)
        try:
            user=self.core.current_user(environ)
            if not user:return self.core.json_response(start_response,{'error':'authentication_required'},401)
            method=environ.get('REQUEST_METHOD','GET')
            if path=='/api/agents/status':
                if method!='GET':return self.core.json_response(start_response,{'error':'method_not_allowed'},405)
                query=parse_qs(environ.get('QUERY_STRING',''));symbol=str(query.get('symbol',[''])[0]).upper();frame=normalize_timeframe(query.get('timeframe',[''])[0])
                from market_feeds import instrument
                instrument(symbol)
                if frame not in SIGNAL_TIMEFRAMES:raise ValueError()
                value=self._status(user['id'],symbol,frame);value['can_manage']=user.get('role')=='admin'
                return self.core.json_response(start_response,{'agent_lab':value})
            if method!='POST':return self.core.json_response(start_response,{'error':'method_not_allowed'},405)
            origin=environ.get('HTTP_ORIGIN','');expected=os.getenv('ARASH_PUBLIC_ORIGIN','').rstrip('/') or environ.get('wsgi.url_scheme','http')+'://'+environ.get('HTTP_HOST','')
            if environ.get('HTTP_SEC_FETCH_SITE')=='cross-site' or origin and origin!=expected:return self.core.json_response(start_response,{'error':'cross_origin_request_denied'},403)
            if os.getenv('ARASH_PUBLIC_HTTPS')=='1' and not origin:
                referer=urlparse(environ.get('HTTP_REFERER',''))
                if f'{referer.scheme}://{referer.netloc}'!=expected:return self.core.json_response(start_response,{'error':'origin_required'},403)
            size=int(environ.get('CONTENT_LENGTH') or 0)
            if not 0<=size<=8192:return self.core.json_response(start_response,{'error':'request_too_large'},413)
            body=self.core.read_body(environ)
            if not isinstance(body,dict):raise ValueError()
            if path=='/api/agents/settings':
                if user.get('role')!='admin':return self.core.json_response(start_response,{'error':'forbidden'},403)
                if set(body)!={'enabled','automatic','daily_calls'} or not isinstance(body['enabled'],bool) or not isinstance(body['automatic'],bool) or isinstance(body['daily_calls'],bool) or not isinstance(body['daily_calls'],int) or not 0<=body['daily_calls']<=100:raise ValueError()
                self.core.write_private_json(self.settings_path,body);self.core.SERVER_SIGNAL_CACHE.clear();self.core.ANALYSIS_SCHEDULER.wake.set()
                return self.core.json_response(start_response,{'settings':self.settings()})
            if set(body)-{'symbol','timeframe','language'} or body.get('language','fa') not in {'fa','en'}:raise ValueError()
            symbol=str(body['symbol']).upper();frame=normalize_timeframe(body['timeframe'])
            from market_feeds import instrument
            instrument(symbol)
            if frame not in SIGNAL_TIMEFRAMES:raise ValueError()
            status=self.snapshot_api.analysis_snapshot(user['id'],symbol,frame)
            if not self.enabled():return self.core.json_response(start_response,{'agent_run':{'state':'disabled','reason':'agent_lab_disabled','entry_authority':False}})
            if not self._trusted(status):return self.core.json_response(start_response,{'agent_run':{'state':'blocked','reason':'analysis_required','entry_authority':False}})
            bars,reason=self.snapshot_api.snapshot_candles(symbol,frame,status)
            if reason:return self.core.json_response(start_response,{'agent_run':{'state':'blocked','reason':reason,'entry_authority':False}})
            result=self._request(user['id'],status,symbol,frame,bars,body.get('language','fa'))
            return self.core.json_response(start_response,{'agent_run':result})
        except (ValueError,TypeError,KeyError,OverflowError):return self.core.json_response(start_response,{'error':'invalid_agent_request'},400)
        except Exception:return self.core.json_response(start_response,{'error':'agent_service_unavailable'},503)
