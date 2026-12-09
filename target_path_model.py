"""Frozen-plan TP-before-original-SL research; never an entry or order authority.

Models use decision-time features and qualified terminal labels. Open plans are
censored, not negative labels. Conditional duration concerns successful target
paths only; OHLC provides a containing interval, never an exact touch time.
"""
from collections import Counter
import copy
import hashlib
import json
import math

import numpy as np

from timeframes import TIMEFRAME_SECONDS
from trade_tracker import parse_utc_timestamp
from trade_outcome_model import (FEATURE_NAMES, MAX_AGE_SECONDS, _context,
    _feature_vector, _fit_logistic, _fit_return, _independent, _log_loss,
    _number, _partition, _sigmoid, _timestamp)

REVISION='target_path_v41'
PARTITIONS=('train','development','calibration','audit')
MINIMUM={'train':60,'development':30,'calibration':30,'audit':50,'class':5}
PENALTIES=(.01,.1,1.)
TEMPERATURES=(1.,1.5,2.,3.)
TERMINAL={'STOPPED','TARGET_COMPLETE','TIME_EXIT'}
PRICES=('entry','stop','tp1','tp2','tp3')
PROJECTION='cumulative_minimum_tp_order_v1'


def _seal(value):
    result=copy.deepcopy(value);result.pop('artifact_digest',None)
    result['artifact_digest']=hashlib.sha256(json.dumps(result,sort_keys=True,
        separators=(',',':'),allow_nan=False).encode()).hexdigest()
    return result


def label_path(record):
    """Describe only the production tracker's already-qualified terminal path."""
    result={'revision':REVISION,'eligible':False,'censored':True,
        'reason':'unmatured_outcome','entry_authority':False,'targets':[],
        'same_bar_policy':'stop_first','time_definition':'seconds_from_next_open_to_touching_OHLC_interval',
        'original_stop_fixed':True}
    try:
        context=_context(record.get('context'));candidate=record['candidate']
        seconds=TIMEFRAME_SECONDS[context['timeframe']]
        decision=_timestamp(record['decision_time'])
        prices={key:_number(candidate[key]) for key in PRICES};side=candidate['side']
        e,s,a,b,c=[prices[key] for key in PRICES]
        if min(prices.values())<=0 or not (s<e<a<=b<=c if side=='LONG' else s>e>a>=b>=c if side=='SHORT' else False):
            raise ValueError('invalid_geometry')
        result.update(context=context,plan_binding={**context,**prices,'side':side,'signal_time':decision})
        state=record.get('tracking') or {};status=state.get('status')
        if status not in TERMINAL:
            result.update(reason=record.get('exclusion_reason') or 'unmatured_outcome',
                          censored=status not in {'EXPIRED','INVALIDATED'})
            return result
        result['censored']=False
        if record.get('eligible') is not True or record.get('exclusion_reason') or state.get('ambiguous'):
            result['reason']=record.get('exclusion_reason') or 'ambiguous_outcome'
            return result
        start=parse_utc_timestamp(state.get('entry_hit_at'))
        end=_timestamp(record['label_end_time'])
        closed=parse_utc_timestamp(state.get('closed_at'))
        fill=_number(state.get('entry_fill'))
        hold=candidate.get('max_hold_bars')
        stage=state.get('target_stage')
        if (start!=decision or not closed or end!=closed+seconds or closed<start
                or (closed-start)%seconds or type(hold) is not int or not 1<=hold<=1200
                or closed>=start+hold*seconds or type(stage) is not int or not 0<=stage<=3
                or not (s<fill<a if side=='LONG' else s>fill>a)
                or _timestamp(candidate.get('signal_time'))!=decision
                or candidate.get('symbol')!=context['symbol'] or candidate.get('timeframe')!=context['timeframe']
                or ('max_hold_bars' in state and state['max_hold_bars']!=hold)):
            raise ValueError('invalid_path_entry_or_end')
        targets=[];hit_times=[]
        raw_stop=state.get('stop_hit_at');stop_time=parse_utc_timestamp(raw_stop)
        if raw_stop not in (None,'') and not stop_time:raise ValueError('invalid_stop_time')
        for index in range(1,4):
            raw_hit=state.get(f'tp{index}_hit_at');hit=parse_utc_timestamp(raw_hit)
            if raw_hit not in (None,'') and not hit:raise ValueError('invalid_target_time')
            if hit and (hit<start or hit+seconds>end or (hit-start)%seconds or (stop_time and hit>=stop_time)):
                raise ValueError('invalid_target_time')
            hit_times.append(hit)
            targets.append({'target':index,'hit_before_stop':bool(hit),
                'hit_interval_seconds':{'lower':hit-start,'upper':hit-start+seconds} if hit else None})
        if (sum(bool(hit) for hit in hit_times)!=stage
                or any(hit_times[i] and (not hit_times[i-1] or hit_times[i]<hit_times[i-1]) for i in (1,2))):
            raise ValueError('invalid_target_order')
        if ((status=='TARGET_COMPLETE' and (stage!=3 or hit_times[2]!=closed or stop_time))
                or (status=='STOPPED' and (stage==3 or stop_time!=closed))
                or (status=='TIME_EXIT' and (stage==3 or stop_time or closed!=start+(hold-1)*seconds))):
            raise ValueError('invalid_terminal_path')
        result.update(eligible=True,reason='qualified_terminal_path',entry_fill=fill,
                      entry_open_time=start,label_end_time=end,terminal_status=status,targets=targets)
    except (ValueError,TypeError,KeyError,OverflowError,AttributeError):
        result.update(eligible=False,reason='invalid_path_evidence')
    return result


