"""Bound diagnostic tool observations without changing decision evidence.

Detailed reports remain available through the existing dashboard/API. The LLM
receives a deterministic projection only when an existing diagnostic envelope
would exceed its fixed runtime budget. Frozen gates/validation/plan tools are
never projected; unknown oversized tools retain the runtime's fail-closed cap.
"""
import copy
import hashlib
import json

REVISION = 'bounded_diagnostic_tool_reports_v69'
TARGET_BYTES = 15000
TRIGGER_BYTES = 16000
DIAGNOSTIC_REPORTS = frozenset({'performance', 'training', 'training_request',
    'learning_health', 'forward', 'outcomes', 'history'})
# Individual samples, fitted coefficients and calibration-bin details are not
# scalar quality evidence. Aggregate counts, uncertainty, losses, failure reasons
# and context remain intact. Every omission is explicitly reported and hashed.
DETAIL_LISTS = frozenset({'audit_predictions', 'audit_observations', 'selected_trace',
    'selected_record_ids', 'selected_trades', 'observations', 'origins', 'windows',
    'reliability', 'reliability_bins', 'bins', 'top_features', 'coefficients',
    'feature_names', 'mean', 'scale', 'weights'})
DETAIL_DICTS = frozenset({'model_source_sha256', 'source_sha256', 'preprocessing'})
COMMON_FALSE = frozenset({'entry_authority', 'automatic_promotion', 'auto_promotion',
    'auto_refit', 'order_execution_authority', 'profitability_verified',
    'is_broker_profit', 'live_order_tools_available'})
CONTEXT_KEYS = frozenset({'symbol', 'timeframe', 'provider', 'source_id', 'policy_id',
    'configuration_id', 'recipe_id', 'model_version', 'cost_bps', 'round_trip_cost_bps'})
EMPTY_METRIC_KEYS = frozenset({'samples','wins','losses','breakeven','win_rate',
    'net_r','expectancy_r','max_drawdown_r','profit_factor','minimum_samples',
    'sample_sufficient','mean','mean_r','sum_r','positive_blocks','lower_95',
    'upper_95','expected_net_r_mae','brier','log_loss','mean_net_r',
    'expectancy_lower_95_r'})
PREDICTION_PLAN_KEYS = frozenset({'entry','stop','tp1','tp2','tp3','side','symbol','timeframe'})
TABLE_METRIC_KEYS = EMPTY_METRIC_KEYS | frozenset({'metrics_available',
    'all_nonnegative','has_loss','expectancy_lower_95_r','available',
    'deterioration_observed','method','statistical_significance_claimed','window_samples'})
KNOWN_METHOD_PROSE={
    'agent_pairing':{
        'scope':'same_origin_original_vs_observed_agent_choice',
        'independence':'full_original_hold_window_reserved_before_review_and_outcome',
        'review_coverage_scope':'all_independent_technical_origins_in_numerical_context',
        'trade_metrics_scope':'latest_observed_agent_configuration_protocol_only',
        'limitations':[
            'Same OHLC next-Open execution, SL-first ambiguity exclusion, fixed original hard horizon.',
            'Explicit abstention is zero modeled exposure; missing/uncertain reviews are uncovered.',
            'Both arms reuse observed opportunities; this is not randomized or measured broker execution.']},
    'entry_model_forward':{
        'scope':'paired_same_opportunity_prediction_and_selection_proxy',
        'limitations':[
            'Frozen first-receipt estimates; missing predictions are uncovered, not abstentions.',
            'Full original holding window reserves a common nonoverlapping opportunity schedule.',
            'Selected opportunity sums are not a full strategy replay or mark-to-market equity.',
            'Same-source OHLC, SL-first ambiguity exclusion and assumed bps costs; no broker fills.',
            'Model versions/code protocols are separate; rolling artifacts are fitted/evaluated/published no later than feature cutoff.']},
    'holding_policy_forward':{'scope':'prospective_fixed_opportunity_holding_challenger'},
    'actual_forward':{'review_protocol':'after_close_and_periodic_exact_archive_integrity_audit'},
    'shadow_comparison':{
        'execution_policy':'first_closed_bar_open_strictly_after_observation_stop_first_partial_targets',
        'comparison_caveat':'Nonoverlapping observation groups; trade horizons may overlap. Descriptive selection comparison, not an investable portfolio or causal experiment.'},
}


