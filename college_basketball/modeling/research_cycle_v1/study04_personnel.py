from common import *
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import lsqr


def player_design(games,delta):
    players=sorted({p for g in games for p in delta[g['game_id']]});index={p:i for i,p in enumerate(players)}
    rows=[];cols=[];vals=[]
    for i,g in enumerate(games):
        for p,v in delta[g['game_id']].items():
            if v:rows.append(i);cols.append(index[p]);vals.append(v)
    return coo_matrix((vals,(rows,cols)),shape=(len(games),len(players))).tocsr(),players


def predict(games,x,season,penalty):
    ids=np.array([i for i,g in enumerate(games) if g['season']==season]);weeks=np.array([(g['day']+3)//7 for g in games]);days=np.array([g['day'] for g in games])
    base=np.array([g['baseline_prediction'] for g in games]);y=np.array([(g['target']-g['baseline_prediction']) if g['target'] is not None else 0 for g in games]);w=np.array([g['reliability_weight'] if g['target'] is not None else 0 for g in games])
    p=base.copy();diagnostics=[]
    for week in np.unique(weeks[ids]):
        current=ids[weeks[ids]==week];cutoff=week*7-3-2
        train=(days<=cutoff)&(w>0)
        xx=x[train].multiply(np.sqrt(w[train])[:,None]).tocsr()
        fit=lsqr(xx,y[train]*np.sqrt(w[train]),damp=np.sqrt(penalty),atol=1e-9,btol=1e-9,iter_lim=500)
        if fit[1] not in [0,1,2,4,5]:raise ValueError('Sparse fit failed '+str(fit[1]))
        p[current]+=x[current]@fit[0]
        diagnostics.append({'week':int(week),'latest_allowed_day':int(cutoff),'first_forecast_day':int(days[current].min()),'training_games':int(train.sum()),'iterations':fit[2]})
        assert cutoff<=days[current].min()-2
    return p[ids],diagnostics


def players():
    out=RESULTS/'04_players'
    if out.exists():raise ValueError('Refuse overwrite')
    games=load();delta=json.loads((DATA/'player_delta.json').read_text());x,vocab=player_design(games,delta);out.mkdir()
    penalties=[.1,1.,10.,100.]
    write(out/'manifest.json',{'created_at':now(),'penalties':penalties,'selection':'2025 strict MAE; baseline allowed',
        'code_hashes':{p.name:sha(p) for p in [HERE/'common.py',Path(__file__)]},'games_sha256':sha(DATA/'games.json'),'player_delta_sha256':sha(DATA/'player_delta.json'),
        'player_ids':len(vocab),'weekly_refit':'All past years and current games through Monday minus two UTC dates; no current-week fitting.'})
    base=np.load(DATA/'baseline.npz');val=season_games(games,2025);tg=season_games(games,2026)
    grid=[{'name':'baseline',**evaluate(val,base['p2025'])}];vp={};tp={};audit={}
    for penalty in penalties:
        name='ridge_'+str(penalty);p,a=predict(games,x,2025,penalty);vp[name]=p;audit['v_'+name]=a;grid.append({'name':name,**evaluate(val,p)})
    selected=min(grid,key=lambda r:r['mae'])['name'];write(out/'selection.json',{'locked_at':now(),'selected':selected,'grid':grid})
    result={}
    for penalty in penalties:
        name='ridge_'+str(penalty);p,a=predict(games,x,2026,penalty);tp[name]=p;audit['t_'+name]=a
        result[name]={'overall':evaluate(tg,p),'slices':slices(tg,p),'minus_baseline':paired_interval(tg,p,base['p2026'])}
    result['baseline']={'overall':evaluate(tg,base['p2026']),'slices':slices(tg,base['p2026'])}
    coverage={str(s):{'games':len(season_games(games,s)),'nonzero_player_change_rows':int(np.count_nonzero(np.asarray(x[[i for i,g in enumerate(games) if g['season']==s]].getnnz(axis=1))))} for s in [2024,2025,2026]}
    write(out/'comparison.json',{'selected':selected,'models':result,'coverage':coverage});write(out/'temporal_audit.json',audit)
    np.savez_compressed(DATA/'04_players.npz',**{'v_'+k:v for k,v in vp.items()},**{'t_'+k:v for k,v in tp.items()})
    print('04_players',selected,result[selected]['overall'],coverage,flush=True)

if __name__=='__main__':
    players()
    study_mean('04_conditional_drift',[{'name':'baseline'},
        {'name':'rotation_q5','options':{'rotation_q':5.}},
        {'name':'rotation_q20','options':{'rotation_q':20.}},
        {'name':'ou60','options':{'ou_days':60.}},
        {'name':'ou120','options':{'ou_days':120.}},
        {'name':'ou240','options':{'ou_days':240.}}])
