import unittest
from sonalore.ollama_benchmark import benchmark,token_rate,PROMPT,CONTEXT,PREDICT


class OllamaBenchmarkTests(unittest.TestCase):
    def test_two_measured_runs_and_fixed_input(self):
        calls=[]
        def request(endpoint,data=None,timeout=3):
            calls.append(endpoint)
            if endpoint=='/api/tags':
                return {'models':[{'name':'qwen:latest','digest':'local'}]}
            if endpoint=='/api/show':
                return {'model_info':{'general.architecture':'qwen'}}
            self.assertNotIn('keep_alive',data)
            self.assertEqual(data['prompt'],PROMPT)
            self.assertEqual(data['options']['num_ctx'],CONTEXT)
            self.assertEqual(data['options']['num_predict'],PREDICT)
            return dict(done=True,eval_count=100,eval_duration=2000000000,
                        prompt_eval_count=42,load_duration=500000000)
        result=benchmark('qwen',request)
        self.assertEqual(calls,['/api/tags','/api/show','/api/generate','/api/generate','/api/tags'])
        self.assertEqual(len(result['runs']),2)
        self.assertEqual(token_rate(result['runs'][0]),50)
        self.assertNotIn(PROMPT,str(result))

    def test_cloud_and_missing_duration_rejected(self):
        with self.assertRaises(ValueError):
            benchmark('qwen:cloud',lambda *a,**k:self.fail('Unexpected request'))
        def request(endpoint,data=None,timeout=3):
            return {'/api/tags':{'models':[{'name':'qwen:latest','digest':'local'}]},
                    '/api/show':{'model_info':{'general.architecture':'qwen'}},
                    '/api/generate':{'done':True,'eval_count':10,'eval_duration':0}}[endpoint]
        with self.assertRaises(ValueError):
            benchmark('qwen',request)

    def test_release_requested_only_on_final_generation(self):
        payloads=[]
        def request(endpoint,data=None,timeout=3):
            if endpoint=='/api/tags':
                return {'models':[{'name':'qwen:latest','digest':'local'}]}
            if endpoint=='/api/show':
                return {'model_info':{'general.architecture':'qwen'}}
            self.assertEqual(endpoint,'/api/generate')
            payloads.append(data)
            return dict(done=True,eval_count=100,eval_duration=2000000000)
        result=benchmark('qwen',request,release_after=True)
        self.assertEqual(len(result['runs']),2)
        self.assertNotIn('keep_alive',payloads[0])
        self.assertEqual(payloads[1]['keep_alive'],0)

    def test_invalid_release_preference_rejected_before_request(self):
        with self.assertRaises(ValueError):
            benchmark('qwen',lambda *a,**k:self.fail('Unexpected request'),release_after='yes')
