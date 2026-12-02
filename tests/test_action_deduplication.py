import unittest
from sonalore.action_conflicts import deduplicate_actions,flag_action_conflicts


def action(text='Raporu hazırla',owner='Ali',due='Cuma',ref='S1',title='Görev',**extra):
    return dict(title=title,text=text,owner=owner,due=due,refs=[ref],**extra)


class ActionDeduplicationTests(unittest.TestCase):
    def test_cosmetic_duplicates_merge_references(self):
        notes=dict(actions=[action(),action(' RAPORU   hazırla. ',ref='S2')],questions=[])
        self.assertEqual(deduplicate_actions(notes),1)
        self.assertEqual(len(notes['actions']),1)
        self.assertEqual(notes['actions'][0]['refs'],['S1','S2'])
        self.assertEqual(notes['actions'][0]['text'],'Raporu hazırla')
        self.assertEqual(deduplicate_actions(notes),0)

    def test_conflicting_owner_or_due_are_not_merged(self):
        notes=dict(actions=[action(),action(owner='Ayşe',ref='S2'),action(due='Pazartesi',ref='S3')],questions=[])
        self.assertEqual(deduplicate_actions(notes),0)
        self.assertEqual(flag_action_conflicts(notes),1)
        self.assertEqual(len(notes['actions']),3)
        self.assertEqual(notes['questions'][0]['refs'],['S1','S2','S3'])

    def test_distinct_numbers_and_negation_remain_distinct(self):
        notes=dict(actions=[action('10 dosyayı gönder'),action('20 dosyayı gönder'),action('10 dosyayı gönderme')],questions=[])
        self.assertEqual(deduplicate_actions(notes),0)

    def test_quotes_and_extension_metadata_are_preserved(self):
        notes=dict(actions=[action(),action(title='Kaynak alıntısı · AI sınırı'),action(custom='reviewed')],questions=[])
        self.assertEqual(deduplicate_actions(notes),0)
        self.assertEqual(notes['actions'][2]['custom'],'reviewed')

    def test_missing_owner_not_replaced_by_assumption(self):
        notes=dict(actions=[action(owner=None),action(owner='Ali',ref='S2')],questions=[])
        self.assertEqual(deduplicate_actions(notes),0)

    def test_punctuation_other_than_period_is_preserved(self):
        notes=dict(actions=[action('Raporu hazırla?'),action('Raporu hazırla!'),action('Raporu hazırla')],questions=[])
        self.assertEqual(deduplicate_actions(notes),0)
