"""Check the full model labels against invariants and the frozen benchmark."""
from collections import Counter
import json
import math

from build_game_dataset import ROOT,HERE,sha,source_contract,write_json


def main():
    data=ROOT/'data/modeling/pace_v0'
    summary=json.loads((data/'dataset_summary.json').read_text())
    assert summary['complete'], 'Incomplete dataset'
    assert summary['label_sha256']==sha(data/'game_labels.json'), 'Changed labels'
    assert source_contract()==json.loads((data/'input_contract.json').read_text()), 'Changed inputs'
    labels=json.loads((data/'game_labels.json').read_text())
    schedule=json.loads((data/'schedule.json').read_text())
    by_id={g['game_id']:g for g in labels}
    assert len(by_id)==len(labels)==len(schedule)==summary['scheduled_games']
    assert set(by_id)=={g['game_id'] for g in schedule}
    for g in labels:
        if g['tier']=='unavailable':
            assert g['regulation_pace'] is None and g['reliability_weight']==0
            continue
        assert math.isfinite(g['regulation_pace']) and g['regulation_pace']>0
        reg=[c for p,c in zip(g['period_numbers'],g['period_counts']) if p in [1,2]]
        assert len(reg)==2
        expected=sum(sum(c.values() if isinstance(c,dict) else c)/2 for c in reg)
        assert g['regulation_pace']==expected
        if g['tier']=='strict':
            assert g['strict_eligible'] and g['reliability_weight']==1
            assert g['pace_per_40']==g['strict_pace_per_40']
        else:
            assert g['tier']=='estimated' and not g['strict_eligible']
            assert 0<g['reliability_weight']<1
    reference=ROOT/'data/possession/v3_2/holdout/65ea6fbf63df'
    checked=Counter()
    for p in sorted(reference.glob('*.json')):
        if not p.stem.isdigit():continue
        old=json.loads(p.read_text());g=by_id[p.stem]
        q=old['quality'];r=old['reconstruction']
        assert g['strict_eligible']==q['eligible_for_pace'], p.name
        if q['eligible_for_pace']:
            assert g['tier']=='strict' and g['pace_per_40']==q['pace_per_40'], p.name
            assert g['period_counts']==r['period_count_proof'], p.name
        checked['strict_reference_games']+=1
        checked['strict_reference_eligible']+=int(q['eligible_for_pace'])
    approximate=ROOT/'data/possession/approximate/v2/game_labels.json'
    for old in json.loads(approximate.read_text()):
        g=by_id[old['game_id']]
        for key in ['tier','reliability_weight','pace_per_40','regulation_pace']:
            assert g[key]==old[key], (old['game_id'],key,g[key],old[key])
        checked['approximate_reference_games']+=1
    assert checked['strict_reference_games']==1000 and checked['strict_reference_eligible']==885
    assert checked['approximate_reference_games']==1000
    audit={'passed':True,'scheduled_and_labeled_games':len(labels),'checks':dict(checked),
           'invariants':['unique schedule identity and complete denominator','unavailable targets excluded',
                         'first-two-period proofs exactly match regulation targets','strict labels retained at unit weight',
                         'estimated labels strictly lower weighted','raw sources and frozen engine/cache hashes unchanged'],
           'label_sha256':summary['label_sha256'],'approximate_reference_sha256':sha(approximate),
           'full_population':dict(Counter(g['tier'] for g in labels)),
           'unavailable_reasons':dict(Counter(g.get('reason','unspecified') for g in labels if g['tier']=='unavailable'))}
    write_json(HERE/'results/pace_v0/data_audit.json',audit)
    print(json.dumps(audit,indent=2))


if __name__=='__main__':main()
