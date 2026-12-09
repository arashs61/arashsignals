"""Bounded public-candle coordinator for the locked Base six-bar study."""
import copy
import hashlib
import json
from pathlib import Path
import threading
import time
from evidence_lab import digest,budget_receipt
from execution_costs import cost_breakdown
from forward_comparison import CRITERIA
from kronos_service import KronosService,REVISION,MODEL_REVISION,TOKENIZER_REVISION,study_identity
from price_forecast import forecast,VERSION as CONTROL_VERSION

SYMBOL='BINANCE:ETHUSDT'
FRAMES=('30','60')
CANDLE_SETTLE_SECONDS=20

class ForwardRuntime:
    def __init__(self,core,lab,*,enabled=False,clock=time.time):
        self.core,self.lab,self.enabled,self.clock=core,lab,enabled,clock
        self.jobs=KronosService(core.DB_PATH.parent/'forward_spool',enabled=enabled)
        self.stop=core.TRACKER_STOP
        self.guard=threading.RLock();self.thread=None;self.cache={};self.data_cache={}
        self.status={'enabled':enabled,'state':'starting' if enabled else 'disabled',
                     'entry_authority':False,'paid_api_calls':0,'last_tick':None,'markets':{}}

    def state(self):
        with self.guard:return copy.deepcopy(self.status)

    def _protocol(self,frame,provider,source_id,profile):
        # The planning cost is frozen for this protocol. Quote fluctuations
        # remain context evidence, never reasons to restart a future study.
        receipt=budget_receipt(cost_breakdown(None,{'symbol':SYMBOL,'timeframe':frame,'provider':provider,'source_id':source_id},
            profile,fallback_bps=self.core.configured_engine_cost_bps(),now=self.clock()),profile)
        identity=study_identity()
        return {'symbol':SYMBOL,'timeframe':frame,'provider':provider,'source_id':source_id,
            'control_revision':CONTROL_VERSION,'challenger_revision':REVISION,
            'model_revision':MODEL_REVISION,'tokenizer_revision':TOKENIZER_REVISION,
            'model_sha256':identity['model_sha256'],'tokenizer_sha256':identity['tokenizer_sha256'],
            'challenger_config_digest':identity['config_digest'],
            'cost_profile_digest':receipt['profile_digest'],'cost_bps':receipt['model_budget_bps'],
            # UI/account-only releases cannot restart this sealed price study.
            # Its actual predictor, collection and evaluation recipes can.
            'recipe_id':digest({'control_source':hashlib.sha256((Path(__file__).parent/'price_forecast.py').read_bytes()).hexdigest(),
                'study_code':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
                'evaluation_code':hashlib.sha256((Path(__file__).parent/'forward_comparison.py').read_bytes()).hexdigest(),
                'identity':identity}),
            'criteria':dict(CRITERIA)}

    def tick_once(self):
        if not self.enabled:return self.state()
        moment=self.clock();config=self.core.get_market_data_config();profile=self.lab.settings.read()
        markets={}
        for frame in FRAMES:
            try:
                seconds=int(frame)*60
                boundary=int(moment)//seconds*seconds
                settled_at=boundary+CANDLE_SETTLE_SECONDS
                if moment<settled_at:
                    markets[frame]={'state':'waiting_candle_settlement','entry_authority':False}
                    continue
                # Current deployment uses KuCoin Spot as its exact ETH source.
                # No other venue can silently label this locked study.
                provider='KUCOIN'
                source_id=self.core.history_source_id(SYMBOL,frame,provider,config)
                retained=self.data_cache.get(frame)
                if retained and retained['source_id']==source_id and moment<retained['valid_until']:
                    raw=retained['raw'];bars=retained['bars']
                else:
                    # The closed-history cache can hold a fetch made during
                    # settlement. The normal loader refreshes that snapshot.
                    with self.core.DATA_ROUTER.pin(provider):
                        raw=self.core.DATA_ROUTER.load(SYMBOL,frame,config,minimum_closed=1400)
                    bars=self.core.closed_candles(raw.get('candles') or [],frame,moment)
                if raw.get('provider_key')!=provider or raw.get('usable_for_signal') is not True:
                    raise ValueError('study_exact_source_unavailable')
                if len(bars)<400:raise ValueError('study_history_insufficient')
                last=int(bars[-1]['time']);origin=last+seconds
                if not origin<=moment<origin+seconds:raise ValueError('study_closed_candle_stale')
                if raw.get('history_source_id')!=source_id:raise ValueError('study_source_identity_changed')
                if raw.get('requested_at',0)<settled_at:
                    markets[frame]={'state':'waiting_candle_settlement','entry_authority':False}
                    continue
                self.data_cache[frame]={'source_id':source_id,'raw':raw,'bars':bars,'valid_until':origin+seconds}
                context={'symbol':SYMBOL,'timeframe':frame,'provider':provider,'source_id':source_id}
                cached=self.cache.get(frame)
                data_key=(last,source_id,digest(bars[-256:]))
                if cached is None or cached.get('data_key')!=data_key:
                    self.lab.forward.advance(context,bars,now=moment)
                if self.lab.settings.state()=='invalid':raise ValueError('invalid_execution_profile')
                protocol=self._protocol(frame,provider,source_id,profile)
                cohort=self.lab.forward.ensure_protocol(protocol,now=moment)
                key=(last,source_id,cohort['cohort_id'],digest(bars[-256:]))
                eligible=origin>=cohort['scheduled_start'] and (origin-cohort['scheduled_start'])%(seconds*6)==0
                if not eligible:
                    self.cache[frame]={'key':key,'data_key':data_key,'control':None}
                    markets[frame]={'state':'waiting_scheduled_origin','cohort_id':cohort['cohort_id'],
                        'scheduled_start':cohort['scheduled_start'],'last_closed_time':last,'entry_authority':False}
                    continue
                if cached is None or cached['key']!=key or cached.get('control') is None:
                    control=forecast(bars,SYMBOL,frame,protocol['cost_bps'])
                    self.cache[frame]={'key':key,'data_key':data_key,'control':copy.deepcopy(control)}
                else:control=cached['control']
                # Freeze the control before any asynchronous challenger result.
                status={'forward_protocol':protocol,'exact':True,'sources_consistent':True,
                    'provider_key':provider,'source_id':source_id,'recipe_id':protocol['recipe_id'],
                    'policy':{'round_trip_cost_bps':protocol['cost_bps']},'last_closed_time':last}
                self.lab.forward.observe(status,bars,control,None,now=self.clock())
                challenger=self.jobs.request(bars,SYMBOL,frame,provider,source_id,protocol['cost_bps'],exact=True,now=self.clock())
                receipt=self.lab.forward.observe(status,bars,control,challenger,now=self.clock())
                markets[frame]={'state':challenger.get('state'),'reason':challenger.get('reason'),
                    'cohort_id':cohort['cohort_id'],'origin':origin,'receipt':receipt,'entry_authority':False}
            except Exception as error:
                code=str(error)
                if not code or len(code)>90 or not all(c.islower() or c=='_' for c in code):code='study_collection_unavailable'
                markets[frame]={'state':'unavailable','reason':code,'entry_authority':False}
        with self.guard:self.status.update(state='collecting',last_tick=moment,markets=markets)
        return self.state()

    def _worker(self):
        while not self.stop.is_set():
            try:self.tick_once()
            except Exception:
                with self.guard:self.status.update(state='unavailable',last_error='study_worker_unavailable')
            self.stop.wait(30)

    def start(self):
        if self.enabled and not (self.thread and self.thread.is_alive()):
            self.thread=threading.Thread(target=self._worker,name='arash-base-forward',daemon=True)
            self.thread.start()
        return self.thread
