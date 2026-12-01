import unittest
import tempfile
from pathlib import Path
from datetime import date
from sonalore.task_planning import validate_plan,load_plans,set_plan,timing,schedule_key
from sonalore.review import task_id


class TaskPlanningTests(unittest.TestCase):
    def test_plan_and_deadline(self):
        today=date(2026,12,1)
        self.assertEqual(timing(validate_plan('Acil','2026-11-30'),'Açık',today),'Gecikmiş')
        self.assertEqual(timing(validate_plan('Normal','2026-12-01'),'Devam ediyor',today),'Bugün')
        self.assertEqual(timing(validate_plan('Normal','2026-12-02'),'Açık',today),'Yaklaşan')
        self.assertEqual(timing(validate_plan('Normal','2026-11-30'),'Tamamlandı',today),'Tamamlandı')
        self.assertEqual(timing(validate_plan(),'Açık',today),'Tarihsiz')
        for invalid in ('2026-02-30','yarın','20261201','2026-1-1'):
            with self.assertRaises(ValueError):
                validate_plan('Normal',invalid)

    def test_persistence_and_order(self):
        with tempfile.TemporaryDirectory() as folder:
            directory=Path(folder)
            note={'text':'Send report','refs':['r1'],'due':'Friday'}
            plan=set_plan(directory,note,'Yüksek','2026-12-03')
            self.assertEqual(load_plans(directory)[task_id(note)],plan)
            self.assertEqual(note['due'],'Friday')
            self.assertLess(schedule_key(dict(plan,status='Açık')),
                            schedule_key(dict(priority='Acil',deadline=None,status='Açık')))
