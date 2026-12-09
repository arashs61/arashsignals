"""Learn a bounded extra risk filter from immutable published-signal outcomes.

Uses the existing purged, chronological profit/path trainer unchanged. The
predeclared rolling refit PROCEDURE has a future-only trial; every prediction
retains its own fresh, held-out-approved fit. No fit inherits another fit's
held-out approval. A validated procedure adds only an extra entry-risk veto.
"""
import hashlib
import json
import math
import threading
import time

from timeframes import TIMEFRAME_SECONDS
from trade_entry_model import train_trade_entry_model, score_trade_entry_candidate
from trade_outcome_model import candidate_features, _trade_metrics, CONSTRAINTS
import published_feedback as feedback

REVISION='published_outcome_learner_v57_1'
CHECKPOINTS=(50,100,200)
MIN_RECORDS=140
MIN_NEW_RECORDS=50
DAY=86400


def _json(v):return json.dumps(v,sort_keys=True,separators=(',',':'),allow_nan=False)
def _hash(v):return hashlib.sha256(_json(v).encode()).hexdigest()
def _proof(row):
    return _hash({k:row.get(k) for k in ('id','context_id','decision_time','label_end_time',
        'label_available_at','eligible','exclusion_reason','features','net_r','cost_r','receipt_digest','record_digest')})

def _training_proof(row, mature):
    if mature:return _proof(row)
    return _hash({k:row.get(k)for k in ('id','context_id','decision_time','features','receipt_digest','reserved_until')})

def _proof_valid(proof,rows):
    by_id={str(r['id']):r for r in rows}
    return all(k in by_id and by_id[k].get('status')!='REVOKED'
        and _training_proof(by_id[k],v['mature'])==v['digest']for k,v in proof.items())

def training_records(rows):
    """Use the declared future entry open for the existing path-label protocol.

    Publication time remains the prediction receipt time. The next eligible
    open is scheduled and known at publication; features stay frozen before it.
    No actual future fill/target becomes an input feature.
    """
    from target_path_model import label_path
    result=[]
    for raw in rows:
        row=dict(raw)
        if raw.get('entry_decision_time')and raw.get('candidate'):
            row['decision_time']=raw['entry_decision_time']
            row['candidate']={**raw['candidate'],'signal_time':raw['entry_decision_time']}
            row['target_path']=label_path(row)
        result.append(row)
    return result


def init_tables(con):
    con.executescript('''
      CREATE TABLE IF NOT EXISTS feedback_learner_models(
        id TEXT PRIMARY KEY,context_id TEXT NOT NULL,context_json TEXT NOT NULL,
        artifact_json TEXT NOT NULL,artifact_digest TEXT NOT NULL,proof_json TEXT NOT NULL,
        trained_at REAL NOT NULL,input_count INTEGER NOT NULL,state TEXT NOT NULL,
        reason TEXT NOT NULL,activated_at REAL NOT NULL DEFAULT 0);
      CREATE INDEX IF NOT EXISTS feedback_learner_context ON feedback_learner_models(context_id,trained_at);
      CREATE TABLE IF NOT EXISTS feedback_learner_predictions(
        signal_id INTEGER NOT NULL,model_id TEXT NOT NULL,context_id TEXT NOT NULL,
        observed_at REAL NOT NULL,selected INTEGER NOT NULL,score_json TEXT NOT NULL,
        prediction_digest TEXT NOT NULL,PRIMARY KEY(signal_id,model_id));
      CREATE TABLE IF NOT EXISTS feedback_learner_training(
        context_id TEXT PRIMARY KEY,lease_until REAL NOT NULL DEFAULT 0,
        next_due REAL NOT NULL DEFAULT 0,last_count INTEGER NOT NULL DEFAULT 0);
      CREATE TABLE IF NOT EXISTS feedback_learner_policies(
        context_id TEXT PRIMARY KEY,state TEXT NOT NULL,activated_at REAL NOT NULL DEFAULT 0,
        reason TEXT NOT NULL,updated_at REAL NOT NULL);
      CREATE TABLE IF NOT EXISTS feedback_learner_events(
        id TEXT PRIMARY KEY,model_id TEXT NOT NULL,kind TEXT NOT NULL,
        created_at REAL NOT NULL,payload_json TEXT NOT NULL);
    ''')


