import unittest, datetime as dt
from refresh import parse,evaluate
def fixture(day=1, hs=4, a=2, i=1):
    return {'id':str(i),'league':'NHL','date':f'2025-01-{day:02d}','home_id':'H','away_id':'A','home':'H','away':'A','home_score':hs,'away_score':a,'actual':1 if hs>a else 0 if hs<a else .5,'neutral':False,'source':'https://example.com'}
class TestModel(unittest.TestCase):
    def test_cold_start(self):
        rows,_=evaluate([fixture(day=i,i=i) for i in range(1,7)])
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['prior_home'],5)
    def test_no_same_day_leakage(self):
        r,_=evaluate([fixture(day=i,i=i) for i in range(1,6)]+[fixture(day=6,i=6),fixture(day=6,i=7,hs=0)])
        self.assertEqual(r[0]['p_home'],r[1]['p_home'])
    def test_ties(self):
        self.assertEqual(evaluate([fixture(hs=2)]),([],1))
    def test_pending(self):
        self.assertEqual(parse('NHL',dt.date(2025,1,1),{'events':[{'status':{'type':{'completed':False}}}]},'https://example.com'),[])
    def test_final(self):
        s={'type':{'completed':True,'state':'post','name':'STATUS_FINAL'}}
        e={'id':'1','status':s,'competitions':[{'status':s,'competitors':[{'homeAway':'home','score':'3','team':{'id':'1','displayName':'A'}},{'homeAway':'away','score':'1','team':{'id':'2','displayName':'B'}}]}]}
        self.assertEqual(parse('NHL',dt.date(2025,1,1),{'events':[e]},'https://example.com')[0]['actual'],1)