def _memory_row_tables(data):
    """Losslessly encode repeated memory row schemas using readable columns.

    Original order, every numeric value, condition, post-entry flag and unknown
    extra field remain recoverable. Mixed schemas and foreign caller-owned
    table wrappers remain literal, never coerced into a familiar schema.
    """
    memory=data.get('public_outcome_memory')
    if not isinstance(memory,dict) or 'memory_metrics' in memory:return False
    changed=False
    metric_columns=['samples','wins','losses','breakeven','net_r','expectancy_r','sample_sufficient','minimum_samples']
    metric_rows=[];metric_indices={};pooled=[]
    def visit(value):
        nonlocal changed
        if isinstance(value,dict):
            for key,child in list(value.items()):
                if key in ('decision_condition_groups','observed_failure_patterns') and isinstance(child,list) and len(child)>1:
                    if any(not isinstance(row,dict) or set(row)!=set(child[0])
                           or any(isinstance(item,(dict,list)) for item in row.values()) for row in child):
                        continue
                    columns=sorted(child[0]);rows=[[row[column]for column in columns]for row in child]
                    table={'encoding':'ordered_columns_rows','columns':columns,'rows':rows}
                    if set(metric_columns)<=set(columns) and 'memory_metric_index' not in columns:
                        labels=[column for column in columns if column not in metric_columns]
                        shared=[]
                        for row in child:
                            metrics=[row[column]for column in metric_columns];identity=_json(metrics)
                            if identity not in metric_indices:
                                metric_indices[identity]=len(metric_rows);metric_rows.append(metrics)
                            shared.append([row[column]for column in labels]+[metric_indices[identity]])
                        shared_table={'encoding':'ordered_columns_rows','columns':labels+['memory_metric_index'],'rows':shared}
                        pooled.append((value,key,table,shared_table))
                    if observation_bytes(table)<observation_bytes(child):
                        value[key]=table;changed=True
                else:visit(child)
        elif isinstance(value,list):
            for child in value:visit(child)
    visit(memory)
    metrics={'columns':metric_columns,'rows':metric_rows}
    if pooled and (sum(observation_bytes(old)-observation_bytes(new)for _,_,old,new in pooled)
                   > observation_bytes({'memory_metrics':metrics})+20):
        for parent,key,old,new in pooled:parent[key]=new
        memory['memory_metrics']=metrics;changed=True
    canonical=(data.get('shadow_comparison')or{}).get('context')
    actual=memory.get('context')
    if (isinstance(canonical,dict) and canonical and isinstance(actual,dict)
            and all(key in actual and _json(actual[key])==_json(value)for key,value in canonical.items())):
        reference={'same_as':'data.shadow_comparison.context',
                   'additional':{key:value for key,value in actual.items()if key not in canonical}}
        if observation_bytes(reference)<observation_bytes(actual):memory['context']=reference;changed=True
    if memory.get('cohort_id')==data.get('current_cohort_id') and isinstance(memory.get('cohort_id'),str):
        memory['cohort_id']={'same_as':'data.current_cohort_id'};changed=True
    cohorts=(data.get('actual_forward')or{}).get('cohorts')
    if isinstance(cohorts,list):
        for cohort in cohorts:
            reference=cohort.get('context') if isinstance(cohort,dict)else None
            if isinstance(reference,dict) and set(reference)=={'same_as','sha256'} and reference['same_as']=='data.shadow_comparison.context':
                # The complete source digest binds this generated exact alias;
                # repeating its hash adds no additional observed evidence.
                reference.pop('sha256');changed=True
    return changed


