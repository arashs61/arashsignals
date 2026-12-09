"""Predeclared paired direction-window experiment; no entry or promotion authority."""
from dataclasses import replace
import hashlib
import json
import math
import numpy as np
from sklearn.metrics import log_loss
import ml_engine as ml
from model_selection import model_probabilities, temper, wilson
from trade_archive import source_context, validate_closed_bars, data_fingerprint
from timeframes import TIMEFRAME_SECONDS

REVISION='direction_windows_5000_12000_outer3x500_v43'
WINDOWS=(5000,12000)
FOLDS=3
BLOCK=500


def _metrics(probabilities,labels,returns,reference,independent,config):
    p=np.asarray(probabilities);y=np.asarray(labels,dtype=int);r=np.asarray(returns)
    pred=p.argmax(axis=1);confidence=p.max(axis=1)
    selected=np.asarray(independent,dtype=bool)&(pred!=1)&(confidence>=config.min_confidence)&(abs(p[:,2]-p[:,0])>=.075)
    n=int(selected.sum());wins=int((pred[selected]==y[selected]).sum())
    direction=np.where(pred==2,1.,np.where(pred==0,-1.,0.))
    net=direction*r-config.round_trip_cost_bps/10000
    lower,upper=wilson(wins,n)
    return {'origins':len(y),'independent_directional_predictions':n,'wins':wins,
      'directional_accuracy':wins/n if n else None,'directional_lower_95':lower,'directional_upper_95':upper,
      'log_loss':float(log_loss(y,p,labels=[0,1,2])),
      'reference_log_loss':float(log_loss(y,reference,labels=[0,1,2])),
      'brier_multiclass':float(np.mean(np.sum((p-np.eye(3)[y])**2,axis=1))),
      'net_return_proxy_bps':float(net[selected].mean()*10000) if n else None,
      'double_cost_net_proxy_bps':float((net[selected]-config.round_trip_cost_bps/10000).mean()*10000) if n else None,
      'selection_coverage':n/int(np.asarray(independent).sum()),
      'opportunity_net_proxy_bps':float(np.where(selected,net,0).mean()*10000),
      'native_direction_quality_diagnostic':n>=50 and lower>=.8 and bool(n) and float(net[selected].mean())>0}


def fit_fold(rows,cutoff,block,window,config):
    """Fit/choose only before cutoff; later rows supply audit outcomes, never fits."""
    if cutoff<window or cutoff+block+config.horizon>len(rows):raise ValueError('insufficient_outer_history')
    history=rows[cutoff-window:cutoff]
    train=ml._feature_frame(history,replace(config,max_train_rows=window))
    usable=train[list(ml.FEATURE_NAMES)].notna().all(axis=1)&train.future_return.notna()
    training=train.loc[usable]
    if len(training)<260 or set(training.target.unique())!={0,1,2}:raise ValueError('insufficient_training_classes')
    x=training[list(ml.FEATURE_NAMES)].to_numpy(float);y=training.target.to_numpy(int);returns=training.future_return.to_numpy(float)
    inner=ml._walk_forward(x,y,returns,config)
    selected=inner['selection'];primary,logistic=ml._fit_pair(x,y,4242,compact=True)
    # Features are causal; append only to obtain already-frozen audit origins and labels.
    combined=ml._feature_frame(rows[cutoff-window:cutoff+block+config.horizon],replace(config,max_train_rows=window))
    audit=combined.iloc[window:window+block]
    if not audit[list(ml.FEATURE_NAMES)].notna().all(axis=None) or audit.future_return.isna().any():raise ValueError('audit_feature_or_label_gap')
    probabilities=temper(model_probabilities(primary,logistic,audit[list(ml.FEATURE_NAMES)].to_numpy(float),
        ml._probability_matrix,training_labels=y)[selected['model']],selected['temperature'])
    prior=np.bincount(y,minlength=3)+1;prior=prior/prior.sum()
    reference=np.tile(prior,(block,1))
    # Preserve one schedule across adjacent outer folds; resetting at every
    # 500-bar boundary would overlap horizons when 500 % horizon != 0.
    independent=(np.arange(block)+cutoff-max(WINDOWS))%config.horizon==0
    boundary=int(rows[cutoff]['time'])
    return {'probabilities':probabilities,'labels':audit.target.to_numpy(int),'returns':audit.future_return.to_numpy(float),
      'reference':reference,'independent':independent,
      'report':{'cutoff_open_time':boundary,'audit_first_origin':int(audit.iloc[0].time),
        'audit_last_origin':int(audit.iloc[-1].time),'training_raw_bars':window,'training_labels':len(y),
        'last_training_origin':int(training.iloc[-1].time),
        'last_training_label_known_at':int(training.iloc[-1].time)+(config.horizon+1)*config.timeframe_seconds,
        'selected_model':selected['model'],'temperature':selected['temperature'],
        'train_class_counts':np.bincount(y,minlength=3).tolist()}}