def _lower99(values):
    # Three predeclared looks; each uses the conservative 99% five-block bound.
    if len(values)<10:return None
    import numpy as np
    means=[float(np.mean(v))for v in np.array_split(values,5)]
    return float(np.mean(means)-4.604*np.std(means,ddof=1)/math.sqrt(5))


def prospective_evaluation(predictions,records,trained_at,now,*,checkpoint_limit=None):
    """Occupancy is selected before knowing outcomes; pending origins never vanish."""
    by_id={str(row['id']):row for row in records}
    origins=[];busy_until=0
    for pred in sorted(predictions,key=lambda p:(p['observed_at'],p['signal_id'])):
        row=by_id.get('published:'+str(pred['signal_id']))
        if row is None:return {'state':'invalid','reason':'prospective_origin_unavailable'}
        proof={'signal_id':pred['signal_id'],'model_id':pred['model_id'],'context_id':pred['context_id'],
            'observed_at':pred['observed_at'],'selected':pred['selected'],'score':json.loads(pred['score_json'])}
        if _hash(proof)!=pred['prediction_digest'] or row['context_id']!=pred['context_id']:
            return {'state':'invalid','reason':'prospective_receipt_changed'}
        trained=pred.get('trained_at',trained_at)
        if (not isinstance(pred['observed_at'],(int,float))or not math.isfinite(pred['observed_at'])
                or pred['observed_at']>now or math.ceil(pred['observed_at'])!=row['decision_time']
                or pred['observed_at']<trained or row['decision_time']<trained
                or row.get('label_available_at')and pred['observed_at']>=row['label_available_at']):
            return {'state':'invalid','reason':'nonprospective_prediction'}
        if row['decision_time']<busy_until:continue
        # Reserve a declared maximum interval, including unavailable/open rows.
        hold=float((row.get('features')or{}).get('max_hold_days')or 0)*86400
        seconds=TIMEFRAME_SECONDS[row['context']['timeframe']]
        if not 0<hold<=1200*seconds:return {'state':'invalid','reason':'hold_contract_missing'}
        busy_until=max(row['decision_time']+hold+3*seconds,float(row.get('reserved_until')or 0))
        origins.append((row,pred))
    checkpoint=(checkpoint_limit if checkpoint_limit in CHECKPOINTS and len(origins)>=checkpoint_limit
        else max((n for n in CHECKPOINTS if len(origins)>=n),default=0))
    if not checkpoint:return {'state':'collecting','origins':len(origins),'required':CHECKPOINTS[0]}
    window=origins[:checkpoint]
    if any(not r.get('label_available_at')or r['label_available_at']>now for r,p in window):
        return {'state':'pending','checkpoint':checkpoint,'origins':len(origins),'reason':'awaiting_original_origin_outcomes'}
    eligible=[(r,p)for r,p in window if r.get('eligible')is True and not r.get('exclusion_reason')]
    admitted=[r['net_r']for r,p in eligible if p['selected']]
    stress=[r['double_cost_net_r']for r,p in eligible if p['selected']]
    delta=[0. if p['selected']else -r['net_r']for r,p in eligible]
    metrics=_trade_metrics(admitted)
    checks={'qualified_origins':len(eligible)>=50,'selected_samples':len(admitted)>=30,
        'rejected_samples':len(eligible)-len(admitted)>=10,
        'bounded_exclusions':len(eligible)>=.8*checkpoint,
        'positive_selected_lower99':(_lower99(admitted)or -1)>0,
        'positive_stress_lower99':(_lower99(stress)or -1)>0,
        'positive_incremental_lower99':(_lower99(delta)or -1)>0,
        'stable_blocks':metrics['positive_blocks']>=CONSTRAINTS['minimum_positive_blocks'],
        'drawdown':metrics['max_drawdown_r']<=CONSTRAINTS['maximum_drawdown_r'],
        'profit_factor':(metrics['profit_factor']>=CONSTRAINTS['minimum_profit_factor']if metrics['profit_factor']is not None
            else bool(admitted)and all(v>=0 for v in admitted))}
    return {'state':'passed'if all(checks.values())else'not_passed','checkpoint':checkpoint,
        'origins':len(origins),'eligible':len(eligible),'metrics':metrics,'checks':checks,
        'incremental_lower99_r':_lower99(delta),'stress_lower99_r':_lower99(stress),
        'origin_digest':_hash([[_proof(r),p['prediction_digest']]for r,p in window]),'entry_authority':False}


