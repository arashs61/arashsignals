"""One fixed causal interaction challenger on the existing costed frozen-plan pool."""
import numpy as np
import trade_outcome_model as base

REVISION='outcome_fixed_interactions_shadow_v43'
INTERACTIONS=(('side_sign','return_3'),('side_sign','ema_21_gap'),
 ('trend_efficiency_20','htf_aligned'),('cost_r','stop_atr'),
 ('regime_range','technical_score'),('volume_relative_20','body_fraction'))


def expanded(features):
    x=base._feature_vector(features)
    return np.concatenate((x,np.asarray([features[a]*features[b] for a,b in INTERACTIONS],dtype=float)))


def compare_outcomes(records,artifact,*,context):
    result={'revision':REVISION,'context':base._context(context),'mode':'shadow','entry_authority':False,
      'live_promotion':False,'available':False,'reason':'baseline_artifact_unavailable',
      'interactions':[a+' × '+b for a,b in INTERACTIONS],
      'same_frozen_entry_sl_tp':True,'same_declared_costs':True,'thresholds':dict(base.ADMISSION),
      'selection_uses_outer_audit':False,'historical_evidence':'exploratory_reused_archive_requires_new_forward'}
    if artifact.get('available') is not True:return result
    if artifact.get('context')!=result['context'] or artifact.get('artifact_digest')!=base._seal(artifact)['artifact_digest']:
        result['reason']='baseline_artifact_binding_invalid';return result
    evidence=artifact['evidence'];parts=evidence['partitions'];as_of=artifact['trained_as_of'];by_id={};groups={}
    try:
        for raw in records:
            if base._context(raw['context'])!=result['context']:raise ValueError('context_mismatch')
            key=str(raw['id'])
            if key in by_id:raise ValueError('duplicate_record_id')
            by_id[key]=raw
        names=('train','development','calibration','audit')
        for index,name in enumerate(names):
            part=parts[name];boundary=parts[names[index+1]]['start_decision_time'] if index<3 else as_of+1
            group=[]
            for row in by_id.values():
                if row.get('eligible') is not True or row.get('exclusion_reason'):continue
                t=base._timestamp(row['decision_time']);end=base._timestamp(row['label_end_time'])
                if not part['start_decision_time']<=t<=part['end_decision_time'] or not t<end<boundary or end>as_of:continue
                net=base._number(row['net_r']);cost=base._number(row['cost_r'])
                if abs(net)>100 or cost<0:raise ValueError('invalid_costed_label')
                group.append({'id':str(row['id']),'decision_time':t,'label_end_time':end,
                  'vector':expanded(row['features']),'net_r':net,'cost_r':cost})
            groups[name]=sorted(group,key=lambda r:(r['decision_time'],r['id']))
            if len(group)!=part['rows'] or len(group)<10:raise ValueError('baseline_partition_does_not_match_input')
        predictions={str(r['id']):r for r in evidence['audit_predictions']}
        independent=[r for r in groups['audit'] if predictions[r['id']]['independent']]
        if not independent:raise ValueError('no_independent_eligible_audit')
        for row in groups['audit']:
            old=predictions[row['id']]
            if (old['decision_time'],old['label_end_time'],old['net_r'])!=(row['decision_time'],row['label_end_time'],row['net_r']):raise ValueError('baseline_label_mismatch')
    except (KeyError,ValueError,TypeError,OverflowError) as exc:
        result['reason']='challenger_input_binding_invalid';result['detail_code']=str(exc)[:90];return result
    raw=np.asarray([r['vector'] for r in groups['train']]);mean=raw.mean(axis=0);scale=raw.std(axis=0);scale=np.where(scale>=1e-8,scale,1.)
    x={name:np.column_stack((np.ones(len(rows)),np.clip((np.asarray([r['vector'] for r in rows])-mean)/scale,-12,12))) for name,rows in groups.items()}
    net={name:np.asarray([r['net_r'] for r in rows]) for name,rows in groups.items()};y={name:(v>1e-9).astype(float) for name,v in net.items()}
    choices=[]
    for penalty,return_penalty in base.PENALTIES:
        weights=base._fit_logistic(x['train'],y['train'],penalty);return_weights=base._fit_return(x['train'],net['train'],return_penalty)
        loss=base._log_loss(y['development'],base._sigmoid(x['development']@weights))
        mae=float(np.mean(abs(x['development']@return_weights-net['development'])))
        choices.append({'penalty':penalty,'return_penalty':return_penalty,'development_objective':loss+.05*mae,
          'weights':weights,'return_weights':return_weights})
    chosen=min(choices,key=lambda c:(c['development_objective'],c['penalty']))
    temperature=min(base.TEMPERATURES,key=lambda t:(base._log_loss(y['calibration'],base._sigmoid(x['calibration']@chosen['weights']/t)),t))
    p=base._sigmoid(x['audit']@chosen['weights']/temperature);expected=np.clip(x['audit']@chosen['return_weights'],-20,20)
    indices=[i for i,r in enumerate(groups['audit']) if predictions[r['id']]['independent']]
    labels=y['audit'][indices];returns=net['audit'][indices];cost=np.asarray([groups['audit'][i]['cost_r'] for i in indices])
    p=p[indices];expected=expected[indices]
    old=[predictions[groups['audit'][i]['id']] for i in indices]
    old_p=np.asarray([r['probability_profit'] for r in old]);old_selected=np.asarray([r['admitted'] for r in old],dtype=bool)
    selected=(p>=base.ADMISSION['probability_min'])&(expected>=base.ADMISSION['expected_net_r_min'])
    def metrics(prob,mask):
        return {'log_loss':base._log_loss(labels,prob),'brier':float(np.mean((prob-labels)**2)),
          'selected_metrics':base._trade_metrics(returns[mask]),'double_cost_metrics':base._trade_metrics((returns-cost)[mask]),
          'selection_coverage':float(mask.mean()),'opportunity_net_r':float(np.where(mask,returns,0).sum())}
    delta=np.where(selected,returns,0)-np.where(old_selected,returns,0)
    lower,_=base._lower_bound(delta)
    baseline=metrics(old_p,old_selected);challenger=metrics(p,selected)
    result.update(available=True,reason='fixed_interaction_audit_completed_exploratory',independent_audit_samples=len(indices),
      input_candidates=len(records),partition_rows={n:len(g) for n,g in groups.items()},
      baseline=baseline,challenger=challenger,
      selection={k:v for k,v in chosen.items() if 'weights' not in k},temperature=temperature,
      paired={'opportunity_net_r_delta':float(delta.sum()),'mean_delta_r':float(delta.mean()),'lower_95_delta_r':lower,
        'log_loss_delta':challenger['log_loss']-baseline['log_loss'],'brier_delta':challenger['brier']-baseline['brier'],
        'automatic_winner_selected':False},
      research_improvement_supported=bool(len(indices)>=50 and int(selected.sum())>=30 and lower is not None and lower>0
        and challenger['double_cost_metrics']['expectancy_lower_95_r'] is not None
        and challenger['double_cost_metrics']['expectancy_lower_95_r']>0),
      limitations=['Shared historical audit already inspected in earlier research; no fresh independent confirmation.',
        'No historical news/LLM, receipt-time provenance or actual broker execution replay.',
        'Original candidate occupancy and independent audit selection are inherited without dropping censored neighbours.'])
    return result
