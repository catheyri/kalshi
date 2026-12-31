from experiment import *
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def save(fig,name):
    fig.savefig(HERE/(name+".png"),dpi=180)
    path=HERE/(name+".svg");fig.savefig(path)
    path.write_text("\n".join(line.rstrip()for line in path.read_text().splitlines())+"\n")
    plt.close(fig)


def main():
    a=read(OUT/"anchor_results.json");dev=read(OUT/"anchor_selection_locked.json")["development_metrics"]
    fig,axes=plt.subplots(1,3,figsize=(13,4),layout="constrained")
    for ax,(target,metric,family)in zip(axes,[("winner","win_brier","winner"),("total","total_crps","joint"),("margin","margin_crps","joint")]):
        for split,label,color in [("development","Development (1,000)","#77838d"),("test_mar_apr_2026","March–April (200)","#1976a3"),("replication_2027","November–December (600)","#c27125")]:
            vals=[dev[target][str(w)] if split=="development"else a["summaries"][split+"/primary"]["metrics"][family+"_"+str(w)][metric]for w in [50,75,100]]
            ax.plot([50,75,100],np.asarray(vals)-vals[0],marker="o",label=label,color=color)
        ax.axhline(0,color="black",linewidth=.7);ax.set_xticks([50,75,100],["50%","75%","100%"])
        ax.set_title(target.title());ax.set_ylabel("Loss change versus 50% ↓");ax.set_xlabel("Fraction of fitted PPP adjustment")
        ax.spines[["top","right"]].set_visible(False);ax.grid(axis="y",alpha=.2)
    fig.legend(*axes[0].get_legend_handles_labels(),loc="outside lower center",ncol=3,frameon=False)
    fig.suptitle("Stronger anchoring before the provisional 4:00 cutoff\nPoint estimates; choices made on development only")
    save(fig,"anchor_weights")
    r=read(OUT/"tail_results.json");fig,axes=plt.subplots(2,2,figsize=(12,8),layout="constrained")
    colors=["#68747b","#1976a3","#b45eab","#d57925"]
    for ri,target in enumerate(["total","margin"]):
        for ci,cp in enumerate(["pregame","halftime"]):
            ax=axes[ri,ci];rows=r["calibration_counts"][target][cp]
            for j,(family,label)in enumerate([("native","Native simulator"),("normal","Calibrated normal"),("student_t","Student-t"),("skew_normal","Skew-normal")]):
                ax.bar(np.array([0,1])+(j-1.5)*.16,[rows[family][q]["predicted"]for q in ["1","99"]],width=.15,color=colors[j],label=label)
            observed=np.array([rows["native"][q]["observed"]for q in ["1","99"]])
            limits=np.array([rows["native"][q]["observed_count_game_ci95"]for q in ["1","99"]]).T
            ax.errorbar([0,1],observed,yerr=np.maximum(0,np.stack([observed-limits[0],limits[1]-observed])),fmt="ko",capsize=5,label="Observed + game-bootstrap 95% CI")
            ax.set_xticks([0,1],["Lower 1% threshold","Upper 1% threshold"])
            ax.set_ylabel("Games beyond the shared threshold")
            ax.set_title(target.title()+" · "+cp+f" ({rows['native']['1']['games']} games)")
            ax.spines[["top","right"]].set_visible(False);ax.grid(axis="y",alpha=.2)
    fig.legend(*axes[0,0].get_legend_handles_labels(),loc="outside lower center",ncol=3,frameon=False)
    fig.suptitle("Final-outcome tails after development-selected market anchoring\nExpected and observed counts; integer scores include overtime")
    save(fig,"tail_calibration")


if __name__=="__main__":main()
