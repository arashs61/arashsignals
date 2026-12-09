"""Grounded entity/event diagnostics; never relax the native headline-risk veto."""
import hashlib
import json
import re

REVISION='news_entity_event_shadow_v43'
RISK=re.compile(r'\b(hack(?:ed)?|exploit(?:ed)?|delist(?:ing|ed)?|insolven(?:t|cy)|bankrupt(?:cy)?|outage|halt(?:ed)?)\b',re.I)
TRANSFER=re.compile(r'\b(send(?:s|ing)?|sent|moves?|moved|transfers?|transferred|launder(?:ed|ing)?)\b',re.I)
UNCERTAIN=re.compile(r'\b(denies?|rumou?rs?|unconfirmed|unverified|alleged|false\s+claim)\b',re.I)
MACRO=re.compile(r'\b(FOMC|CPI|payrolls|interest\s+rates?|monetary\s+policy|federal\s+reserve)\b',re.I)


def classify_article(article,asset,aliases,*,as_of):
    title=str(article.get('title') or '')[:1500]
    try:
        published=float(article['published_at']);received=float(article['first_seen_at'])
        if not 0<published<=as_of or not 0<received<=as_of or as_of-published>72*3600:return None
    except (KeyError,ValueError,TypeError):return None
    names=tuple(dict.fromkeys((str(asset),*aliases)))
    mention=any(re.search(r'(?<!\w)'+re.escape(n)+r'(?!\w)',title,re.I) for n in names if len(n)>2)
    risk=bool(RISK.search(title));transfer=bool(TRANSFER.search(title));uncertain=bool(UNCERTAIN.search(title))
    target='|'.join(re.escape(n) for n in names if len(n)>2)
    direct=bool(target and (re.search(r'(?:'+target+r')(?:\s+(?:network|mainnet|blockchain|exchange|token))?\s+(?:(?:was|is|has\s+been)\s+)?(?:hacked|exploited|halted|delisted|suffers?\s+(?:an?\s+)?(?:hack|exploit|outage))\b',title,re.I)
        or re.search(r'\b(?:attack|exploit|hack|outage)\s+(?:on|of|at)\s+(?:the\s+)?(?:'+target+r')\b',title,re.I)))
    if MACRO.search(title):assessment,relation,event='macro_event','market_wide','macro'
    elif not mention:assessment,relation,event='not_relevant','not_established','other'
    elif uncertain and risk:assessment,relation,event='uncertain','unverified_target','reported_risk'
    elif risk and transfer and not direct:assessment,relation,event='uncertain','instrument_transfer_not_direct_attack_evidence','risk_proceeds_transfer'
    elif risk and direct:assessment,relation,event='direct_risk','direct_target','security_or_venue_risk'
    elif risk:assessment,relation,event='uncertain','asset_mentioned_target_unclear','reported_risk'
    else:assessment,relation,event='information','asset_mentioned','market_information'
    return {'article_id':hashlib.sha256(str(article.get('url') or title).encode()).hexdigest(),
      'assessment':assessment,'entity_relation':relation,'event_type':event,
      'severity':'elevated' if assessment=='direct_risk' else 'unknown' if assessment=='uncertain' else 'not_assessed',
      'published_at':published,'first_seen_at':received,'grounded_terms':sorted(set(m.group(0).lower() for m in RISK.finditer(title))),
      'source_url':str(article.get('url') or '')[:1200],
      'reason':'Rule-grounded headline evidence; article body, incident attribution and market impact are not independently verified.'}


def assess_news(articles,asset,aliases=(),*,as_of):
    rows=[];seen=set()
    for article in list(articles)[:50]:
        row=classify_article(article,asset,aliases,as_of=as_of)
        if row and row['article_id'] not in seen:seen.add(row['article_id']);rows.append(row)
    result={'revision':REVISION,'mode':'shadow','entry_authority':False,'native_veto_unchanged':True,
      'articles':rows,'direct_risks':sum(r['assessment']=='direct_risk' for r in rows),
      'uncertain_relationships':sum(r['assessment']=='uncertain' for r in rows),
      'unknown_is_not_clear':True,'method':'grounded_entity_event_rules_not_trained_sentiment',
      'validated_accuracy':None,'reason':'requires_independent_labeled_news_evaluation_before_policy_change'}
    result['evidence_digest']=hashlib.sha256(json.dumps(result,sort_keys=True).encode()).hexdigest()
    return result
