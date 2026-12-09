"""Bounded, shared, read-only market scans using the dashboard's real pipeline.

This module never places orders or manufactures missing plans. Optional external
review is explicit, bounded and cannot promote failed technical/ML checks.
Recommendations require both the existing technical gates and approved, aligned
local ML. All public fields are allowlisted; raw provider/exception text stays out.
"""
from __future__ import annotations

import copy
import math
import threading
import time
import uuid
from recommendation_evidence import MEME_ASSETS

from timeframes import SIGNAL_TIMEFRAMES, TIMEFRAME_SECONDS
SCAN_TIMEFRAMES={key:TIMEFRAME_SECONDS[key] for key in ('5','15','30','60','240')}
SCAN_ASSETS=MEME_ASSETS
SCAN_SYMBOLS=tuple(f"AUTO:{asset}USDT" for asset in SCAN_ASSETS)
SCAN_COOLDOWN=120
SCAN_BUDGET=240
SNAPSHOT_TTL=300
PROVIDERS={"BINANCE":"Binance Spot","BYBIT":"Bybit Spot","OKX":"OKX Spot",
           "KUCOIN":"KuCoin Spot","KRAKEN":"Kraken Spot","COINBASE":"Coinbase Spot"}
REASONS={"ambiguous_direction","higher_timeframes_incomplete","structure_not_confirmed",
    "higher_timeframes_not_aligned","local_trend_incomplete","abnormal_signal_candle",
    "insufficient_room","ranging_market","cost_too_high_for_stop","trend_overextended",
    "quality_votes_insufficient","score_or_edge_insufficient","untrusted_market_data",
    "ai_quality_target_unproven","intelligence_evidence_incomplete","ai_model_unavailable","ai_direction_disagreement","ai_validation_gate",
    "adaptive_forward_performance_gate","not_enough_candles","market_data_unavailable",
    "confirmation_data_unavailable","stale_market_data","early_level_not_reached",
    "hybrid_cross_not_recent","signal_body_not_confirmed","invalid_engine_configuration",
    "trade_entry_candidate_rejected","trade_entry_model_unavailable","trade_entry_model_unproven","trade_entry_binding_mismatch","trade_entry_plan_changed","trade_entry_model_changed","meta_model_rejected","structural_stop_too_wide","news_risk_alert","macro_event_pause","news_coverage_unavailable","entry_review_not_requested","screening_prequalified","ready"}


def finite(value,default=None):
    if isinstance(value,bool):return default
    try:
        result=float(value)
        return result if math.isfinite(result) else default
    except (TypeError,ValueError):return default


def bounded(value,low=0,high=100):
    result=finite(value)
    return round(min(high,max(low,result)),4) if result is not None else None


