"""Export checkpoint comparisons from the locked historical evaluation."""
from market_context import *
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


def main():
    result=read(OUT/"summary.json"); table=result["summaries"]
    fig,axes=plt.subplots(2,3,figsize=(15,8),sharex=True,layout="constrained")
    labels=["Pregame","H1 10:00","Halftime","H2 10:00","H2 2:00","H2 0:30"]
    for row,split in enumerate(["test_mar_apr_2026","replication_2027"]):
        for col,(target,metric) in enumerate([("winner","win_brier"),("total","total_crps"),("margin","margin_crps")]):
            ax=axes[row,col]; prior=result["selection"][target]
            for arm,label,color in [("default__model","Current default","#68747b"),
                ("default__"+prior,"Selected market prior","#1976a3"),
                ("repaired__"+prior,"Market prior + tempo/clock repair","#d57925")]:
                yy=[table[split+"/"+cp]["arms"][arm][metric] for cp in CHECKPOINTS]
                ax.plot(range(6),yy,label=label,color=color,marker="o",markersize=4,linewidth=2)
            ax.set_title(("March–April 2026" if row==0 else "2027 season")+" · "+target.title())
            ax.set_ylabel("Brier loss ↓" if target=="winner" else "CRPS ↓")
            ax.set_xticks(range(6),labels,rotation=25,ha="right")
            ax.grid(axis="y",alpha=.2)
            ax.spines[["right","top"]].set_visible(False)
    handles,legend=axes[0,0].get_legend_handles_labels()
    fig.legend(handles,legend,loc="outside lower center",ncol=3,frameon=False)
    fig.suptitle("Market-informed priors across the game\n700 historical evaluation games; choices frozen on 200 development games",fontsize=16)
    fig.savefig(HERE/"checkpoint_comparison.png",dpi=180)
    fig.savefig(HERE/"checkpoint_comparison.svg")
    plt.close(fig)


if __name__=="__main__":main()