def _method_detail_summaries(data,notes):
    """Keep measured evidence; omit redundant prose about fixed diagnostics.

    Context, costs, population/authority flags, every aggregate/uncertainty,
    findings, exclusions, model identities and thresholds are untouched.
    Detailed methods remain bound to the original complete-report digest.
    """
    selected={
        'agent_pairing':('scope','independence','review_coverage_scope','trade_metrics_scope','limitations'),
        'entry_model_forward':('scope','limitations'),
        'holding_policy_forward':('scope',),
        'actual_forward':('review_protocol',),
        'shadow_comparison':('execution_policy','comparison_caveat'),
    }
    for name,keys in selected.items():
        section=data.get(name)
        if not isinstance(section,dict):continue
        for key in keys:
            value=section.get(key)
            if _json(value)==_json(KNOWN_METHOD_PROSE.get(name,{}).get(key)):
                section.pop(key);_note(notes,name+'.'+key,value,'fixed_method_prose_full_report_by_digest')
    protocol=(data.get('entry_model_forward')or{}).get('protocol')
    if (isinstance(protocol,dict) and isinstance(protocol.get('full_protocol_sha256'),str)
            and len(protocol['full_protocol_sha256'])==64
            and all(c in '0123456789abcdef'for c in protocol['full_protocol_sha256'])):
        old=protocol.pop('full_protocol_sha256')
        _note(notes,'entry_model_forward.protocol.full_protocol_sha256',old,'individual_binding_digest_in_complete_report')
    memory=data.get('public_outcome_memory')
    if not isinstance(memory,dict):return
    # Only these exact, versioned methodological statements have known compact
    # equivalents. Unfamiliar caveats remain literal and may fail the cap.
    caveats={
        'Stop loss does not establish a wrong direction forecast or an overly tight stop.':
            'SL alone proves neither direction error nor stop-width error.',
        'Post-entry paths and costs are observed outcomes, never prospective matching features.':
            'Post-entry paths/costs are outcomes, never matching features.',
        'Unknown decision features stay unknown; no missing legacy data is reconstructed.':
            'Unknowns stay unknown; legacy data is never reconstructed.',
        'Success counterexamples use the same recorded pre-entry conditions; absence proves no rule.':
            'Matched successes share pre-entry conditions; no matches prove no rule.',
        'Overlapping observations are excluded from independent metrics before outcome selection.':
            'Exclude overlap before selecting independent outcomes.',
        'Small samples support description only; causes require a separate held-out test.':
            'Small samples describe; causal claims need held-out tests.',
    }
    if isinstance(memory.get('limitations'),list):
        original=memory['limitations'];compact=[caveats.get(value,value)for value in original]
        if compact!=original:
            memory['limitations']=compact;_note(notes,'public_outcome_memory.limitations',original,'known_method_equivalent_wording')
    if (isinstance(memory.get('digest'),str) and len(memory['digest'])==64
            and all(c in '0123456789abcdef'for c in memory['digest'])):
        old=memory.pop('digest');_note(notes,'public_outcome_memory.digest',old,'individual_binding_digest_in_complete_report')
    def example(value,path):
        if not isinstance(value,dict):return
        for key in ('observation_id','decision_at','closed_at','plan'):
            if key in value:
                old=value.pop(key);_note(notes,path+'.'+key,old,'individual_memory_price_time_identifier_detail')
    def visit(value,path):
        if isinstance(value,dict):
            for key,child in value.items():
                where=path+'.'+key
                if key=='observed_loss':example(child,where)
                elif key in ('matched_successes','recent_success_examples') and isinstance(child,list):
                    for index,item in enumerate(child):example(item,where+'['+str(index)+']')
                else:visit(child,where)
        elif isinstance(value,list):
            for index,child in enumerate(value):visit(child,path+'['+str(index)+']')
    visit(memory,'public_outcome_memory')


