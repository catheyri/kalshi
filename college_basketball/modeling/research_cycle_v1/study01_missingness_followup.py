"""Post-cycle diagnostic: separate returning-player signal from missingness.

Added during interpretation review after all seven initial studies. This is
explicitly further development on already-inspected seasons, not new evidence.
"""
from common import *

if __name__=='__main__':
    study_mean('01_missingness_followup',[{'name':'baseline'},
        {'name':'missing_flag_only','features':BASE+['returning_missing']},
        {'name':'roster_level','features':BASE+['returning_share','returning_missing']},
        {'name':'roster_continuity','features':BASE+['continuity_prior','returning_missing']}],objective='early')