def public_row(symbol,timeframe,payload,now):
    """A current, geometric plan is distinct from an eligible recommendation."""
    engine=payload.get('engine') or {}
    candidate=engine.get('candidate') or {}
    ml=engine.get('ml') or {}
    quote=payload.get('quote') or {}
    side=candidate.get('side') if candidate.get('side') in {'LONG','SHORT'} else None
    code=engine.get('reason') if engine.get('reason') in REASONS else engine.get('state')
    reason=code if code in REASONS else 'analysis_unavailable'
    if reason=='ready' and engine.get('state')!='ready':reason='analysis_unavailable'
    row={"symbol":symbol,"asset":symbol.split(':')[-1].removesuffix('USDT'),
         "analysis_scope":"screening","entry_authority":False,"entry_review_required":True,
         "timeframe":timeframe,"side":side,"state":"unavailable","reason":reason,
         "checked_at":now,"valid_until":now,"rank_score":bounded(candidate.get('score')),
         "technical_score":bounded(candidate.get('technical_score',candidate.get('condition_score'))),
         "ml":{"available":ml.get('available') is True,"approved":ml.get('approved') is True,
             "side":ml.get('signal') if ml.get('signal') in {'LONG','SHORT','WAIT'} else 'WAIT',
             "confidence":bounded(ml.get('confidence'),0,1),
             "training_samples":bounded(ml.get('training_samples'),0,1_000_000),
             "validation_samples":bounded((ml.get('validation') or {}).get('samples'),0,1_000_000),
             "balanced_accuracy":bounded((ml.get('validation') or {}).get('balanced_accuracy'),0,1),
             "horizon_bars":bounded(ml.get('prediction_horizon_bars'),1,100)},
         "plan":None,"provider":PROVIDERS.get(quote.get('provider_key'),''),
         "provider_key":quote.get("provider_key") if quote.get("provider_key") in PROVIDERS else None,
         "chart_symbol":symbol,"current_price":finite(quote.get('price')),
         "quote_received_at":finite(quote.get('received_at')),
         "cost_bps":bounded((candidate.get('entry_diagnostics') or {}).get('cost_bps'),0,10000)}
    if not candidate:return row
    if candidate.get('symbol')!=symbol or str(candidate.get('timeframe'))!=timeframe:
        row['reason']='invalid_market_identity';return row
    prices={key:finite(candidate.get(key)) for key in ('entry','stop','tp1','tp2','tp3')}
    if side is None or not all(value is not None and value>0 for value in prices.values()):
        row['reason']='invalid_signal_geometry';return row
    entry,stop=prices['entry'],prices['stop']
    geometry=(stop<entry<prices['tp1']<=prices['tp2']<=prices['tp3']) if side=='LONG' else (stop>entry>prices['tp1']>=prices['tp2']>=prices['tp3'])
    if not geometry:row['reason']='invalid_signal_geometry';return row
    price,received=row['current_price'],row['quote_received_at']
    candle_time=finite(quote.get('candle_time'))
    seconds=TIMEFRAME_SECONDS[timeframe]
    if not (engine.get('exact') is True and candidate.get('data_exact') is True
            and quote.get('direct') is True and row['provider'] and price is not None and price>0
            and received is not None and 0<=now-received<=30
            and candle_time is not None and 0<=now-candle_time<seconds+120):
        row['reason']='untrusted_market_data';return row
    signal_time=finite(candidate.get('signal_time'))
    if signal_time is None or not 0<=now-signal_time<seconds*2:
        row['reason']='entry_expired';return row
    row['valid_until']=min(received+SNAPSHOT_TTL,signal_time+seconds*2)
    row['signal_time']=signal_time
    row['chart_symbol']=quote['provider_key']+':'+symbol.split(':')[-1]
    risk=abs(entry-stop)
    # Follow the same 0.35R late-entry guard as the dashboard, and also reject
    # plans whose stop has already been crossed at the sampled current price.
    direction_move=price-entry if side=='LONG' else entry-price
    if (price<=stop if side=='LONG' else price>=stop):
        row['reason']='stop_already_crossed';return row
    if direction_move/risk>.35:
        row['reason']='entry_moved';return row
    row['plan']={**prices,'stop_policy':(candidate.get('entry_diagnostics') or {}).get('stop_policy'),'rr1':round(abs(prices['tp1']-entry)/risk,2),
                 'rr2':round(abs(prices['tp2']-entry)/risk,2),'rr3':round(abs(prices['tp3']-entry)/risk,2)}
    row['state']='watch'
    if engine.get('active_signal_id'):
        row['reason']='active_signal_in_progress';return row
    screening_ready=(engine.get('analysis_scope')=='screening'
                     and engine.get('entry_authority') is False
                     and engine.get('screening_eligible') is True
                     and engine.get('state')=='no_setup' and reason=='entry_review_not_requested')
    if not screening_ready and (engine.get('state')!='ready' or reason!='ready'):return row
    from entry_validation import approved_entry_model
    trade_path=(engine.get('entry_model') or {}).get('basis')=='trade_outcome'
    if trade_path and not approved_entry_model(engine):row['reason']='trade_entry_candidate_rejected';return row
    if not trade_path:
        if ml.get('available') is not True:row['reason']='ai_model_unavailable';return row
        if ml.get('signal')!=side:row['reason']='ai_direction_disagreement';return row
        if ml.get('approved') is not True:row['reason']='ai_validation_gate';return row
    if row['rank_score'] is None or (not trade_path and row['ml']['confidence'] is None):
        row['reason']='analysis_unavailable';return row
    row.update(state='eligible',reason='screening_prequalified' if screening_ready else 'ready')
    return row