def _metric_tables(data):
    """Losslessly factor repeated scalar metric schemas, with readable columns.

    Contexts, gates and unknown metric fields stay literal. A metric_ref T/R
    names row R under diagnostic_metric_tables[T], interpreted using the full
    column names. The original metric object's path is unchanged. Equal rows
    are shared only after canonical JSON equality (0 and 0.0 stay distinct).
    """
    if 'diagnostic_metric_tables' in data:
        return False
    groups={}
    def collect(value,path=()):
        if isinstance(value,dict):
            if (type(value.get('samples')) is int and value['samples']>=0
                    and set(value)<=TABLE_METRIC_KEYS
                    and all(not isinstance(v,(dict,list)) for v in value.values())):
                columns=tuple(sorted(value))
                groups.setdefault(columns,[]).append((path,value))
            else:
                for key,child in value.items():
                    if key not in ('context','contexts','gates','model_gates','constraints','admission'):
                        collect(child,path+(key,))
        elif isinstance(value,list):
            for index,child in enumerate(value):collect(child,path+(index,))
    collect(data)
    tables={}
    for columns,items in groups.items():
        if len(items)<2:continue
        rows=[];indices={};references=[]
        for path,metric in items:
            row=[metric[key] for key in columns];identity=_json(row)
            if identity not in indices:
                indices[identity]=len(rows);rows.append(row)
            references.append((path,indices[identity]))
        name=str(len(tables));table={'columns':list(columns),'rows':rows}
        cost=observation_bytes(table)+sum(observation_bytes({'metric_ref':name+'/'+str(i)}) for _,i in references)
        if sum(observation_bytes(metric) for _,metric in items)-cost<20:continue
        tables[name]=table
        for path,index in references:
            parent=data
            for segment in path[:-1]:parent=parent[segment]
            parent[path[-1]]={'metric_ref':name+'/'+str(index)}
    if tables:data['diagnostic_metric_tables']=tables
    return bool(tables)


def _health_state_runs(data, *, table=False):
    """Losslessly group repeated anonymous health headers, preserving order."""
    health=data.get('health')
    rows=health.get('forward_cohorts') if isinstance(health,dict) else None
    if (not isinstance(rows,list) or len(rows)<2
            or any(not isinstance(row,dict) or set(row)!={'status','pause_reason'}
                   or any(not isinstance(v,str) for v in row.values()) for row in rows)):
        return False
    grouped=[]
    for row in rows:
        if grouped and grouped[-1]['state']==row:
            grouped[-1]['consecutive_repetitions']+=1
        else:grouped.append({'state':copy.deepcopy(row),'consecutive_repetitions':1})
    if table:
        replacement = {'columns': ['status', 'pause_reason', 'consecutive_repetitions'],
                       'rows': [[run['state']['status'], run['state']['pause_reason'],
                                 run['consecutive_repetitions']] for run in grouped]}
    else:
        replacement = {'encoding': 'ordered_consecutive_state_runs', 'runs': grouped}
    if observation_bytes(replacement)>=observation_bytes(rows):return False
    health['forward_cohorts']=replacement
    return True


def _compact_diagnostic_bindings(data, notes, common):
    """Reuse exactly equal context fields and already-declared constraints."""
    canonical = (data.get('shadow_comparison') or {}).get('context')
    memory = data.get('public_outcome_memory')
    actual = memory.get('context') if isinstance(memory, dict) else None
    if isinstance(canonical, dict) and isinstance(actual, dict) and set(actual) <= CONTEXT_KEYS | {'population'}:
        fields = sorted(key for key in actual if key in canonical and _json(actual[key]) == _json(canonical[key]))
        if fields:
            reference = {'from': 'data.shadow_comparison.context', 'fields': fields,
                         'additional': {key: value for key, value in actual.items() if key not in fields}}
            if observation_bytes(reference) < observation_bytes(actual):
                memory['context'] = reference
                _note(notes, 'public_outcome_memory.context', actual, 'exact_shared_context_fields_referenced')
    reviews = (data.get('actual_forward') or {}).get('reviews')
    if not isinstance(reviews, list):
        return
    for index, review in enumerate(reviews):
        summary = review.get('summary') if isinstance(review, dict) else None
        if not isinstance(summary, dict):
            continue
        for key in common:
            if summary.get(key) is False:
                _note(notes, f'actual_forward.reviews[{index}].summary.{key}', summary.pop(key),
                      'duplicate_global_false_constraint')


