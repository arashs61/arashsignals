"""Price-return model competition with chronological selection, calibration and audit.
Intervals are empirical and marginal per horizon, never a trading success rate.
"""
import hashlib
import json
import math
import threading
from collections import OrderedDict
import numpy as np
from sklearn.ensemble import ExtraTreesRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from timeframes import TIMEFRAME_SECONDS, normalize_timeframe

CACHE=OrderedDict()
LOCK=threading.Lock()
VERSION='price_competition_v42_exact_interval'


def prepare(candles,horizon,*,timeframe_seconds=None):
    closes=np.asarray([float(c['close']) for c in candles]);x=[];indices=[]
    for i in range(24,len(candles)):
        c=candles[i];window=closes[i-24:i+1];r=np.diff(np.log(window))
        volume=np.asarray([max(0,float(z.get('volume') or 0)) for z in candles[i-24:i+1]])
        hour=(int(c['time'])%86400)/86400*2*np.pi
        row=[np.log(closes[i]/closes[i-k]) for k in (1,3,6,12,24)]
        row += [float(r.std()),float(np.mean(abs(r))),float((float(c['high'])-float(c['low']))/closes[i]),
                float((closes[i]-float(c['open']))/closes[i]),float(closes[i]/window.mean()-1),
                float(volume[-1]/max(volume.mean(),1)),float(np.sin(hour)),float(np.cos(hour))]
        x.append(row);indices.append(i)
    idx=np.asarray(indices);x=np.asarray(x);known=idx+horizon<len(closes)
    latest=x[-1:]
    if timeframe_seconds is not None:
        times=np.asarray([int(c['time']) for c in candles])
        # Both feature and target windows refer to exact candle intervals.
        # A missing minute must not turn a 3m label into a 4m label, and a
        # weekend must not silently become one bar in a fixed-horizon model.
        breaks=np.concatenate(([0],np.cumsum(np.diff(times)!=timeframe_seconds)))
        feature_ok=breaks[idx]==breaks[idx-24]
        target_ok=np.zeros(len(idx),dtype=bool)
        target_ok[known]=breaks[idx[known]+horizon]==breaks[idx[known]]
        known &= feature_ok & target_ok
        if not feature_ok[-1]:latest=np.empty((0,x.shape[1]))
    y=np.log(closes[idx[known]+horizon]/closes[idx[known]])
    return x[known],y,latest,idx[known]