class NumericalFeedbackLearner:
    def __init__(self,db,*,clock=time.time,trainer=train_trade_entry_model,scorer=score_trade_entry_candidate):
        self.db,self.clock,self.trainer,self.scorer=db,clock,trainer,scorer
        self.guard=threading.Lock()
        with db()as con:init_tables(con)

    def _event(self,con,model_id,kind,payload,now):
        con.execute('INSERT OR IGNORE INTO feedback_learner_events VALUES(?,?,?,?,?)',
            (_hash([model_id,kind,payload]),model_id,kind,now,_json(payload)))

    def _score(self,row,features,now):
        artifact=json.loads(row['artifact_json'])
        if _hash(artifact)!=row['artifact_digest']:return {'available':False,'reason':'stored_artifact_changed'}
        return self.scorer(artifact,features,context={**json.loads(row['context_json']),'as_of':int(now)})

    def apply(self,result,status,candles):
        """Additional AND gate, after the original entry reviewers have finished."""
        baseline=bool(result.get('ready'))and status.get('feedback_publication_eligible',True)is True
        status['feedback_baseline_ready']=baseline
        value={'revision':REVISION,'state':'collecting','entry_authority':False,
            'baseline_ready':baseline,'veto':False,'probability_kind':'estimated_costed_trade_profit_not_guaranteed'}
        candidate=result.get('candidate')
        if not candidate:return value
        try:
            meta=feedback.context_for(status,candidate,'server_native'if baseline else'server_shadow')
            features=candidate_features({**candidate,'decision_time':status['last_closed_time']+
                TIMEFRAME_SECONDS[candidate['timeframe']]},candles,candidate['timeframe'])
            with self.db()as con:
                policy=con.execute("SELECT * FROM feedback_learner_policies WHERE context_id=? AND state='ACTIVE'",(meta['context_id'],)).fetchone()
                row=con.execute("SELECT * FROM feedback_learner_models WHERE context_id=? AND state='FORWARD' ORDER BY trained_at DESC LIMIT 1",(meta['context_id'],)).fetchone()
            if row is None:return value
            training_rows=feedback.records(self.db,context_id=meta['context_id'],now=self.clock(),limit=5000)
            if not _proof_valid(json.loads(row['proof_json']),training_rows):
                return {**value,'state':'unavailable','reason':'training_evidence_changed'}
            score=self._score(row,features,self.clock())
            value.update(state=('active'if policy else'forward_trial')if score.get('available')else'unavailable',model_id=row['id'],
                probability_profit=score.get('probability_profit'),expected_net_r=score.get('expected_net_r'),
                reason=score.get('reason'),context_id=meta['context_id'])
            if score.get('available'):
                status['feedback_prediction']={'model_id':row['id'],'context_id':meta['context_id'],
                    'features_digest':_hash(features),'scored_at':self.clock()}
            if policy and baseline and score.get('available')and not score.get('approved'):
                result.update(ready=False,reason='learned_loss_risk')
                candidate['setup_reason']='learned_loss_risk';value['veto']=True
            return value
        except (ValueError,TypeError,KeyError,OverflowError):
            return {**value,'state':'unavailable','reason':'feedback_contract_unavailable'}

    def on_publish(self,con,signal_id,status,candidate,candles,observed_at):
        """Freeze exact fit predictions before any later outcome is knowable."""
        meta=feedback.context_for(status,candidate,candidate['signal_source'])
        features=candidate_features({**candidate,'decision_time':status['last_closed_time']+
            TIMEFRAME_SECONDS[candidate['timeframe']]},candles,candidate['timeframe'])
        # Freeze the exact fit used BEFORE publication, including when the
        # worker completes a newer fit concurrently. Never choose it afterward.
        frozen=status.get('feedback_prediction')or{}
        if (frozen.get('context_id')!=meta['context_id']or frozen.get('features_digest')!=_hash(features)
                or not isinstance(frozen.get('scored_at'),(int,float))or frozen['scored_at']>observed_at):return
        models=con.execute("SELECT * FROM feedback_learner_models WHERE id=? AND context_id=? AND state IN ('FORWARD','EXPIRED') AND trained_at<?",(frozen.get('model_id'),meta['context_id'],observed_at)).fetchall()
        for row in models:
            if row['trained_at']>=observed_at:continue
            score=self._score(row,features,observed_at)
            if not score.get('available'):continue
            compact={k:score.get(k)for k in ('available','approved','probability_profit','expected_net_r','reason')}
            proof={'signal_id':int(signal_id),'model_id':row['id'],'context_id':meta['context_id'],
                'observed_at':observed_at,'selected':int(score.get('approved')is True),'score':compact}
            con.execute('INSERT OR IGNORE INTO feedback_learner_predictions VALUES(?,?,?,?,?,?,?)',
                (signal_id,row['id'],meta['context_id'],observed_at,proof['selected'],_json(compact),_hash(proof)))
            con.execute("INSERT OR IGNORE INTO feedback_learner_policies VALUES(?,'COLLECTING',0,'awaiting_prospective_policy_trial',?)",(meta['context_id'],observed_at))

    def advance(self,now=None):
        """Bounded worker-only settlement, fitting, trials, activation and withdrawal."""
        if not self.guard.acquire(blocking=False):return {'state':'busy'}
        try:return self._advance(self.clock()if now is None else now)
        finally:self.guard.release()

    def _advance(self,now):
        feedback.collect(self.db,now=now,limit=128)
        records=feedback.records(self.db,now=now,limit=5000)
        groups={}
        for record in records:groups.setdefault(record['context_id'],[]).append(record)
        by_id={str(r['id']):r for r in records}
        with self.db()as con:
            models=[dict(r)for r in con.execute("SELECT * FROM feedback_learner_models WHERE state IN ('FORWARD','EXPIRED')")]
        valid_models={}
        for model in models:
            artifact=json.loads(model['artifact_json']);proof=json.loads(model['proof_json'])
            invalid=(_hash(artifact)!=model['artifact_digest']or artifact.get('approved')is not True
                or not _proof_valid(proof,records))
            with self.db()as con:
                if invalid:
                    con.execute("UPDATE feedback_learner_models SET state='INVALID',reason='training_evidence_or_artifact_invalid' WHERE id=?",(model['id'],))
                    con.execute("UPDATE feedback_learner_policies SET state='WITHDRAWN',reason='training_evidence_or_artifact_invalid',updated_at=? WHERE context_id=?",(now,model['context_id']))
                    self._event(con,model['id'],'WITHDRAW',{'reason':'training_evidence_or_artifact_invalid'},now);continue
                if now>=float(artifact.get('expires_at')or 0):
                    con.execute("UPDATE feedback_learner_models SET state='EXPIRED',reason='artifact_stale' WHERE id=?",(model['id'],))
            valid_models[model['id']]=model
        with self.db()as con:policies=[dict(r)for r in con.execute('SELECT * FROM feedback_learner_policies')]
        for policy in policies:
            if policy['state']=='WITHDRAWN':continue
            with self.db()as con:
                predictions=[dict(r)for r in con.execute('SELECT * FROM feedback_learner_predictions WHERE context_id=? ORDER BY observed_at,signal_id',(policy['context_id'],))]
            invalid=False
            for pred in predictions:
                model=valid_models.get(pred['model_id']);origin=by_id.get('published:'+str(pred['signal_id']))
                if model is None or origin is None:invalid=True;break
                score=self._score(model,origin['features'],pred['observed_at'])
                if (not score.get('available')or int(score.get('approved')is True)!=pred['selected']
                        or model['context_id']!=pred['context_id']):invalid=True;break
                pred['trained_at']=model['trained_at']
            trial=({'state':'invalid','reason':'prediction_fit_or_evidence_invalid'}if invalid else
                prospective_evaluation(predictions,groups.get(policy['context_id'],[]),0,now))
            if policy['state']=='ACTIVE'and not invalid:
                with self.db()as con:
                    activation=con.execute("SELECT payload_json FROM feedback_learner_events WHERE model_id=? AND kind='ACTIVATE' ORDER BY created_at DESC LIMIT 1",('policy:'+policy['context_id'],)).fetchone()
                if activation:
                    sealed=json.loads(activation[0])
                    current=prospective_evaluation(predictions,groups.get(policy['context_id'],[]),0,now,checkpoint_limit=sealed['checkpoint'])
                    if current.get('origin_digest')!=sealed.get('origin_digest'):
                        trial={'state':'invalid','reason':'activation_evidence_changed'}
            with self.db()as con:
                identity='policy:'+policy['context_id']
                if trial['state']=='invalid':
                    con.execute("UPDATE feedback_learner_policies SET state='WITHDRAWN',reason=?,updated_at=? WHERE context_id=?",(trial['reason'],now,policy['context_id']))
                    self._event(con,identity,'WITHDRAW',trial,now)
                elif policy['state']=='COLLECTING'and trial['state']in {'passed','not_passed'}:
                    key=_hash([identity,'CHECKPOINT',trial['checkpoint']])
                    con.execute('BEGIN IMMEDIATE')
                    prior=con.execute('SELECT payload_json FROM feedback_learner_events WHERE id=?',(key,)).fetchone()
                    if prior:trial=json.loads(prior[0])
                    else:con.execute('INSERT INTO feedback_learner_events VALUES(?,?,?,?,?)',(key,identity,'CHECKPOINT',now,_json(trial)))
                    fresh=any(m['context_id']==policy['context_id']and now<float(json.loads(m['artifact_json']).get('expires_at')or 0)for m in valid_models.values())
                    if trial['state']=='passed'and fresh:
                        con.execute("UPDATE feedback_learner_policies SET state='ACTIVE',reason='heldout_and_prospective_procedure_passed',activated_at=?,updated_at=? WHERE context_id=? AND state='COLLECTING'",(now,now,policy['context_id']))
                        self._event(con,identity,'ACTIVATE',trial,now)
                elif policy['state']=='ACTIVE':
                    # A fixed postactivation window monitors missed profitable
                    # origins as well as entered ones. Withdrawal returns to the
                    # original gates; it never reactivates this policy silently.
                    selected=[];busy=0
                    for p in predictions:
                        if p['observed_at']<policy['activated_at']:continue
                        r=by_id['published:'+str(p['signal_id'])]
                        if r['decision_time']<busy:continue
                        busy=r['reserved_until'];selected.append((r,p))
                    for block in range(len(selected)//30):
                        key=_hash([identity,'MONITOR',block])
                        if con.execute('SELECT 1 FROM feedback_learner_events WHERE id=?',(key,)).fetchone():continue
                        window=selected[block*30:(block+1)*30]
                        if not all(r.get('label_available_at')and r['label_available_at']<=now for r,p in window):break
                        eligible=[(r,p)for r,p in window if r.get('eligible')]
                        delta=[0. if p['selected']else -r['net_r']for r,p in eligible]
                        monitor={'window_origins':30,'block':block,'eligible':len(eligible),'delta_r':sum(delta)}
                        con.execute('INSERT INTO feedback_learner_events VALUES(?,?,?,?,?)',(key,identity,'MONITOR',now,_json(monitor)))
                        if len(eligible)>=24 and sum(delta)<0:
                            con.execute("UPDATE feedback_learner_policies SET state='WITHDRAWN',reason='postactivation_incremental_deterioration',updated_at=? WHERE context_id=?",(now,policy['context_id']))
                            self._event(con,identity,'WITHDRAW',{'reason':'postactivation_incremental_deterioration',**monitor},now)
                            break
        fitted=0
        for context_id,rows in sorted(groups.items()):
            if fitted>=1:break
            if not all(r.get('current_semantics_match',True)for r in rows):continue
            eligible=[r for r in rows if r.get('eligible')is True and not r.get('exclusion_reason')]
            if len(rows)<MIN_RECORDS or len(eligible)<MIN_RECORDS:continue
            with self.db()as con:
                con.execute('BEGIN IMMEDIATE')
                prior=con.execute('SELECT * FROM feedback_learner_training WHERE context_id=?',(context_id,)).fetchone()
                if prior and (prior['lease_until']>now or prior['next_due']>now or len(eligible)<prior['last_count']+MIN_NEW_RECORDS):continue
                con.execute('INSERT INTO feedback_learner_training VALUES(?,?,?,?) ON CONFLICT(context_id) DO UPDATE SET lease_until=excluded.lease_until,next_due=excluded.next_due,last_count=excluded.last_count',
                    (context_id,now+180,(int(now)//DAY+1)*DAY,len(eligible)))
            fitted+=1
            artifact=self.trainer(training_records(rows),context={**rows[0]['context'],'as_of':int(now)})
            digest=_hash(artifact);identifier=_hash([REVISION,context_id,digest])
            state='FORWARD'if artifact.get('available')is True and artifact.get('approved')is True else'RESEARCH'
            with self.db()as con:
                con.execute('INSERT OR IGNORE INTO feedback_learner_models VALUES(?,?,?,?,?,?,?,?,?,?,0)',
                    (identifier,context_id,_json(rows[0]['context']),_json(artifact),digest,
                     _json({str(r['id']):{'mature':r.get('eligible')is True,
                         'digest':_training_proof(r,r.get('eligible')is True)}for r in rows}),
                     now,len(rows),state,artifact.get('reason','research_unavailable')))
                con.execute('UPDATE feedback_learner_training SET lease_until=0 WHERE context_id=?',(context_id,))
                self._event(con,identifier,'TRAIN',{'state':state,'records':len(rows),'reason':artifact.get('reason')},now)
        return {'state':'completed','fitted':fitted,'contexts':len(groups)}

    def report(self,symbol,frame):
        rows=feedback.records(self.db,now=self.clock(),limit=5000)
        rows=[r for r in rows if r['context']['symbol']==symbol and r['context']['timeframe']==str(frame)]
        historical=len([r for r in rows if not r.get('current_semantics_match',True)])
        rows=[r for r in rows if r.get('current_semantics_match',True)]
        contexts={r['context_id']for r in rows}
        with self.db()as con:
            models=[dict(r)for r in con.execute('SELECT id,context_id,state,reason,trained_at,input_count,activated_at FROM feedback_learner_models ORDER BY trained_at DESC LIMIT 100')if r['context_id']in contexts]
            policies=[dict(r)for r in con.execute('SELECT * FROM feedback_learner_policies')if r['context_id']in contexts]
        eligible=sum(r.get('eligible')is True and not r.get('exclusion_reason')for r in rows)
        counts={}
        for r in rows:
            if r.get('eligible')and not r.get('exclusion_reason'):
                counts[r['context_id']]=counts.get(r['context_id'],0)+1
        maximum=max(counts.values(),default=0)
        active=sum(m['state']=='ACTIVE'for m in policies)
        withdrawn=sum(m['state']=='WITHDRAWN'for m in policies)
        state='active'if active else'withdrawn'if policies and withdrawn==len(policies)else'collecting'
        return {'revision':REVISION,'state':state,'withdrawn_filters':withdrawn,'historical_other_procedure_origins':historical,
            'published_origins':len(rows),'qualified_closed':eligible,'minimum_training_origins':MIN_RECORDS,
            'largest_same_context_closed':maximum,'remaining_training_origins':max(0,MIN_RECORDS-maximum),
            'per_context_progress':[{'context_id':key,'qualified_closed':value,'remaining':max(0,MIN_RECORDS-value)}for key,value in sorted(counts.items())],
            'model_count':len(models),
            'active_filters':active,'models':models[:4],'policies':policies[:4],
            'activation':'heldout_approved_fits_and_prospective_fixed_rolling_procedure',
            'prospective_checkpoints':list(CHECKPOINTS),'additional_veto_only':True,
            'entry_authority':False,'paid_ai_calls':0,'causal_error_diagnosis_verified':False,
            'historical_unreceipted_signals_used_for_training':False}