def _zero_arms(value):
    if not isinstance(value,dict) or not value:return None
    result={}
    for name,arm in value.items():
        if not isinstance(arm,dict) or not arm:return None
        samples={}
        for key,metric in arm.items():
            if key=='expected_net_r_mae' and metric is None:continue
            if isinstance(metric,dict):
                for detail in ('bins','reliability','reliability_bins'):
                    if detail in metric and (not isinstance(metric[detail],list)
                            or any(not isinstance(b,dict) or b.get('samples')!=0 for b in metric[detail])):
                        return None
                metric={k:v for k,v in metric.items() if k not in ('bins','reliability','reliability_bins')}
            if (not isinstance(metric,dict) or type(metric.get('samples')) is not int
                    or metric['samples']!=0 or not set(metric)<=EMPTY_METRIC_KEYS
                    or any(v not in (None,0,False) for k,v in metric.items() if k!='samples')):
                return None
            samples[key]=0
        result[name]={'metrics_available':False,'samples_by_metric':samples}
    return result


def _json(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True,
                      separators=(',', ':'), allow_nan=False)


def observation_bytes(value):
    return len(_json(value).encode('utf-8'))


def _note(notes, path, value, reason):
    notes.append({'path': path, 'items': len(value) if isinstance(value, (list, dict)) else 1,
                  'reason': reason})


def _review_summaries(reviews,path,phase,notes,common):
    output=[]
    important_nested={'context','gates','model_gates','performance_change','metrics',
        'double_cost_metrics','decision_coverage','exclusion_reasons','gate_reason_counts',
        'sample_counts','findings','failure_reasons','conditions','actions','warnings'}
    for index,review in enumerate(reviews):
        if not isinstance(review,dict):
            output.append(copy.deepcopy(review));continue
        row={}
        for key,value in review.items():
            where=path+'['+str(index)+'].'+str(key)
            if key=='summary' and isinstance(value,dict):
                summary={}
                for field,child in value.items():
                    child_path=where+'.'+str(field)
                    if field in important_nested or (not isinstance(child,(list,dict)) and field not in ('detail','description')):
                        summary[field]=_walk(child,child_path,phase,notes,common,False)
                    else:_note(notes,child_path,child,'prior_review_detail_only')
                row[key]=summary
            elif key in important_nested or not isinstance(value,(list,dict)):
                row[key]=_walk(value,where,phase,notes,common,False)
            else:_note(notes,where,value,'prior_review_detail_only')
        output.append(row)
    return output


def _prediction_summaries(predictions,path,phase,notes,common):
    """Omit individual frozen identity/price detail, never aggregate evidence.

    Current sample counts, exclusions, losses and quality flags stay elsewhere
    in the report unchanged. Estimates, availability/rejection reasons, model
    versions and decision-time freshness remain explicit for each arm. Omitted
    sample detail is still bound by the original complete-report digest.
    """
    output={}
    for arm,prediction in predictions.items():
        if not isinstance(prediction,dict):
            output[arm]=copy.deepcopy(prediction);continue
        row={}
        for key,value in prediction.items():
            where=path+'.'+str(arm)+'.'+str(key)
            detail=(key=='context' and 'decision_context' not in prediction
                    and isinstance(value,dict) and set(value)<=CONTEXT_KEYS
                or key=='plan_binding' and isinstance(value,dict) and set(value)<=PREDICTION_PLAN_KEYS
                or key in ('artifact_digest','feature_digest') and isinstance(value,str)
                    and len(value)==64 and all(c in '0123456789abcdef' for c in value)
                or phase>=6 and key in ('trained_as_of','evaluation_end_time','published_at','expires_at')
                    and type(value) in (int,float))
            if detail:
                _note(notes,where,value,'individual_prediction_binding_detail')
            else:
                row[key]=_walk(value,where,phase,notes,common,False)
        output[arm]=row
    return output