def _bins(labels, probabilities):
    result=[]
    for index in range(5):
        lower=index/5;upper=(index+1)/5
        mask=(probabilities>=lower)&((probabilities<=upper) if index==4 else (probabilities<upper))
        result.append({'lower':lower,'upper':upper,'samples':int(mask.sum()),
            'mean_probability':float(probabilities[mask].mean()) if mask.any() else None,
            'observed_hit_rate':float(labels[mask].mean()) if mask.any() else None})
    return result


def _project_probabilities(probabilities):
    """Fixed conservative projection: reaching TPn implies reaching TP1..n-1.

    Prefix minima never raise a target probability. The same transformation is
    part of development selection, calibration, audit and serving, not a display
    correction added after measuring model quality.
    """
    values=np.asarray(probabilities,dtype=float)
    return np.minimum.accumulate(values,axis=-1)


def _predict_time(design,coefficients,holds):
    holds=np.asarray(holds,dtype=float)
    return np.expm1(np.clip(design@coefficients,0.,np.log1p(holds)))


def _time_model(group,design,labels,index):
    """Fixed ridge on log OHLC-interval midpoint, conditional on a successful TP."""
    successes={name:np.flatnonzero(labels[name]>0) for name in PARTITIONS}
    counts={name:len(rows) for name,rows in successes.items()}
    evidence={'scope':'conditional_on_target_before_stop_only','exact_hit_time_known':False,
              'selection_uses_audit':False,'successful_samples':counts,'available':False}
    if counts['train']<30 or counts['calibration']<10 or counts['audit']<10:
        return {'available':False,'reason':'insufficient_successful_paths','evidence':evidence}
    def mid(row):
        interval=row['path']['targets'][index]['hit_interval_seconds']
        return (interval['lower']+interval['upper'])/2
    values={name:np.asarray([mid(group[name][i]) for i in successes[name]],dtype=float) for name in PARTITIONS}
    coef=_fit_return(design['train'][successes['train']],np.log1p(values['train']),1.)
    holds=np.asarray([group['audit'][i]['features'][FEATURE_NAMES.index('max_hold_days')]*86400
                      for i in successes['audit']])
    pred=_predict_time(design['audit'][successes['audit']],coef,holds)
    baseline=float(np.median(values['train']))
    mae=float(np.mean(np.abs(pred-values['audit'])))
    base_mae=float(np.mean(np.abs(baseline-values['audit'])))
    # This is a point model, not an unconditional duration distribution or CI.
    evidence.update(available=True,audit_mae_seconds=mae,baseline_mae_seconds=base_mae,
                    validated_for_research_use=mae<base_mae)
    return {'available':True,'reason':'conditional_time_model','coefficients':coef.tolist(),
            'point_target':'log1p_OHLC_interval_midpoint_seconds',
            'baseline_seconds':baseline,'evidence':evidence}