class RecommendationScanner:
    def __init__(self,analyze,context=lambda:'',*,clock=time.time,monotonic=time.monotonic,
                 cooldown=SCAN_COOLDOWN,budget=SCAN_BUDGET,launcher=None,evidence=None,reviewer=None):
        self.analyze,self.context=analyze,context
        self.evidence,self.reviewer=evidence,reviewer
        self.clock,self.monotonic=clock,monotonic
        self.cooldown,self.budget=cooldown,budget
        self.launcher=launcher or self._launch
        self.lock=threading.RLock()
        self.runs={};self.running=None;self.next_scan=0;self.rotation=0

    @staticmethod
    def _launch(fn):
        worker=threading.Thread(target=fn,name='arash-recommendations',daemon=True)
        worker.start()

    def start(self,timeframe,*,external_ai=False,actor=None,language="fa"):
        if timeframe not in SCAN_TIMEFRAMES:raise ValueError('invalid_timeframe')
        with self.lock:
            now=self.clock()
            if self.running:
                result=self.snapshot(timeframe);result['error']='scan_busy'
                return result,409
            if now<self.next_scan:
                result=self.snapshot(timeframe);result['error']='scan_cooldown'
                return result,429
            identity=self.context()
            offset=self.rotation
            symbols=SCAN_SYMBOLS[offset:]+SCAN_SYMBOLS[:offset]
            job={'id':uuid.uuid4().hex,'timeframe':timeframe,'status':'running','started_at':now,
                 'finished_at':None,'examined':0,'total':len(symbols),'rows':[],
                 'identity':identity,'active_asset':None,'stop_reason':None,
                 'external_ai_requested':bool(external_ai),'actor':actor,'language':language,'sources':[],
                 'external_reviews':0}
            self.runs[timeframe]=job;self.running=job
            self.next_scan=now+self.cooldown
            try:self.launcher(lambda:self._run(job,symbols))
            except Exception:
                self.running=None;job.update(status='failed',stop_reason='worker_unavailable',finished_at=self.clock())
                result=self.snapshot(timeframe);result['error']='scan_unavailable';return result,503
            return self.snapshot(timeframe),202

    def _run(self,job,symbols):
        started=self.monotonic()
        try:
            for symbol in symbols:
                if self.context()!=job['identity']:
                    with self.lock:job.update(status='cancelled',stop_reason='settings_changed',rows=[])
                    break
                if self.monotonic()-started>=self.budget:
                    with self.lock:job.update(status='partial',stop_reason='time_budget')
                    break
                with self.lock:job['active_asset']=symbol.split(':')[-1].removesuffix('USDT')
                try:
                    bundle=self.evidence.prepare() if self.evidence else None
                    precheck=self.evidence.precheck(symbol,bundle) if self.evidence else None
                    if precheck:
                        row=public_row(symbol,job['timeframe'],{'engine':{}},self.clock())
                        row['reason']=precheck
                    else:
                        row=public_row(symbol,job['timeframe'],self.analyze(symbol,job['timeframe']),self.clock())
                    if self.evidence:
                        bundle=self.evidence.prepare()
                        row=self.evidence.apply(row,bundle)
                        with self.lock:job['sources']=bundle['sources']
                    if job['external_ai_requested'] and row['state']=='eligible':
                        row.update(state='watch',reason='external_ai_pending')
                        row['external_ai']={'status':'pending','called':False}
                except Exception:row=public_row(symbol,job['timeframe'],{'engine':{'state':'analysis_unavailable'}},self.clock())
                with self.lock:
                    if self.context()!=job['identity']:
                        job.update(status='cancelled',stop_reason='settings_changed',rows=[]);break
                    job['rows'].append(row);job['examined']+=1
            if job['external_ai_requested'] and job['status'] not in {'cancelled','failed'}:
                ordered=sorted((row for row in job['rows'] if row['reason']=='external_ai_pending'),
                    key=lambda row:-(row['rank_score'] or 0))
                for row in ordered[:5]:
                    if self.context()!=job['identity']:
                        with self.lock:job.update(status='cancelled',stop_reason='settings_changed',rows=[])
                        break
                    if self.monotonic()-started+35>=self.budget or self.clock()+35>=row['valid_until']:
                        with self.lock:row.update(state='watch',reason='external_ai_not_reviewed')
                        continue
                    with self.lock:job['active_asset']=row['asset']
                    try:
                        review=self.reviewer(copy.deepcopy(row),job['actor'],job['language']) if self.reviewer else {'status':'disabled','called':False}
                    except Exception:review={'status':'unavailable','called':False}
                    with self.lock:
                        row['external_ai']=review;job['external_reviews']+=int(review.get('called') is True)
                        if review.get('status')=='reviewed' and review.get('decision')=='APPROVE':
                            row.update(state='eligible',reason='ready')
                        else:
                            row.update(state='watch',reason='external_ai_rejected' if review.get('decision')=='REJECT' else 'external_ai_caution' if review.get('decision')=='CAUTION' else 'external_ai_unavailable')
                for row in ordered[5:]:
                    with self.lock:row.update(reason='external_ai_not_reviewed')
            with self.lock:
                if job['status']=='running':job['status']='complete'
        except Exception:
            with self.lock:job.update(status='failed',stop_reason='analysis_unavailable')
        finally:
            with self.lock:
                job['finished_at']=self.clock();job['active_asset']=None
                # A limited run resumes with previously unexamined assets next time.
                self.rotation=(self.rotation+job['examined'])%len(SCAN_SYMBOLS)
                if self.running is job:self.running=None

    def snapshot(self,timeframe):
        if timeframe not in SCAN_TIMEFRAMES:raise ValueError('invalid_timeframe')
        with self.lock:
            now=self.clock();job=self.runs.get(timeframe)
            common={'timeframe':timeframe,'server_time':now,'next_scan_at':self.next_scan,
                'analysis_scope':'screening','entry_authority':False,'entry_review_required':True,
                'busy':bool(self.running),'active_timeframe':self.running['timeframe'] if self.running else None,
                'universe':[symbol.split(':')[-1] for symbol in SCAN_SYMBOLS],
                'recommendations':[],'watchlist':[],'diagnostics':[],
                'local_ml':True,'external_ai_called':False,'external_ai_requested':False,'sources':[],'universe_type':'curated_meme_coins','max_recommendations':5,'profitability_guaranteed':False}
            if not job:return {**common,'status':'idle','examined':0,'total':len(SCAN_SYMBOLS)}
            public={key:job[key] for key in ('id','status','started_at','finished_at','examined','total','active_asset','stop_reason')}
            if self.context()!=job['identity']:
                return {**common,**public,'status':'cancelled','stop_reason':'settings_changed'}
            rows=copy.deepcopy(job['rows'])
            common.update(sources=copy.deepcopy(job['sources']),external_ai_requested=job['external_ai_requested'],external_ai_called=job['external_reviews']>0)
        for row in rows:
            if row['plan'] and now>=row['valid_until']:
                row.update(state='expired',reason='snapshot_expired')
        ranking=lambda row: (-(row['rank_score'] if row['rank_score'] is not None else -1),row['asset'])
        eligible=sorted((r for r in rows if r['state']=='eligible'),key=ranking)
        watch=sorted((r for r in rows if r['state']=='watch'),key=ranking)
        return {**common,**public,'eligible_count':len(eligible),'recommendations':eligible[:5],
            'watchlist':watch[:5], 'diagnostics':[{'asset':r['asset'],'state':r['state'],'reason':r['reason']} for r in rows]}