def _duplicate_context_references(data,notes):
    """Reference an exact duplicate only; differing source/policy stays full."""
    entry=data.get('entry_model_forward') or {}
    registration=entry.get('latest_registration')
    if (isinstance(registration,dict) and isinstance(entry.get('study_id'),str)
            and registration.get('study_id')==entry['study_id']):
        duplicated=registration.pop('study_id')
        _note(notes,'entry_model_forward.latest_registration.study_id',duplicated,
              'exact_duplicate_current_study_identifier')
    canonical=(data.get('shadow_comparison') or {}).get('context')
    cohorts=(data.get('actual_forward') or {}).get('cohorts')
    if not isinstance(canonical,dict) or not canonical or not isinstance(cohorts,list):
        return
    reference={'same_as':'data.shadow_comparison.context',
        'sha256':hashlib.sha256(_json(canonical).encode()).hexdigest()}
    if observation_bytes(reference)>=observation_bytes(canonical):
        return
    for index,cohort in enumerate(cohorts):
        if isinstance(cohort,dict) and cohort.get('context')==canonical:
            cohort['context']=copy.deepcopy(reference)
            _note(notes,'actual_forward.cohorts['+str(index)+'].context',canonical,
                  'exact_duplicate_context_referenced_not_relabelled')


def _prediction_context_binding(source,data,notes):
    """Share exact v52 source identity while keeping the distinct training policy."""
    canonical=(source.get('shadow_comparison') or {}).get('context')
    original=(source.get('entry_model_forward') or {}).get('latest_predictions')
    projected=(data.get('entry_model_forward') or {}).get('latest_predictions')
    keys=('symbol','timeframe','provider','source_id','policy_id')
    if not isinstance(canonical,dict) or not isinstance(original,dict) or not isinstance(projected,dict):
        return
    checked=[]
    for arm,prediction in original.items():
        if not isinstance(prediction,dict) or prediction.get('available') is not True:
            continue
        training,decision=prediction.get('context'),prediction.get('decision_context')
        if (prediction.get('context_binding_revision')!='exact_or_canonical_research_policy_v52'
                or not isinstance(training,dict) or set(training)!=set(keys)
                or not isinstance(decision,dict) or set(decision)!=set(keys)
                or any(not isinstance(training[k],str) or not isinstance(decision[k],str) for k in keys)
                or any(decision[k]!=canonical.get(k) for k in keys)
                or any(training[k]!=decision[k] for k in keys if k!='policy_id')):
            return
        checked.append((arm,training['policy_id']))
    if not checked or len({p for _,p in checked})!=1:
        return
    binding={
        'revision':'exact_or_canonical_research_policy_v52',
        'decision_context_same_as':'data.shadow_comparison.context',
        'training_policy_id':checked[0][1], 'same_symbol_frame_provider_source':True,
        'applies_to_arms':[arm for arm,_ in checked]}
    modes=[original[arm].get('context_binding_mode') for arm,_ in checked]
    shared_mode=modes[0] if all(mode==modes[0] for mode in modes) and isinstance(modes[0],str) else None
    if shared_mode in ('exact','canonical_price_only_research'):
        binding['mode']=shared_mode
    data['entry_model_forward']['latest_prediction_context_binding']=binding
    for arm,_ in checked:
        fields=('context','decision_context','context_binding_revision')
        if shared_mode in ('exact','canonical_price_only_research'):
            fields+=('context_binding_mode',)
        for key in fields:
            if key in projected[arm]:
                old=projected[arm].pop(key)
                _note(notes,'entry_model_forward.latest_predictions.'+str(arm)+'.'+key,
                    old,'shared_context_binding_with_distinct_training_policy')