def train_path_models(records, *, context):
    cohort=_context(context);as_of=_timestamp(context.get('as_of'))
    result={'revision':REVISION,'context':cohort,'feature_names':list(FEATURE_NAMES),
        'probability_projection':PROJECTION,
        'trained_as_of':as_of,'available':False,'approved':False,'entry_authority':False,
        'automatic_promotion':False,'reason':'insufficient_qualified_paths','targets':[],
        'evidence':{'minimum_samples':dict(MINIMUM),'partitions':{},'exclusions':{},
            'historical_scope':'price_only_frozen_plan_not_full_live_AI_news_replay',
            'time_estimate_scope':'conditional_on_successful_target_path_only',
            'publication_receipt_proof_from_OHLC':False}}
    if not isinstance(records,(list,tuple)) or len(records)>100000:
        raise ValueError('invalid_path_records')
    pool=[];valid={};seen=set();excluded=Counter()
    for raw in records:
        try:
            if _context(raw.get('context'))!=cohort:raise ValueError('context_mismatch')
            decision=_timestamp(raw.get('decision_time'))
            if decision>=as_of:raise ValueError('decision_not_known')
            identifier=raw.get('id')
            if isinstance(identifier,bool) or not isinstance(identifier,(str,int)) or not str(identifier):
                raise ValueError('duplicate_or_missing_id')
            identifier=str(identifier)
            if identifier in seen:raise ValueError('duplicate_or_missing_id')
            seen.add(identifier)
            # Split boundaries depend on all known decisions, not usable outcomes.
            seconds=TIMEFRAME_SECONDS[cohort['timeframe']]
            try:
                hold=_number((raw.get('features') or {}).get('max_hold_days'))*86400
                if not 0<hold<=1200*seconds:raise ValueError('invalid_hold_feature')
            except (ValueError,TypeError,AttributeError,OverflowError):
                hold=max(10,min(1200,round(72000/seconds)))*seconds
            occupied=decision+int(math.ceil(hold))+3*seconds
            try:
                end=_timestamp(raw.get('label_end_time'))
                if end>decision:occupied=end
            except (ValueError,TypeError,OverflowError):pass
            common={'id':identifier,'decision_time':decision,'label_end_time':occupied}
            pool.append(common)
            path=raw.get('target_path') or {}
            if (raw.get('eligible') is not True or raw.get('exclusion_reason') or path.get('eligible') is not True
                    or path.get('revision')!=REVISION or path.get('censored') is not False):
                raise ValueError('unqualified_or_censored_path')
            # Reconstruct from the frozen tracker instead of trusting custom labels.
            reconstructed=label_path(raw)
            if path!=reconstructed:raise ValueError('path_evidence_mismatch')
            end=_timestamp(path['label_end_time'])
            if end>as_of:raise ValueError('label_not_mature')
            vector=_feature_vector(raw.get('features'))
            feature_hold=vector[FEATURE_NAMES.index('max_hold_days')]*86400
            if (not 0<feature_hold<=1200*seconds or not math.isclose(feature_hold,
                    raw['candidate']['max_hold_bars']*seconds,rel_tol=1e-9,abs_tol=1e-6)):
                raise ValueError('invalid_hold_feature')
            valid[identifier]={**common,'label_end_time':end,'features':vector,'path':path}
        except (ValueError,TypeError,KeyError,AttributeError,OverflowError) as exc:
            excluded[str(exc)[:80] or 'invalid_path_record']+=1
    pool.sort(key=lambda row:(row['decision_time'],row['id']))
    evidence=result['evidence'];evidence.update(input_records=len(records),candidate_count=len(pool),
        qualified_paths=len(valid),exclusions=dict(sorted(excluded.items())))
    if len(pool)<140:return _seal(result)
    n=len(pool);points=(0,int(n*.5),int(n*.7),int(n*.82),n)
    groups={}
    for index,name in enumerate(PARTITIONS):
        common=pool[points[index]:points[index+1]]
        boundary=pool[points[index+1]]['decision_time'] if index<3 else None
        original=[valid[row['id']] for row in common if row['id'] in valid]
        rows,detail=_partition(original,boundary)
        # Every partition uses a nonoverlapping common-pool schedule, including
        # excluded/censored decisions which still occupy their possible horizon.
        common_before=[row for row in common if boundary is None or row['label_end_time']<boundary]
        chosen={common_before[i]['id'] for i in _independent(common_before)}
        groups[name]=[row for row in rows if row['id'] in chosen]
        detail.update(candidate_rows=len(common),nonoverlapping_rows=len(groups[name]),
                      label_end_max=max((row['label_end_time'] for row in groups[name]),default=None),
                      start_decision_time=common[0]['decision_time'],end_decision_time=common[-1]['decision_time'])
        evidence['partitions'][name]=detail
    if any(len(groups[name])<MINIMUM[name] for name in PARTITIONS):
        result['reason']='insufficient_independent_path_partitions';return _seal(result)
    x=np.asarray([r['features'] for r in groups['train']]);mean=x.mean(axis=0);scale=x.std(axis=0)
    scale=np.where(scale>=1e-8,scale,1.)
    design={name:np.column_stack((np.ones(len(rows)),np.clip((np.asarray([r['features'] for r in rows])-mean)/scale,-12,12))) for name,rows in groups.items()}
    result['preprocessing']={'mean':mean.tolist(),'scale':scale.tolist(),'clip':12.}
    fitted=[];development_prefix=np.ones(len(groups['development']))
    for index in range(3):
        labels={name:np.asarray([float(r['path']['targets'][index]['hit_before_stop']) for r in rows]) for name,rows in groups.items()}
        class_counts={name:[int((y==0).sum()),int((y==1).sum())] for name,y in labels.items()}
        target={'target':index+1,'available':False,'validated_for_research_use':False,
                'reason':'insufficient_target_classes','class_counts':class_counts}
        prior=float((labels['train'].sum()+1)/(len(labels['train'])+2))
        intercept=math.log(prior/(1-prior));baseline=np.zeros(len(FEATURE_NAMES)+1);baseline[0]=intercept
        board=[{'family':'constant_baseline','penalty':None,'coef':baseline,
                'development_log_loss':_log_loss(labels['development'],np.minimum(development_prefix,prior))}]
        # Audit class support never affects fitted parameters or selection.
        penalties=PENALTIES if all(min(class_counts[name])>=MINIMUM['class']
                                  for name in PARTITIONS[:-1]) else ()
        for penalty in penalties:
            coef=_fit_logistic(design['train'],labels['train'],penalty)
            board.append({'family':'logistic','penalty':penalty,'coef':coef,
                'development_log_loss':_log_loss(labels['development'],np.minimum(
                    development_prefix,_sigmoid(design['development']@coef)))})
        chosen=min(board,key=lambda row:(row['development_log_loss'],row['family'],row['penalty'] or 0))
        development_prefix=np.minimum(development_prefix,_sigmoid(design['development']@chosen['coef']))
        fitted.append((target,labels,prior,chosen,board))
    calibration_prefix=np.ones(len(groups['calibration']))
    for target,labels,prior,chosen,board in fitted:
        cal_logits=design['calibration']@chosen['coef']
        temperatures=[{'temperature':t,'log_loss':_log_loss(labels['calibration'],
                       np.minimum(calibration_prefix,_sigmoid(cal_logits/t)))} for t in TEMPERATURES]
        temperature=min(temperatures,key=lambda row:(row['log_loss'],row['temperature']))['temperature']
        calibration_prefix=np.minimum(calibration_prefix,_sigmoid(cal_logits/temperature))
        target.update(family=chosen['family'],coefficients=chosen['coef'].tolist(),temperature=temperature,
            training_prior=prior,selection={'development_candidates':[{k:v for k,v in row.items() if k!='coef'} for row in board],
                'calibration_candidates':temperatures,'audit_used_for_selection':False,
                'probability_projection':PROJECTION,'development_temperature':1.})
        result['targets'].append(target)
    projected={name:_project_probabilities(np.column_stack([
        _sigmoid(design[name]@np.asarray(target['coefficients'])/target['temperature'])
        for target in result['targets']])) for name in PARTITIONS}
    for index,(target,labels,prior,chosen,board) in enumerate(fitted):
        p=projected['audit'][:,index];y=labels['audit']
        loss=_log_loss(y,p);base_loss=_log_loss(y,np.full(len(y),prior))
        brier=float(np.mean((p-y)**2));base_brier=float(np.mean((prior-y)**2))
        qualified=all(min(counts)>=MINIMUM['class'] for counts in target['class_counts'].values())
        supported=qualified and chosen['family']=='logistic' and loss<base_loss and brier<=base_brier
        target.update(available=qualified,
            reason='insufficient_target_classes' if not qualified else 'validated_path_research' if supported else 'path_baseline_improvement_unproven',
            validated_for_research_use=supported,
            projected_log_loss={name:_log_loss(labels[name],projected[name][:,index]) for name in PARTITIONS},
            audit={'samples':len(y),'hits':int(y.sum()),'log_loss':loss,'brier':brier,
                   'baseline_log_loss':base_loss,'baseline_brier':base_brier,'calibration_bins':_bins(y,p)},
            conditional_time_model=_time_model(groups,design,labels,index))
    evidence['audit_observations']=[{'id':row['id'],'decision_time':row['decision_time'],
        'label_end_time':row['label_end_time'],'features':row['features'].tolist(),
        'targets':copy.deepcopy(row['path']['targets'])} for row in groups['audit']]
    end=max(row['label_end_time'] for rows in groups.values() for row in rows)
    result.update(available=any(t['available'] for t in result['targets']),reason='path_research_fitted',
                  evaluation_end_time=end,expires_at=min(as_of,end)+MAX_AGE_SECONDS)
    return _seal(result)


