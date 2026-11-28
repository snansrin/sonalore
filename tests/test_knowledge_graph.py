import unittest
from pathlib import Path
from sonalore.knowledge_graph import graph_data


class KnowledgeGraphTests(unittest.TestCase):
    def test_graph_groups_records_and_uses_observed_terms(self):
        a=Path('one'); b=Path('two'); c=Path('three')
        hits=[dict(directory=a,title='A',text='Atlas bakım planı'),
              dict(directory=a,title='A',text='Atlas bütçe'),
              dict(directory=b,title='B',text='Atlas bakım görevi'),
              dict(directory=c,title='C',text='Başka kayıt')]
        nodes,edges=graph_data(hits)
        self.assertEqual([n['indices'] for n in nodes],[[0,1],[2],[3]])
        self.assertEqual(len(edges),1)
        self.assertEqual(edges[0]['terms'],['atlas','bakım'])
        self.assertEqual(graph_data(hits,limit=1)[1],[])