def _walk(value, path, phase, notes, common, root=True):
    if isinstance(value, dict):
        if (phase >= 4 and type(value.get('samples')) is int and value['samples'] == 0
                and set(value) <= EMPTY_METRIC_KEYS
                and all(child in (None,0,False) for key,child in value.items()
                        if key not in ('minimum_samples','samples'))):
            result={'samples':0,'metrics_available':False}
            for key in ('minimum_samples','sample_sufficient'):
                if key in value:result[key]=value[key]
            _note(notes,path,value,'zero_sample_metrics_unavailable')
            return result
        result = {}
        for key, child in value.items():
            where = path + '.' + str(key) if path else str(key)
            # Preserve semantic context and any gate maps in full, including
            # their literal False values. No approval/threshold is inferred.
            empty_arms=_zero_arms(child) if phase>=4 and key=='arms' else None
            if empty_arms is not None:
                result[key]=empty_arms
                _note(notes,where,child,'zero_sample_arm_metrics_unavailable')
            elif (phase>=4 and key=='protocol' and isinstance(child,dict)
                    and {'baseline_model_version','challenger_model_version'}<=set(child)):
                selected=('revision','baseline_model_version','challenger_model_version',
                    'probability_profit_min','expected_net_r_min','challenger_tp1_probability_min',
                    'execution_delay_bars','entry_authority','automatic_promotion',
                    'context_binding_revision','training_context_selection')
                result[key]={k:copy.deepcopy(child[k]) for k in selected if k in child}
                result[key]['full_protocol_sha256']=hashlib.sha256(_json(child).encode()).hexdigest()
                _note(notes,where,child,'protocol_method_details_retained_by_digest')
            elif (phase>=5 and key=='latest_predictions' and path=='entry_model_forward'
                    and isinstance(child,dict)):
                result[key]=_prediction_summaries(child,where,phase,notes,common)
            elif key in ('context', 'contexts', 'gates', 'model_gates', 'constraints', 'admission'):
                result[key] = copy.deepcopy(child)
            elif key in DETAIL_LISTS and isinstance(child, list):
                _note(notes, where, child, 'individual_or_bin_detail')
            elif key in DETAIL_DICTS and isinstance(child, dict):
                _note(notes, where, child, 'detailed_recipe_or_fit')
            elif phase >= 2 and not root and key in common and child is False:
                _note(notes, where, child, 'duplicate_global_false_constraint')
            elif phase >= 3 and key == 'reviews' and isinstance(child, list):
                # Keep review findings/status/reasons and adverse changes;
                # individual detail text is not a substitute for those flags.
                result[key]=_review_summaries(child,where,phase,notes,common)
            elif phase >= 3 and key == 'cohorts' and isinstance(child, list) and len(child) > 1:
                # Prefer the explicitly identified current cohort; never treat
                # a previous source/policy's metrics as the current source.
                selected = [row for row in child if isinstance(row, dict)
                            and row.get('id') == value.get('current_cohort_id')]
                if selected:
                    result[key] = [_walk(selected[0], where + '[current]', phase, notes, common, False)]
                    _note(notes, where + '[other]', child[1:], 'historical_cohort_headers')
                else:
                    result[key] = _walk(child, where, phase, notes, common, False)
            else:
                result[key] = _walk(child, where, phase, notes, common, False)
        return result
    if isinstance(value, list):
        return [_walk(child, path + '[' + str(index) + ']', phase, notes, common, False)
                for index, child in enumerate(value)]
    return copy.deepcopy(value)


def _common_false(data):
    """Only deduplicate a constraint when every occurrence is literally False."""
    seen = {key: [] for key in COMMON_FALSE}
    def collect(value):
        if isinstance(value, dict):
            for key, child in value.items():
                if key in seen:
                    seen[key].append(child)
                collect(child)
        elif isinstance(value, list):
            for child in value:
                collect(child)
    collect(data)
    return {key: False for key, values in seen.items()
            if values and all(value is False for value in values)}


def _metadata(envelope, notes, common):
    ordered = sorted(notes, key=lambda item: (item['path'], item['reason']))
    return {'revision': REVISION, 'complete_report': False,
        'source_evidence_id': envelope.get('evidence_id'),
        'source_data_sha256': hashlib.sha256(_json(envelope['data']).encode()).hexdigest(),
        'source_data_bytes': observation_bytes(envelope['data']),
        'omitted_sections': ordered[:1], 'omitted_section_count': len(ordered),
        'omitted_section_list_truncated': len(ordered) > 1,
        'omitted_items': sum(item['items'] for item in ordered),
        'omission_manifest_sha256': hashlib.sha256(_json(ordered).encode()).hexdigest(),
        'common_constraints': common,
        'full_report_location': 'existing_dashboard_and_report_API',
        'entry_authority': False, 'automatic_promotion': False,
        'limitations': 'Diagnostic details omitted; current aggregate evidence is retained. '
            'A projection is not entry approval. Do not invent missing samples, '
            'omitted review conclusions or profitability.'}