def _same_metric(actual,expected):
    if not math.isclose(_number(actual),float(expected),rel_tol=1e-9,abs_tol=1e-10):
        raise ValueError('target_path_metric_mismatch')


def _validate_partitions(artifact):
    parts=artifact['evidence']['partitions']
    if set(parts)!=set(PARTITIONS):raise ValueError('target_path_partitions')
    for name in PARTITIONS:
        part=parts[name]
        counts=[part[key] for key in ('nonoverlapping_rows','rows','candidate_rows')]
        if (any(type(count) is not int for count in counts)
                or not MINIMUM[name]<=counts[0]<=counts[1]<=counts[2]<=100000
                or _timestamp(part['start_decision_time'])>_timestamp(part['end_decision_time'])
                or _timestamp(part['label_end_max'])<=_timestamp(part['start_decision_time'])):
            raise ValueError('target_path_samples')
    for current,following in zip(PARTITIONS,PARTITIONS[1:]):
        if (_timestamp(parts[current]['label_end_max'])>=_timestamp(parts[following]['start_decision_time'])
                or _timestamp(parts[current]['end_decision_time'])>=_timestamp(parts[following]['start_decision_time'])):
            raise ValueError('target_path_label_overlap')
    if _timestamp(parts['audit']['label_end_max'])!=_timestamp(artifact['evaluation_end_time']):
        raise ValueError('target_path_evaluation_end_mismatch')
    return parts