def compare_direction(candles,*,context,as_of,cost_bps=10.,cancelled=None):
    ctx=source_context(context);config=ml._config(ctx['timeframe'],cost_bps)
    result={'revision':REVISION,'context':ctx,'mode':'shadow','entry_authority':False,'live_promotion':False,
      'available':False,'reason':'insufficient_outer_history','round_trip_cost_bps':float(cost_bps),
      'protocol':{'windows':list(WINDOWS),'outer_folds':FOLDS,'audit_bars_per_fold':BLOCK,
        'same_outer_origins':True,'horizon_bars':config.horizon,'one_changed_variable':'training_window',
        'selection':'training_prefix_inner_temporal_selection_only','threshold_tuning_on_outer_audit':False},
      'limitations':['Historical price direction after cost threshold, not TP/SL trade Win Rate.',
        'Historical receipts, news, external AI and execution are not replayed.',
        'Historical comparisons are exploratory; promotion requires new independent Forward evidence.']}
    if ctx['timeframe'] not in {'1','5','15'}:result['reason']='experiment_scope_1_5_15';return result
    rows=validate_closed_bars(candles,ctx,now=as_of)
    needed=max(WINDOWS)+FOLDS*BLOCK+config.horizon
    result.update(received_bars=len(rows),required_bars=needed,input_fingerprint=data_fingerprint(rows))
    if len(rows)<needed:return result
    rows=rows[-needed:];seconds=TIMEFRAME_SECONDS[ctx['timeframe']]
    if any(b['time']-a['time']!=seconds for a,b in zip(rows,rows[1:])):result['reason']='noncontiguous_experiment_history';return result
    arms={}
    for window in WINDOWS:
        fits=[]
        for fold in range(FOLDS):
            if cancelled and cancelled():raise ValueError('research_cancelled')
            cutoff=max(WINDOWS)+fold*BLOCK
            try:fit=fit_fold(rows,cutoff,BLOCK,window,config)
            except (ValueError,KeyError) as exc:
                result['reason']='experiment_fit_unavailable';result['detail_code']=str(exc)[:80];return result
            fit['report']['metrics']=_metrics(*(fit[k] for k in ('probabilities','labels','returns','reference','independent')),config)
            fits.append(fit)
        joined={key:np.concatenate([f[key] for f in fits]) for key in ('probabilities','labels','returns','reference','independent')}
        arms[str(window)]={'folds':[f['report'] for f in fits],
          'metrics':_metrics(*(joined[k] for k in ('probabilities','labels','returns','reference','independent')),config)}
    base,challenger=(arms[str(w)]['metrics'] for w in WINDOWS)
    result.update(available=True,reason='paired_outer_audit_completed_exploratory',arms=arms,
      paired={'log_loss_delta_challenger_minus_baseline':challenger['log_loss']-base['log_loss'],
        'brier_delta_challenger_minus_baseline':challenger['brier_multiclass']-base['brier_multiclass'],
        'opportunity_net_proxy_delta_bps':challenger['opportunity_net_proxy_bps']-base['opportunity_net_proxy_bps'],
        'automatic_winner_selected':False},native_model_unchanged=True)
    return result
