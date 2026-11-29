import unittest

from sonalore.desktop import queue_presentation


class QueuePresentationTests(unittest.TestCase):
    def test_idle_empty_and_ready(self):
        self.assertEqual(queue_presentation(0), ('Henüz kayıt eklenmedi', 'Dosya seç'))
        self.assertEqual(queue_presentation(1), ('1 öğe analize hazır', 'Analizi başlat'))

    def test_analysis_is_never_presented_as_ready(self):
        hint, action = queue_presentation(1, job_kind='analysis')
        self.assertEqual(action, 'Analiz sürüyor…')
        self.assertIn('Analiz sürüyor', hint)
        self.assertNotIn('hazır', hint)

    def test_partial_completion_and_failure(self):
        hint, action = queue_presentation(2, 1, 'analysis', 3)
        self.assertIn('2 kuyrukta', hint)
        self.assertIn('3 tamamlandı', hint)
        self.assertIn('1 hata', hint)
        self.assertEqual(action, 'Analiz sürüyor…')

    def test_other_job_and_recording(self):
        self.assertEqual(queue_presentation(2, job_kind='local-model-setup'),
                         ('İşlem sürüyor · 2 kuyrukta', 'İşlem sürüyor…'))
        self.assertEqual(queue_presentation(2, recording=True),
                         ('Toplantı kaydı sürüyor', 'Kayıt sürüyor…'))

    def test_failed_idle_queue_can_retry(self):
        self.assertEqual(queue_presentation(1, 1), ('1 öğe · 1 hata', 'Analizi başlat'))


if __name__ == '__main__':
    unittest.main()