def _audit_arrays(artifact,parts,mean,scale,seconds):
    """Rebuild frozen audit predictions and metrics; a digest alone is not evidence."""
    observations=artifact['evidence']['audit_observations']
    if not isinstance(observations,list) or len(observations)!=parts['audit']['nonoverlapping_rows']:
        raise ValueError('target_path_audit_observations')
    vectors=[];labels=[];midpoints=[];holds=[];seen=set();occupied=0;ends=[]
    for row in observations:
        decision=_timestamp(row['decision_time']);end=_timestamp(row['label_end_time'])
        identifier=row['id'];features=row['features']
        if (not isinstance(identifier,str) or not identifier or identifier in seen
                or not isinstance(features,list) or len(features)!=len(FEATURE_NAMES)
                or not parts['audit']['start_decision_time']<=decision<=parts['audit']['end_decision_time']
                or decision<occupied or end<=decision or (end-decision)%seconds):
            raise ValueError('target_path_audit_observation')
        seen.add(identifier);occupied=end;ends.append(end)
        vector=_feature_vector(dict(zip(FEATURE_NAMES,features)))
        hold=vector[FEATURE_NAMES.index('max_hold_days')]*86400
        if not 0<hold<=1200*seconds or end>decision+hold+1e-6:
            raise ValueError('target_path_audit_holding')
        targets=row['targets']
        if not isinstance(targets,list) or [target['target'] for target in targets]!=[1,2,3]:
            raise ValueError('target_path_audit_targets')
        flags=[];times=[];last=-1;missed=False
        for target in targets:
            hit=target['hit_before_stop'];interval=target['hit_interval_seconds']
            if type(hit) is not bool:raise ValueError('target_path_audit_label')
            if hit:
                lower=_number(interval['lower']);upper=_number(interval['upper'])
                if (missed or lower<last or lower<0 or lower%seconds or upper!=lower+seconds
                        or upper>end-decision or upper>hold+1e-6):
                    raise ValueError('target_path_audit_interval')
                last=lower;times.append((lower+upper)/2)
            else:
                if interval is not None:raise ValueError('target_path_audit_interval')
                missed=True;times.append(0.)
            flags.append(float(hit))
        vectors.append(vector);labels.append(flags);midpoints.append(times);holds.append(hold)
    if max(ends)!=parts['audit']['label_end_max']:raise ValueError('target_path_audit_end')
    design=np.column_stack((np.ones(len(vectors)),np.clip((np.asarray(vectors)-mean)/scale,-12,12)))
    return design,np.asarray(labels),np.asarray(midpoints),np.asarray(holds)


