import unittest
from copy import deepcopy
from source_normalization import canonicalize
from test_reconstruct import event, game
from reconstruct import reconstruct

class NormalizationTests(unittest.TestCase):
    def test_explicit_three_point_description_corrects_structured_layup(self):
        rows = game([event('Layup', result='made', value=2, text='Zeb Jackson, 3pt layup 2ndchance; made')])
        before=deepcopy(rows)
        canonical, repairs=canonicalize(rows)
        self.assertEqual(canonical[0]['shot_value'],3)
        self.assertEqual(canonical[0]['event_type'],'Three Point Jumper')
        self.assertEqual(rows,before)
        self.assertEqual(reconstruct(rows)['scoring']['A'],3)
        self.assertEqual(len(repairs),1)
    def test_no_guess_without_explicit_number(self):
        rows=game([event('Layup',result='made',value=2)])
        self.assertEqual(canonicalize(rows),(rows,[]))
    def test_own_basket_not_ordinary_field_goal(self):
        rows=game([event('Turnover',text='Team, 2pt wrongbasket made')])
        self.assertEqual(canonicalize(rows),(rows,[]))
