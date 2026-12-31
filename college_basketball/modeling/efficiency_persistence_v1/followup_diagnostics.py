"""Exploratory own-team versus shared-game persistence and component checks."""
from analyze import *


def single_signal(x, signal, y, seasons, gids, days):
    tr=seasons==2025
    te=seasons==2026
    assert not set(gids[tr]) & set(gids[te])
    assert max(days[tr]) < min(days[te])
    xx=np.c_[x,signal]
    base=x@fit(x[tr],y[tr]); pred=xx@fit(xx[tr],y[tr])
    names=[f'control_{i}' for i in range(x.shape[1])]+['early_signal']
    diff=(pred[te]-y[te])**2-(base[te]-y[te])**2
    return dict(train_games=len(set(gids[tr])),test_games=len(set(gids[te])),
                raw_correlation=float(np.corrcoef(signal[te],y[te])[0,1]),
                train_slope=coefficient_intervals(xx[tr],y[tr],gids[tr],names)['early_signal'],
                test_descriptive_slope=coefficient_intervals(xx[te],y[te],gids[te],names)['early_signal'],
                baseline=metrics(y[te],base[te]),updated=metrics(y[te],pred[te]),
                rmse_improvement_pct=100*(1-metrics(y[te],pred[te])['rmse']/metrics(y[te],base[te])['rmse']),
                mse_change_week_bootstrap=loss_interval(diff,days[te]//7))


def main():
    with duckdb.connect() as c:
        q=c.execute('select * from read_parquet(?) order by task,season,game_id,side',[str(DATA/'analysis_rows.parquet')])
        names=[v[0] for v in q.description]
        allrows=[dict(zip(names,r)) for r in q.fetchall()]
    report=dict(exploratory=True,created_at_utc=now(),tasks={})
    for name in read(HERE/'protocol.json')['tasks']:
        rows=[r for r in allrows if r['task']==name]
        x=np.array([r['xbase'] for r in rows])
        signal=np.array([r['early_surprise'] for r in rows])
        y=np.array([r['future_ppp'] for r in rows])
        seasons=np.array([r['season'] for r in rows]);gids=np.array([r['game_id'] for r in rows]);days=np.array([r['day'] for r in rows])
        result={'own_only':single_signal(x,signal,y,seasons,gids,days),'component_persistence':{}}
        # Component persistence is conditional on pregame PPP, not a complete
        # component-specific team/opponent prior: exploratory, not a hot-hand test.
        for j,label in enumerate(COMPONENTS):
            s=np.array([r['comp'][j] for r in rows],float)
            f=np.array([r['future_comp'][j] for r in rows],float)
            m=np.isfinite(s)&np.isfinite(f)
            result['component_persistence'][label]=single_signal(x[m],s[m],f[m],seasons[m],gids[m],days[m])
        games={}
        for r in rows:
            games.setdefault(r['game_id'],[]).append(r)
        combined=[]
        for gid,rs in games.items():
            assert len(rs)==2 and {r['side'] for r in rs}=={0,1}
            a,b=rs
            base=[1,(a['prior']+b['prior'])/2-1.05,abs(a['prior']-b['prior']),a['xbase'][3],a['xbase'][5]]
            if len(a['xbase'])>6:
                base += [(a['xbase'][6]+b['xbase'][6])/2,abs(a['xbase'][6]-b['xbase'][6])]
            early=sum(r['early_points'] for r in rs)/sum(r['early_n'] for r in rs)
            future=sum(r['future_points'] for r in rs)/sum(r['future_n'] for r in rs)
            combined.append((base,early-(a['prior']+b['prior'])/2,future,a['season'],gid,a['day']))
        xx,ss,yy,se,gg,dd=[np.array(v) for v in zip(*combined)]
        result['combined_game']=single_signal(xx,ss,yy,se,gg,dd)
        report['tasks'][name]=result
        print(name,'own',result['own_only']['test_descriptive_slope'],
              'combined',result['combined_game']['test_descriptive_slope'],
              'own RMSE gain',result['own_only']['rmse_improvement_pct'],
              'combined RMSE gain',result['combined_game']['rmse_improvement_pct'],flush=True)
    report['analysis_sha256']=sha(OUT/'analysis.json')
    report['script_sha256']=sha(__file__)
    report['defaults_changed']=False
    write(OUT/'followup_diagnostics.json',report)


if __name__=='__main__':
    main()