def _validate_time_model(target,design,labels,midpoints,holds,index,maximum):
    timing=target['conditional_time_model'];evidence=timing['evidence']
    counts={name:target['class_counts'][name][1] for name in PARTITIONS}
    eligible=counts['train']>=30 and counts['calibration']>=10 and counts['audit']>=10
    successful=evidence.get('successful_samples')
    if (not isinstance(successful,dict) or successful!=counts
            or any(type(count) is not int for count in successful.values())
            or evidence.get('selection_uses_audit') is not False
            or evidence.get('exact_hit_time_known') is not False
            or evidence.get('scope')!='conditional_on_target_before_stop_only'
            or timing.get('available') is not eligible or evidence.get('available') is not eligible):
        raise ValueError('target_time_evidence_counts')
    if not eligible:
        if evidence.get('validated_for_research_use',False) is not False:
            raise ValueError('target_time_approval')
        return None
    coefficients=np.asarray([_number(v) for v in timing['coefficients']])
    if (coefficients.shape!=(len(FEATURE_NAMES)+1,) or max(abs(coefficients))>1000
            or timing.get('point_target')!='log1p_OHLC_interval_midpoint_seconds'):
        raise ValueError('target_time_parameters')
    baseline=_number(timing['baseline_seconds'])
    if not 0<=baseline<=maximum:raise ValueError('target_time_baseline')
    mask=labels[:,index]>0
    actual=midpoints[mask,index]
    predictions=_predict_time(design[mask],coefficients,holds[mask])
    mae=float(np.mean(abs(predictions-actual)));base_mae=float(np.mean(abs(baseline-actual)))
    for key,expected in (('audit_mae_seconds',mae),('baseline_mae_seconds',base_mae)):
        if not 0<=_number(evidence[key])<=maximum:raise ValueError('target_time_metric')
        _same_metric(evidence[key],expected)
    if evidence.get('validated_for_research_use') is not (mae<base_mae):
        raise ValueError('target_time_approval')
    return coefficients if mae<base_mae else None


