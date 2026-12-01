import json
import tempfile
import unittest
from pathlib import Path
from sonalore.core import save
from sonalore.meeting_compare import compare,validate_result,pair_evidence


class MeetingCompareTests(unittest.TestCase):
    def test_local_request_and_verbatim_quotes(self):
        evidence=[dict(text='Teslim cuma günü.'),dict(text='Teslim pazartesi günü.')]
        result=dict(relation='possible_difference',explanation='Teslim ifadeleri farklı.',
                    quote_a='cuma günü',quote_b='pazartesi günü')
        calls=[]
        def request(endpoint,body,timeout):
            calls.append(endpoint)
            if endpoint=='show':
                return {'model_info':{'general.architecture':'qwen'}}
            if endpoint=='tags':
                return {'models':[{'name':'qwen:latest','digest':'local'}]}
            self.assertEqual(json.loads(body['messages'][1]['content']),
                             {'A':evidence[0]['text'],'B':evidence[1]['text']})
            return {'message':{'content':json.dumps(result)}}
        self.assertEqual(compare(evidence,'qwen',request),result)
        self.assertEqual(calls,['show','tags','chat'])
        with self.assertRaises(ValueError):
            validate_result(dict(result,quote_b='salı'),evidence)
        with self.assertRaises(ValueError):
            compare(evidence,'qwen:cloud',request)

    def test_distinct_archive_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            home=Path(folder)
            def fixture(name,source,text):
                root=home/'reports'/name
                root.mkdir(parents=True)
                (root/'report.html').touch()
                save(root/'transcript.json',dict(source=source,rows=[dict(id='r1',start=0,text=text)]))
                return dict(directory=root,ident='r1',evidence=text)
            a=fixture('a','a.wav','First')
            b=fixture('b','b.wav','Second')
            c=fixture('c','a.wav','Other')
            self.assertEqual([r['text'] for r in pair_evidence(home,a,b)],['First','Second'])
            with self.assertRaises(ValueError):
                pair_evidence(home,a,c)
            with self.assertRaises(ValueError):
                pair_evidence(home,a,dict(b,evidence='Changed'))
