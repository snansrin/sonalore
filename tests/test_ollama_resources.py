import unittest
from sonalore.ollama_resources import running_models,unload_model


class OllamaResourceTests(unittest.TestCase):
    def test_read_and_explicit_unload(self):
        model=dict(name='qwen:latest',digest='abc',size=2000,size_vram=1000)
        active=[model]
        calls=[]
        def request(endpoint,data=None,timeout=3):
            calls.append(endpoint)
            if endpoint=='/api/ps':
                return {'models':list(active)}
            if endpoint=='/api/tags':
                return {'models':[model]}
            if endpoint=='/api/show':
                return {'model_info':{'general.architecture':'qwen'}}
            self.assertEqual(endpoint,'/api/generate')
            self.assertEqual(data,{'model':'qwen:latest','stream':False,'keep_alive':0})
            active.clear()
            return {'done':True}
        self.assertEqual(running_models(request)[0]['vram'],1000)
        self.assertEqual(calls,['/api/ps'])
        with self.assertRaises(ValueError):
            unload_model('qwen:latest','old',request)
        self.assertNotIn('/api/generate',calls)
        self.assertEqual(unload_model('qwen:latest','abc',request)['models'],[])

    def test_invalid_memory_and_cloud_rejected(self):
        with self.assertRaises(ValueError):
            running_models(lambda *a,**k:{'models':[dict(name='bad',digest='x',size=1,size_vram=2)]})
        with self.assertRaises(ValueError):
            unload_model('qwen:cloud','abc',lambda *a,**k:self.fail('Unexpected request'))

    def test_still_loaded_not_claimed_as_success(self):
        model=dict(name='qwen:latest',digest='abc',size=2000,size_vram=1000)
        def request(endpoint,data=None,timeout=3):
            return {'/api/ps':{'models':[model]},'/api/tags':{'models':[model]},
                    '/api/show':{'model_info':{'general.architecture':'qwen'}},
                    '/api/generate':{'done':True}}[endpoint]
        with self.assertRaisesRegex(ValueError,'hâlâ'):
            unload_model('qwen:latest','abc',request)