def evaluate_horizon(candles,horizon,cost_bps,*,timeframe_seconds=None):
    x,y,latest,indices=prepare(candles,horizon,timeframe_seconds=timeframe_seconds);n=len(y)
    timing={'horizon_seconds':horizon*timeframe_seconds,
            'label_timing':'consecutive_timeframe_intervals_only'} if timeframe_seconds else {}
    if not len(latest):
        return {'horizon_bars':horizon,'available':False,'reason':'latest_features_unavailable',**timing}
    train=int(n*.50);dev=int(n*.68);cal=int(n*.84)
    # Label horizons must end before the next partition begins.
    train_end=train-horizon;dev_end=dev-horizon;cal_end=cal-horizon
    if train_end<160 or min(dev_end-train,cal_end-dev,n-cal)<25:
        return {'horizon_bars':horizon,'available':False,'reason':'insufficient_history',**timing}
    ridge=make_pipeline(StandardScaler(),Ridge(alpha=10)).fit(x[:train_end],y[:train_end])
    trees=ExtraTreesRegressor(n_estimators=64,max_depth=6,min_samples_leaf=12,max_features=.8,n_jobs=1,random_state=2601).fit(x[:train_end],y[:train_end])
    def predict(features):
        a=ridge.predict(features);b=trees.predict(features)
        return {'unchanged':np.zeros(len(features)), 'momentum':np.clip(features[:,2]*horizon/6,-.15,.15),
                'ridge':a,'extra_trees':b,'blend':(a+b)/2}
    predictions=predict(x)
    board=[{'model':name,'development_mae_bps':float(np.mean(abs(p[train:dev_end]-y[train:dev_end]))*10000)} for name,p in predictions.items()]
    chosen=min(board,key=lambda a:(a['development_mae_bps'],a['model']))['model'];p=predictions[chosen]
    # Non-overlapping calibration and audit horizons; no test-based model choice.
    calibration=np.arange(dev,cal_end,horizon);audit=np.arange(cal,n,horizon)
    residual=abs(y[calibration]-p[calibration]);rank=min(len(residual),math.ceil((len(residual)+1)*.90))
    radius=float(np.sort(residual)[rank-1]);error=abs(y[audit]-p[audit]);base=abs(y[audit])
    predicted=float(predict(latest)[chosen][0]);close=float(candles[-1]['close'])
    active=abs(p[audit])>cost_bps/10000
    net=np.sign(p[audit][active])*np.expm1(y[audit][active])-cost_bps/10000
    coverage=float(np.mean(error<=radius));mae=float(error.mean());baseline=float(base.mean())
    sufficient=len(audit)>=30 and len(calibration)>=30
    supported=bool(sufficient and chosen!='unchanged' and mae<baseline*.98 and coverage>=.80 and len(net)>=20 and float(net.mean())>0)
    return {'available':True,'horizon_bars':horizon,**timing,'model':chosen,'point_price':close*math.exp(predicted),
            'low':close*math.exp(predicted-radius),'high':close*math.exp(predicted+radius),'return_pct':100*math.expm1(predicted),
            'nominal_interval':.90,'calibration_samples':len(calibration),'audit_samples':len(audit),
            'observed_coverage':coverage,'mae_bps':mae*10000,'baseline_mae_bps':baseline*10000,
            'direction_accuracy':float(np.mean(np.sign(p[audit][active])==np.sign(y[audit][active]))) if active.any() else None,
            'direction_samples':int(active.sum()),'net_return_proxy_bps':float(net.mean()*10000) if len(net) else None,
            'validated_for_research_use':supported,'guaranteed':False,'leaderboard':board,
            'split':{'train_last_origin':int(indices[train_end-1]),'development_first_origin':int(indices[train]),
                     'calibration_first_origin':int(indices[dev]),'audit_first_origin':int(indices[cal]),'purge_bars':horizon},
            'note':'Fixed-horizon return proxy, not TP/SL backtest. Interval coverage is empirical, not guaranteed.'}


def forecast(candles,symbol,timeframe,cost_bps=10):
    data=candles[-1400:]
    if len(data)<400:return {'available':False,'reason':'insufficient_history','required_bars':400,'received_bars':len(data)}
    try:
        timeframe=normalize_timeframe(timeframe);seconds=TIMEFRAME_SECONDS[timeframe]
        costs=float(cost_bps)
        if not math.isfinite(costs) or costs<0:raise ValueError()
        for c in data:
            prices=[float(c[k]) for k in ('open','high','low','close')]
            if not all(math.isfinite(v) and v>0 for v in prices) or not prices[2]<=min(prices[0],prices[3])<=max(prices[0],prices[3])<=prices[1]:raise ValueError()
        times=[int(c['time']) for c in data]
        if any(float(c['time'])!=stamp or stamp<0 for c,stamp in zip(data,times)):raise ValueError()
        if any(b<=a for a,b in zip(times,times[1:])):raise ValueError()
        if any(b-a!=seconds for a,b in zip(times[-25:],times[-24:])):
            return {'available':False,'reason':'latest_features_unavailable','required_contiguous_bars':25}
        digest=hashlib.sha256(json.dumps([VERSION,symbol,timeframe,costs,data],sort_keys=True,allow_nan=False).encode()).hexdigest()
    except (KeyError,ValueError,TypeError,OverflowError):return {'available':False,'reason':'invalid_candles'}
    with LOCK:
        if digest in CACHE:return json.loads(CACHE[digest])
        horizons=[evaluate_horizon(data,h,costs,timeframe_seconds=seconds) for h in (3,6)]
        result={'available':True,'version':VERSION,'symbol':symbol,'timeframe':timeframe,'as_of_bar':times[-1],
                'input_bars':len(data),'horizons':horizons,'role':'research_evidence_not_entry_permission',
                'factor_coverage':{'price_volume_volatility':'included','news':'separate_live_risk_filter',
                 'funding_open_interest':'not_connected','order_book':'not_connected','on_chain':'not_connected',
                 'future_macro_calendar':'not_connected','kronos':'separate_base6_forward_research','chronos':'not_installed'}}
        CACHE[digest]=json.dumps(result,allow_nan=False)
        while len(CACHE)>48:CACHE.popitem(last=False)
        return json.loads(CACHE[digest])
