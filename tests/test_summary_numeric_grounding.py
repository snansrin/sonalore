import unittest
from sonalore.summary import valid_notes,numeric_literals


class NumericGroundingTests(unittest.TestCase):
    def validate(self,text,source,title='Not',refs=None):
        refs=['S1'] if refs is None else refs
        return valid_notes({'details':[dict(title=title,text=text,refs=refs)]},set(source),source)['details']

    def test_exact_amount_and_date(self):
        source={'S1':{'text':'Bütçe 1.250,50 TL, tarih 12/05/2026.'}}
        self.assertEqual(len(self.validate('Bütçe 1.250,50 TL, tarih 12/05/2026.',source)),1)

    def test_new_number_rejected_in_text_and_title(self):
        source={'S1':{'text':'Bütçe 500 TL.'}}
        self.assertEqual(self.validate('Bütçe 600 TL.',source),[])
        self.assertEqual(self.validate('Bütçe görüşüldü.',source,title='600 TL'),[])

    def test_uncited_source_not_used(self):
        source={'S1':{'text':'Bütçe görüşüldü.'},'S2':{'text':'500 TL'}}
        self.assertEqual(self.validate('500 TL',source),[])
        self.assertEqual(len(self.validate('500 TL',source,refs=['S1','S2'])),1)

    def test_truncated_citations_cannot_support_numbers(self):
        source={f'S{i}':{'text':'Bütçe görüşüldü.'} for i in range(1,22)}
        source['S21']['text']='500 TL'
        self.assertEqual(self.validate('500 TL',source,refs=list(source)),[])

    def test_decimal_and_date_are_atomic(self):
        self.assertEqual(numeric_literals('1,25; 12/05/2026; 08:30'),{'1,25','12/05/2026','08:30'})
        self.assertEqual(self.validate('25 TL',{'S1':{'text':'1,25 TL'}}),[])

    def test_non_numeric_note_and_legacy_validation(self):
        self.assertEqual(len(self.validate('Bütçe görüşüldü.',{'S1':{'text':'Bütçe görüşüldü.'}})),1)
        self.assertEqual(len(valid_notes({'details':[dict(text='123',refs=['S1'])]},{'S1'})['details']),1)
