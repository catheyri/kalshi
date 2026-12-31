from settings import *
from volume_model import VolumeSimulator
import inspect,subprocess

s=(HERE/'volume_kernel.py').read_text()
s=s.replace('    calibration=np.array([1.0, 1.0, 1.0, 0.0, 1.0, 1.0, 1.0, 0.0]),','    calibration=np.array([[1.,1.,1.,0.,1.,0.,0.],[1.,1.,1.,0.,1.,0.,0.],[1.,1.,1.,0.,1.,0.,0.]]),')
s=s.replace('            ci = 0 if period == 1 else 4','            ci = 0 if period == 1 else 1 if period == 2 else 2')
s=s.replace('calibration[ci]','calibration[ci, 0]').replace('calibration[ci + 1]','calibration[ci, 1]').replace('calibration[ci + 2]','calibration[ci, 2]').replace('calibration[ci + 3]','calibration[ci, 3]')
s=s.replace('            common_multiplier = calibration[ci, 0] ** blend','            turnover_multiplier = calibration[ci, 4]\n            common_multiplier = calibration[ci, 0] ** blend')
s=s.replace('                (1 - row[0])\n','                (1 - row[0]) + (turnover_multiplier - 1) * row[TURNOVER + 1]\n')
s=s.replace('                    else 1.0\n','                    else turnover_multiplier if k == TURNOVER else 1.0\n')
s=s.replace('            if action == SHOT2 or action == SHOT3:\n','''            future_ft = ftprob[offense]
            if 0 < future_ft < 1 and calibration[ci, 6] != 0:
                future_ft = adjusted_probability(future_ft, calibration[ci, 6])
            if action == SHOT2 or action == SHOT3:
''')
s=s.replace('ftprob[offense]', 'future_ft')
# Undo the assignment's substitution, leaving the award sites adjusted.
s=s.replace('            future_ft = future_ft','            future_ft = ftprob[offense]')
s=s.replace('                team = (\n','''                ri = 0 if period == 1 else 1 if period == 2 else 2
                rebound_probability = oreb[int(from_ft)]
                if 0 < rebound_probability < 1 and calibration[ri, 5] != 0:
                    rebound_probability = adjusted_probability(rebound_probability, calibration[ri, 5])
                team = (
''')
s=s.replace('np.random.random() < oreb[int(from_ft)]','np.random.random() < rebound_probability')
s=s.replace('"""Instrumented live_fouls_v2 kernel. Generation rules and RNG order unchanged."""','"""Separate regulation/OT component calibration; legal transitions unchanged."""')
(HERE/'transition_kernel.py').write_text(s)
method=inspect.getsource(VolumeSimulator.draws)
header='''"""Opt-in calibrated component simulator. Defaults remain unchanged."""
from settings import *
from volume_model import VolumeSimulator
from transition_kernel import run_paths

PARAMETER_NAMES = ['common_foul', 'shooting_foul', 'speed', 'fg_logit', 'turnover', 'oreb_logit', 'ft_logit']


def old_parameters():
    p = read(V2 / 'results/calibration.json')['parameters']
    return np.array([p[:4] + [1.,0.,0.], p[4:] + [1.,0.,0.], p[4:] + [1.,0.,0.]],float)


class TransitionSimulator(VolumeSimulator):
    def __init__(self, tag='frozen', parameters=None, repair_reference=True):
        super().__init__(tag, read(V2 / 'results/calibration.json')['parameters'], repair_reference)
        if parameters is None:
            parameters = read(OUT / 'calibration.json')['parameters']
        self.calibration = np.asarray(parameters, float)
        if self.calibration.shape != (3,7) or not np.isfinite(self.calibration).all():
            raise ValueError('Three phases by seven finite parameters required')
        if np.any(self.calibration[:, [0,1,2,4]] <= 0):
            raise ValueError('Event rate multipliers must be positive')

'''
footer='''
    def simulate(self, *args, **kwargs):
        result, reg, final, stats = LiveSimulator.simulate(self, *args, **kwargs)
        result.update(model='live_volume_ot_v3_candidate', raw_efficiency_update=False,
                      parameters={phase:dict(zip(PARAMETER_NAMES,row.tolist())) for phase,row in zip(['first_half','second_half','overtime'],self.calibration)},
                      pace_reference=self.bundle['pace_reference'], defaults_changed=False)
        return result, reg, final, stats
'''
(HERE/'simulator_v3.py').write_text(header+method+footer)
subprocess.run(['black',str(HERE/'transition_kernel.py'),str(HERE/'simulator_v3.py'),'--quiet'],check=True)
write(OUT/'candidate_provenance.json',dict(created_at_utc=now(),source_kernel_sha256=sha(HERE/'volume_kernel.py'),kernel_sha256=sha(HERE/'transition_kernel.py'),wrapper_sha256=sha(HERE/'simulator_v3.py'),defaults_changed=False))
