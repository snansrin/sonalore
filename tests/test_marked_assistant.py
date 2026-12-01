import unittest
from pathlib import Path
from sonalore.marked_assistant import selected_evidence,analyze,MAX_ROWS
from sonalore.summary import FIELDS


class MarkedAssistantTests(unittest.TestCase):
    def test_only_marked_evidence(self):
        rows={'a':dict(text='First',speaker='S1'),'b':dict(text='Second',speaker='S2')}
        self.assertEqual(selected_evidence(rows,{'b':True}),[dict(id='b',text='Second',speaker='S2')])
        with self.assertRaises(ValueError):
            selected_evidence(rows,{})
        rows={str(i):dict(text='x') for i in range(MAX_ROWS+1)}
        with self.assertRaises(ValueError):
            selected_evidence(rows,rows)

    def test_unknown_refs_and_unsupported_owner_removed(self):
        rows=[dict(id='r1',speaker='S1',text='Send file Friday')]
        class Fake:
            def __init__(self,args,cache):
                pass
            def summarize_parts(self,rows,instruction,fallback):
                notes={f:[] for f in FIELDS}
                notes['actions']=[dict(title='File',text='Send file',refs=['r1','unknown'],
                                       owner='Alice',due='Friday')]
                notes['decisions']=[dict(title='Invented',text='Other',refs=['unknown'])]
                return notes,'ollama'
        result=analyze(rows,'qwen2.5:3b','Turkish',Path('.'),Fake)
        self.assertEqual(result['notes']['decisions'],[])
        self.assertEqual(result['notes']['actions'][0]['refs'],['r1'])
        self.assertIsNone(result['notes']['actions'][0]['owner'])
        self.assertEqual(result['notes']['actions'][0]['due'],'Friday')
