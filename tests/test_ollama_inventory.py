import unittest
from sonalore.ollama_inventory import inventory,MIB


def model(name,size=1000):
    return dict(name=name,digest='local',size=size*MIB)


class InventoryTests(unittest.TestCase):
    def test_available_memory_changes_recommendation(self):
        tags={'models':[model('qwen2.5:7b',4500),model('qwen2.5:3b',1800),model('qwen2.5:1.5b',1000)]}
        self.assertEqual(inventory(tags,9000)['recommended'],'qwen2.5:7b')
        self.assertEqual(inventory(tags,5000)['recommended'],'qwen2.5:3b')
        self.assertEqual(inventory(tags,3600)['recommended'],'qwen2.5:1.5b')
        self.assertIsNone(inventory(tags,3000)['recommended'])
        self.assertIsNone(inventory(tags,None)['recommended'])

    def test_invalid_and_remote_models_are_not_listed(self):
        tags={'models':[model('qwen:cloud'),model('https://bad'),model('bad name'),{},None,model('custom:latest')]}
        self.assertEqual(inventory(tags,9000),dict(names=['custom:latest'],recommended=None))

    def test_duplicate_and_unknown_sizes(self):
        tags={'models':[model('qwen2.5:7b'),model('qwen2.5:7b'),dict(name='qwen2.5:3b',digest='local',size=True)]}
        self.assertEqual(inventory(tags,9000),dict(names=['qwen2.5:3b'],recommended=None))

    def test_invalid_inventory(self):
        for tags in ({},None,{'models':'bad'},{'models':[{}]*201}):
            with self.assertRaises(ValueError):
                inventory(tags,5000)
