import unittest
import tempfile
from pathlib import Path
from unittest.mock import patch
from sonalore.task_board import board_groups,calendar_groups,change_board_status
from sonalore.core import save
from sonalore.review import task_id,task_states


class TaskBoardTests(unittest.TestCase):
    def test_group_and_calendar(self):
        rows=[dict(status='Açık',priority='Acil',deadline='2028-02-29'),
              dict(status='Tamamlandı',priority='Normal',deadline=None),
              dict(status='Devam ediyor',priority='Düşük',deadline='2028-03-01')]
        self.assertEqual(board_groups(rows)['Açık'],[rows[0]])
        weeks,groups=calendar_groups(rows,2028,2)
        self.assertIn(29,[d for week in weeks for d in week])
        self.assertEqual(groups,{29:[rows[0]]})

    def test_change_checks_archive_and_stale_status(self):
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder)
            note=dict(text='Task',refs=['r1'])
            save(directory/'transcript.json',dict(rows=[dict(id='r1',text='Task')]))
            save(directory/'notes.json',dict(sections=dict(actions=[note])))
            row=dict(directory=directory,task_key=task_id(note),status='Açık')
            with patch('sonalore.task_board.report_index',return_value=[directory]):
                change_board_status(directory,row,'Devam ediyor')
                self.assertEqual(task_states(directory)[task_id(note)],'Devam ediyor')
                with self.assertRaises(ValueError):
                    change_board_status(directory,row,'Tamamlandı')
            with patch('sonalore.task_board.report_index',return_value=[]):
                with self.assertRaises(ValueError):
                    change_board_status(directory,row,'Tamamlandı')
