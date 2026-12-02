import unittest
from copy import deepcopy
from sonalore.action_conflicts import flag_action_conflicts


def action(text='Raporu hazırla',owner=None,due=None,ref='S1',title='Görev'):
    return dict(title=title,text=text,owner=owner,due=due,refs=[ref])


class ActionConflictTests(unittest.TestCase):
    def test_conflicting_owner_preserves_deadline_and_references(self):
        notes=dict(actions=[action(owner='Ayşe',due='Cuma'),action(owner='Ali',due='Cuma',ref='S2')],questions=[])
        self.assertEqual(flag_action_conflicts(notes),1)
        self.assertEqual([a['owner'] for a in notes['actions']],[None,None])
        self.assertEqual([a['due'] for a in notes['actions']],['Cuma','Cuma'])
        self.assertEqual(notes['questions'][0]['refs'],['S1','S2'])
        self.assertEqual([a['refs'] for a in notes['actions']],[['S1'],['S2']])

    def test_deadline_conflict_preserves_owner(self):
        notes=dict(actions=[action(owner='Ali',due='Cuma'),action(owner='Ali',due='Pazartesi',ref='S2')],questions=[])
        self.assertEqual(flag_action_conflicts(notes),1)
        self.assertEqual([a['due'] for a in notes['actions']],[None,None])
        self.assertEqual([a['owner'] for a in notes['actions']],['Ali','Ali'])

    def test_both_fields_and_repeat_processing(self):
        notes=dict(actions=[action(owner='Ayşe',due='Cuma'),action(owner='Ali',due='Pazartesi',ref='S2')],questions=[])
        self.assertEqual(flag_action_conflicts(notes),1)
        self.assertTrue(all(a['owner'] is None and a['due'] is None for a in notes['actions']))
        self.assertIn('sorumlu ve teslim tarihi',notes['questions'][0]['text'])
        self.assertEqual(flag_action_conflicts(notes),0)
        self.assertEqual(len(notes['questions']),1)

    def test_missing_value_and_case_variation_are_not_conflicts(self):
        notes=dict(actions=[action(owner='Ali',due='Cuma'),action(owner=' ali ',due=None,ref='S2')],questions=[])
        before=deepcopy(notes)
        self.assertEqual(flag_action_conflicts(notes),0)
        self.assertEqual(notes,before)

    def test_quotes_and_different_tasks_unchanged(self):
        notes=dict(actions=[action(owner='Ali'),action(owner='Ayşe',title='Kaynak alıntısı · AI sınırı'),action(owner='Ece',text='Dosyayı gönder'),action(owner='Can',title='İncelenecek aday')],questions=[])
        before=deepcopy(notes)
        self.assertEqual(flag_action_conflicts(notes),0)
        self.assertEqual(notes,before)

    def test_whitespace_and_case_normalization_of_task(self):
        notes=dict(actions=[action(owner='Ali'),action(text=' RAPORU   hazırla ',owner='Ayşe',ref='S2')],questions=[])
        self.assertEqual(flag_action_conflicts(notes),1)
        self.assertEqual(notes['questions'][0]['refs'],['S1','S2'])