def score_path_models(artifact,features,*,context):
    result={'revision':REVISION,'available':False,'approved':False,'entry_authority':False,
        'automatic_promotion':False,'reason':'target_path_model_unavailable','targets':[],
        'time_estimate_scope':'conditional_on_successful_target_before_original_stop',
        'probability_is_trade_profit_probability':False}
    try:
        cohort=_context(context);as_of=_timestamp(context.get('as_of'))
        if not isinstance(artifact,dict) or artifact.get('revision')!=REVISION or artifact.get('artifact_digest')!=_seal(artifact)['artifact_digest']:
            result['reason']='target_path_artifact_integrity_or_revision';return result
        if artifact.get('context')!=cohort:result['reason']='target_path_context_mismatch';return result
        if artifact.get('available') is not True:result['reason']=artifact.get('reason',result['reason']);return result
        trained=_timestamp(artifact['trained_as_of']);end=_timestamp(artifact['evaluation_end_time']);expiry=_timestamp(artifact['expires_at'])
        if end>trained or as_of<max(trained,end):result['reason']='target_path_evaluation_not_known';return result
        if as_of>expiry or expiry>min(trained,end)+MAX_AGE_SECONDS:result['reason']='target_path_model_stale';return result
        if (artifact.get('feature_names')!=list(FEATURE_NAMES) or artifact['evidence']['minimum_samples']!=MINIMUM
                or artifact.get('probability_projection')!=PROJECTION
                or any(artifact.get(key) is not False for key in ('approved','entry_authority','automatic_promotion'))):
            raise ValueError('target_path_schema')
        parts=_validate_partitions(artifact)
        mean=np.asarray([_number(v) for v in artifact['preprocessing']['mean']]);scale=np.asarray([_number(v) for v in artifact['preprocessing']['scale']])
        if (mean.shape!=(len(FEATURE_NAMES),) or scale.shape!=mean.shape or min(scale)<1e-8
                or max(abs(mean))>1000 or max(scale)>1000 or artifact['preprocessing'].get('clip')!=12.):
            raise ValueError('target_path_preprocessing')
        vector=_feature_vector(features);design=np.r_[1.,np.clip((vector-mean)/scale,-12,12)]
        hold=float(features['max_hold_days'])*86400
        seconds=TIMEFRAME_SECONDS[cohort['timeframe']]
        if not 0<hold<=1200*seconds:raise ValueError('target_path_holding')
        if [target.get('target') for target in artifact['targets']]!=[1,2,3]:raise ValueError('target_path_targets')
        coefficients=[];temperatures=[]
        for target in artifact['targets']:
            coef=np.asarray([_number(v) for v in target['coefficients']]);temperature=_number(target['temperature'])
            if (coef.shape!=(len(FEATURE_NAMES)+1,) or max(abs(coef))>1000 or temperature not in TEMPERATURES
                    or target['family'] not in ('logistic','constant_baseline')
                    or target['selection'].get('probability_projection')!=PROJECTION
                    or target['selection'].get('audit_used_for_selection') is not False):
                raise ValueError('target_path_parameters')
            coefficients.append(coef);temperatures.append(temperature)
        audit_design,audit_labels,midpoints,holds=_audit_arrays(artifact,parts,mean,scale,seconds)
        audit_probabilities=_project_probabilities(_sigmoid(
            audit_design@np.asarray(coefficients).T/np.asarray(temperatures)))
        probabilities=_project_probabilities(_sigmoid(design@np.asarray(coefficients).T/np.asarray(temperatures)))
        for index,target in enumerate(artifact['targets']):
            row={'target':target['target'],'estimate_available':False,'probability_hit_before_stop':None,
                 'conditional_time_seconds':None,'reason':target['reason'],
                 'validated_for_research_use':False}
            audit=target['audit'];class_counts=target['class_counts'];y=audit_labels[:,index];p=audit_probabilities[:,index]
            if (set(class_counts)!=set(PARTITIONS)
                    or any(not isinstance(counts,list) or len(counts)!=2 or any(type(c) is not int or c<0 for c in counts)
                           or sum(counts)!=parts[name]['nonoverlapping_rows'] for name,counts in class_counts.items())
                    or type(audit['samples']) is not int or audit['samples']!=len(y)
                    or type(audit['hits']) is not int or audit['hits']!=int(y.sum())
                    or class_counts['audit'][1]!=int(y.sum())):
                raise ValueError('target_path_evidence_counts')
            prior=(class_counts['train'][1]+1)/(sum(class_counts['train'])+2)
            _same_metric(target['training_prior'],prior)
            for key,expected in (('log_loss',_log_loss(y,p)),('brier',float(np.mean((p-y)**2))),
                    ('baseline_log_loss',_log_loss(y,np.full(len(y),prior))),
                    ('baseline_brier',float(np.mean((prior-y)**2)))):
                _same_metric(audit[key],expected)
            _same_metric(target['projected_log_loss']['audit'],audit['log_loss'])
            expected_bins=_bins(y,p)
            if len(audit['calibration_bins'])!=len(expected_bins):raise ValueError('target_path_bins')
            for actual,expected in zip(audit['calibration_bins'],expected_bins):
                for key,value in expected.items():
                    if value is None:
                        if actual[key] is not None:raise ValueError('target_path_bins')
                    else:_same_metric(actual[key],value)
            qualified=all(min(counts)>=MINIMUM['class'] for counts in class_counts.values())
            supported=(qualified and target['family']=='logistic' and audit['log_loss']<audit['baseline_log_loss']
                       and audit['brier']<=audit['baseline_brier'])
            if target.get('available') is not qualified or target.get('validated_for_research_use') is not supported:
                raise ValueError('target_path_approval_inconsistent')
            timing_coefficients=_validate_time_model(target,audit_design,audit_labels,midpoints,holds,index,1200*seconds)
            row['audit']={k:audit[k] for k in ('samples','hits','log_loss','brier','baseline_log_loss','baseline_brier','calibration_bins')}
            if supported:
                row.update(estimate_available=True,probability_hit_before_stop=float(probabilities[index]),
                           validated_for_research_use=True)
                if timing_coefficients is not None:
                    point=float(_predict_time(design,timing_coefficients,hold))
                    row['conditional_time_seconds']={'point':point,'exact_time':False,'prediction_interval':False,
                        'condition':'target_reached_before_original_stop_within_holding',
                        'target':'OHLC_interval_midpoint',
                        'audit_mae_seconds':target['conditional_time_model']['evidence']['audit_mae_seconds']}
            result['targets'].append(row)
        if not any(target['available'] for target in artifact['targets']):
            raise ValueError('target_path_availability_inconsistent')
        result.update(available=bool(result['targets']),reason='target_path_research_only',
            context=cohort,evaluation_end_time=end,artifact_digest=artifact['artifact_digest'],
            independent_audit_samples=parts['audit']['nonoverlapping_rows'])
    except (ValueError,TypeError,KeyError,AttributeError,OverflowError):
        result.update(available=False,reason='invalid_target_path_artifact_or_features',targets=[])
    return result
