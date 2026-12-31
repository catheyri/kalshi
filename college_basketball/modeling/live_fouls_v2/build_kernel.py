"""Generate an isolated, auditable derivative; never edit the frozen engine."""
from config import *
import inspect
import subprocess
import simulator

source = inspect.getsource(simulator.run_paths.py_func)
source = source.replace(
    "    late_scale=1.0,\n",
    "    late_scale=1.0,\n    calibration=np.array([1., 1., 1., 0., 1., 1., 1., 0.]),\n",
)
source = source.replace("stats = np.zeros((draws, 7))", "stats = np.zeros((draws, 27))")
source = source.replace(
    "        steps = 0\n",
    "        generated_fouls = np.zeros(2)\n        generated_turnovers = np.zeros(2)\n        ft_origin = 0\n        steps = 0\n",
)
source = source.replace(
    "                if period == 2:\n",
    """                if period == 1:
                    stats[n, 22] = s[H] + s[A]
                    stats[n, 23] = s[FTH] + s[FTA]
                    stats[n, 24] = s[FGH] + s[FGA]
                    stats[n, 25] = generated_fouls.sum()
                    stats[n, 26] = generated_turnovers.sum()
                if period == 2:
""",
)
source = source.replace(
    "                free_throw(s, np.random.random() < s[FTPROB])",
    """                if ft_origin > 0:
                    stats[n, 12 + ft_origin] += 1
                free_throw(s, np.random.random() < s[FTPROB])""",
)
source = source.replace(
    "                    q = ft_queue[queue_index]",
    "                    ft_origin = 0\n                    q = ft_queue[queue_index]",
)
source = source.replace(
    "            if s[SC] <= 0:\n",
    "            if s[SC] <= 0:\n                generated_turnovers[offense] += 1\n",
)
source = source.replace(
    "            scale = late_scale + (early_scale - late_scale) * blend\n            chance = 1 - (max(0.001, row[0])) ** (dt * pace / pace_ref * scale)",
    """            ci = 0 if period == 1 else 4
            common_multiplier = calibration[ci] ** blend
            shooting_multiplier = calibration[ci + 1] ** blend
            scale = late_scale + (early_scale * calibration[ci + 2] - late_scale) * blend
            mass = (1 - row[0]) + (common_multiplier - 1) * row[COMMON + 1] + (shooting_multiplier - 1) * (row[SHOOT2 + 1] + row[SHOOT3 + 1])
            intensity_multiplier = mass / max(1e-12, 1 - row[0])
            chance = 1 - (max(0.001, row[0])) ** (dt * pace / pace_ref * scale * intensity_multiplier)""",
)
source = source.replace(
    "u = np.random.random() * (1 - row[0])", "u = np.random.random() * mass"
)
source = source.replace(
    "cum += row[k + 1]",
    "cum += row[k + 1] * (common_multiplier if k == COMMON else shooting_multiplier if k == SHOOT2 or k == SHOOT3 else 1.0)",
)
source = source.replace(
    "                    + offset[offense]\n",
    "                    + offset[offense] + calibration[ci + 3] * blend\n",
)
source = source.replace(
    "                shot(s, value, made, np.random.random() < 0.92, ao, ftprob[offense])",
    """                if ao:
                    generated_fouls[defense] += 1
                    stats[n, 19] += 1
                    ft_origin = 3
                    if s[FH + defense] == 6:
                        stats[n, 20] += 1
                    if s[FH + defense] == 9:
                        stats[n, 21] += 1
                shot(s, value, made, np.random.random() < 0.92, ao, ftprob[offense])""",
)
source = source.replace(
    "            elif action == TURNOVER:\n",
    "            elif action == TURNOVER:\n                generated_turnovers[offense] += 1\n",
)
source = source.replace(
    "            elif action == COMMON:\n",
    """            elif action == COMMON:
                ft_origin = 1
                generated_fouls[defense] += 1
                stats[n, 16] += 1
                if s[FH + defense] == 6:
                    stats[n, 20] += 1
                if s[FH + defense] == 9:
                    stats[n, 21] += 1
""",
)
source = source.replace(
    "            elif action == SHOOT2 or action == SHOOT3:\n",
    """            elif action == SHOOT2 or action == SHOOT3:
                ft_origin = 2
                generated_fouls[defense] += 1
                stats[n, 17] += 1
                if s[FH + defense] == 6:
                    stats[n, 20] += 1
                if s[FH + defense] == 9:
                    stats[n, 21] += 1
""",
)
source = source.replace(
    "            elif action == OFFENSIVE:\n",
    """            elif action == OFFENSIVE:
                generated_fouls[offense] += 1
                generated_turnovers[offense] += 1
                stats[n, 18] += 1
                if s[FH + offense] == 6:
                    stats[n, 20] += 1
                if s[FH + offense] == 9:
                    stats[n, 21] += 1
""",
)
source = source.replace(
    "        stats[n, 6] = s[P]\n",
    """        stats[n, 6] = s[P]
        stats[n, 7:9] = s[FGH:FGA+1]
        stats[n, 9:11] = generated_fouls
        stats[n, 11:13] = generated_turnovers
""",
)
header = '"""Generated derivative of live_v1.run_paths; see build_kernel.py. Isolated candidate."""\nfrom common import np\nfrom rules import *\nfrom behavior import time_bin, lead_bin, shot_bin\nfrom simulator import adjusted_probability\nfrom numba import njit\n\n'
(HERE / "kernel.py").write_text(header + source)
subprocess.run(["black", str(HERE / "kernel.py"), "--quiet"], check=True)
write(
    OUT / "kernel_provenance.json",
    dict(
        original_sha256=sha(HERE.parent / "live_v1/simulator.py"),
        generator_sha256=sha(HERE / "build_kernel.py"),
        generated_sha256=sha(HERE / "kernel.py"),
    ),
)