def _unavailable(envelope, name):
    data = envelope['data']
    context = {}
    if isinstance(data, dict):
        candidate = data.get('context') or (data.get('shadow_comparison') or {}).get('context') or {}
        if isinstance(candidate, dict):
            # Only trusted bounded scalar identifiers are retained. Oversized
            # identity fields are explicitly unavailable, never truncated.
            context = {key: value for key, value in candidate.items()
                       if key in CONTEXT_KEYS and isinstance(value, (str, int, float))
                       and not isinstance(value, bool) and observation_bytes(value) <= 512}
    result = copy.deepcopy({key: value for key, value in envelope.items() if key != 'data'})
    result['status'] = 'unavailable'
    # The mandatory first diagnostic tool must fail closed, not become a
    # successful evidence observation when its essential aggregates cannot fit.
    result['state'] = 'error'
    result['error'] = 'agent_diagnostic_report_unavailable'
    result['data'] = {'available': False, 'state': 'unavailable',
        'reason': 'diagnostic_report_exceeds_projection_budget', 'report_kind': name,
        'context': context, 'requires_full_report_review': True,
        'must_abstain_from_report_conclusions': True,
        'entry_authority': False, 'automatic_promotion': False,
        'profitability_verified': False}
    result['projection'] = _metadata(envelope,
        [{'path': 'data', 'items': 1, 'reason': 'full_payload_unavailable_under_fixed_budget'}], {})
    return result


def project_observation(name, envelope):
    """Preserve small/critical observations; bound only oversized diagnostics.

    evidence_id/artifacts still identify the original complete report. Metadata
    explicitly binds the projection to that same original digest; callers must
    not replace the evidence ID with a hash of a partial diagnostic summary.
    """
    if name not in DIAGNOSTIC_REPORTS or observation_bytes(envelope) <= TRIGGER_BYTES:
        return envelope
    if not isinstance(envelope.get('data'), dict):
        return _unavailable(envelope, name)
    common = _common_false(envelope['data'])
    for phase in range(1, 10):
        notes = []
        reduced = _walk(envelope['data'], '', phase, notes, common)
        if phase>=5:
            _duplicate_context_references(reduced,notes)
        if phase>=6:
            _prediction_context_binding(envelope['data'],reduced,notes)
        tabled = phase>=7 and _metric_tables(reduced)
        if phase>=7:
            _health_state_runs(reduced, table=phase>=9)
        memory_tabled=False
        if phase>=8:
            memory_tabled=_memory_row_tables(reduced)
            _method_detail_summaries(reduced,notes)
        if phase>=9:
            _compact_diagnostic_bindings(reduced, notes, common)
        result = copy.deepcopy({key: value for key, value in envelope.items() if key != 'data'})
        result['data'] = reduced
        result['projection'] = _metadata(envelope, notes, common if phase >= 2 else {})
        if tabled:
            meta=result['projection']
            # Only verbose projection bookkeeping is compacted. The original
            # evidence ID, complete-report digest and omission manifest stay.
            meta['omitted_sections']=[]
            meta['omitted_section_list_truncated']=bool(notes)
            meta.pop('source_data_bytes',None)
            meta.pop('omitted_items',None)
            meta['limitations']='No entry approval or profitability is implied.'
            meta['metric_table_encoding']='metric_ref T/R: zero-based row R in data.diagnostic_metric_tables[T], using columns.'
        if memory_tabled:
            meta=result['projection']
            # The unchanged envelope already carries the original evidence ID
            # and authority; common_constraints declares all deduplicated flags.
            for key in ('source_evidence_id','entry_authority','automatic_promotion','limitations'):
                meta.pop(key,None)
            meta.pop('omitted_sections',None)
            meta.pop('omitted_section_list_truncated',None)
            meta['metric_table_encoding']='metric_ref T/R indexes diagnostic_metric_tables[T].rows[R] by columns.'
            meta['memory_table_encoding']='rows follow columns; memory_metric_index joins public_outcome_memory.memory_metrics; same_as merges additional.'
        if observation_bytes(result) <= TARGET_BYTES:
            return result
    result = _unavailable(envelope, name)
    # An unexpected oversized caller-owned summary is not silently shortened;
    # the unchanged runtime cap will reject it, preserving fail-closed behavior.
    return result
