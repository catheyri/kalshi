import unittest
from copy import deepcopy
from ordering import prepare, solve
from reconstruct import normalize
from source_control_dependencies import constrain_from_turnover_shots
from test_reconstruct import event, game


def fixture():
    rows = game([
        event('Three Point Jumper', clock='00:03', result='missed', value=3, text='Shooter, 3pt jumpshot missed'),
        event('Three Point Jumper', clock='00:00', result='missed', value=3, text='Shooter, 3pt jumpshot fromturnover; missed'),
        event('Defensive Rebound','B',clock='00:00',text='Defender, rebound defensive'),
        event('Turnover','B',clock='00:00',text='Defender, turnover badpass'),
        event('Steal',clock='00:00',text='Shooter, steal'),
        event('Deadball Rebound',clock='00:00',text='Team, rebound offensivedeadball')])
    rows.insert(0,{**event('Layup','B',clock='00:31',result='made',value=2,text='Defender, 2pt layup made'),'game_play_number':0})
    return rows


def evaluate(rows):
    es=normalize(rows,lambda *a,**kw:None)
    actions=prepare(es,lambda *a,**kw:None,lambda *a:None)
    logs=[]
    out=constrain_from_turnover_shots(actions,es,lambda *a:logs.append(a))
    return actions,out,es,logs


class FromTurnoverTests(unittest.TestCase):
    def test_explicit_named_event_proof_resolves_horn_alternative(self):
        actions,out,es,logs=evaluate(fixture())
        self.assertIn(4,next(a for a in out if a['id']==2)['must_follow_ids'])
        for aa in (actions,out):
            for a in aa:
                if a['period']==1 and a['id']>0:a['time']=1200
            start=normalize([{**event('won Jumpball','B',clock='20:00'),'game_play_number':-1}],lambda *a,**kw:None)[0]
            aa.insert(0,{**start,'events':[start]})
        issues=[]
        old=solve(actions,['A','B'],[1],lambda c,*a,**kw:issues.append(c),lambda *a:None)
        self.assertIsNone(old);self.assertIn('ambiguous_possession_count',issues)
        new=solve(out,['A','B'],[1],lambda *a,**kw:None,lambda *a:None)
        self.assertEqual(new['period_counts'],[(2,2)])
        self.assertEqual([e['id']for a in actions for e in a['events']],[e['id']for a in out for e in a['events']])
        self.assertEqual([e['id']for e in logs[0][1]],[0,1,4,5,2])

    def test_missing_tag_named_identity_or_steal_blocks(self):
        for what in ['tag','player','steal','team']:
            rows=fixture()
            if what=='tag':rows[2]['event_description']='Shooter, 3pt jumpshot missed'
            elif what=='player':rows[5]['event_description']='Different Player, steal'
            elif what=='steal':rows.pop(5)
            else:rows[4]['event_team']='A'
            self.assertFalse(evaluate(rows)[3],what)

    def test_competing_turnover_or_steal_is_not_selected(self):
        for kind,team,text in [('Turnover','B','Other, turnover lostball'),('Turnover','A','Shooter, turnover lostball'),('Steal','A','Other, steal')]:
            rows=fixture();rows.append({**event(kind,team,clock='00:00',text=text),'game_play_number':99})
            self.assertFalse(evaluate(rows)[3])

    def test_clock_repair_and_nonlive_turnover_block(self):
        for what in ['clock','repair','lane','offensive']:
            rows=fixture()
            if what=='clock':rows[5]['clock']='00:01'
            elif what=='repair':rows[4]['_canonical_clock']='00:01'
            elif what=='lane':rows[4]['event_description']='Defender, turnover laneviolation'
            else:rows[4]['event_description']='Defender, turnover offensive'
            self.assertFalse(evaluate(rows)[3],what)

    def test_absent_positive_origin_does_not_use_tag_and_clock_as_proof(self):
        rows=fixture()[1:]
        self.assertFalse(evaluate(rows)[3])

    def test_an_earlier_turnover_can_be_the_tagged_shots_origin(self):
        # Prior opponent TO -> tagged own FG -> a new same-clock opponent TO.
        for gid,prior_clock,current_clock in [('401817457','00:17','00:13'),
                ('401721793','02:29','01:59'),('401724707','04:52','04:31'),
                ('401824131','12:07','12:04')]:
            rows=game([event('Layup','B',clock='19:00',result='made',value=2,text='Defender, 2pt layup made'),
                event('Turnover','B',clock=prior_clock,text='Defender, turnover lostball'),
                event('Steal',clock=prior_clock,text='Shooter, steal'),
                event('Layup',clock=current_clock,result='made',value=2,text='Shooter, 2pt layup fromturnover; made'),
                event('Turnover','B',clock=current_clock,text='Defender, turnover lostball'),
                event('Steal',clock=current_clock,text='Shooter, steal')])
            old,out,_,logs=evaluate(rows)
            self.assertFalse(logs,gid)
            self.assertEqual(old,out,gid)

    def test_intervening_control_or_award_blocks_origin_proof(self):
        for kind,team,text,result,value in [('Defensive Rebound','B','Defender, rebound defensive',None,None),
                ('Commits Foul','B','Defender, foul personal',None,None),
                ('Layup','A','Shooter, 2pt layup made','made',2),
                ('Steal','A','Shooter, steal',None,None)]:
            rows=fixture();rows.append({**event(kind,team,clock='00:15',text=text,result=result,value=value),'game_play_number':99})
            self.assertFalse(evaluate(rows)[3],kind)

    def test_retained_or_clock_corrected_basket_does_not_prove_new_origin(self):
        rows=fixture();actions,_,es,_=evaluate(rows)
        anchor=next(a for a in actions if a['id']==0)
        anchor['retention_candidate']=True
        logs=[];constrain_from_turnover_shots(actions,es,lambda *a:logs.append(a))
        self.assertFalse(logs)
        rows=fixture();rows[0]['_canonical_clock']='00:30'
        self.assertFalse(evaluate(rows)[3])

    def test_future_constituent_or_predecessor_cannot_supply_prior_origin(self):
        for mode in ['constituent','dependency','missing_dependency']:
            actions,_,es,_=evaluate(fixture());anchor=next(a for a in actions if a['id']==0)
            if mode=='constituent':anchor['events'][0]['time']=1200
            elif mode=='dependency':anchor['must_follow_ids']=[2]
            else:anchor['must_follow_ids']=[999]
            logs=[];constrain_from_turnover_shots(actions,es,lambda *a:logs.append(a))
            self.assertFalse(logs,mode)

    def test_input_is_unchanged(self):
        rows=fixture();actions,_,es,_=evaluate(rows);before=deepcopy((actions,es))
        constrain_from_turnover_shots(actions,es,lambda *a:None)
        self.assertEqual((actions,es),before)


if __name__=='__main__':unittest.main()
