import unittest, os
from unittest.mock import Mock,patch
import lifeloop_weekly as b


@patch.dict(os.environ,LIFELOOP_CLIENT_ID='client',LIFELOOP_CLIENT_SECRET='secret',LIFELOOP_REFRESH_TOKEN='first')
class Tests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(b.policy.CONFIG["lifeloop"], budget=5000, initial_reserve=10, max_attempts=22))
        self.enterContext(patch.dict(b.policy.CONFIG["pricing"], identity=10, linked_post=200, historical_floor=210))
        self.sheet,self.state,self.http=Mock(),Mock(),Mock()
        self.r=['0','帰宅したらストレッチ',b.STORE,'帰宅']
        self.rows=[b.HEAD,self.r]
        self.sheet.get_all_values.return_value=self.rows
        self.sheet.row_values.return_value=['SENDING']+self.r[1:]
        self.item=b.queue(self.rows)
        self.week='2026-W52'
        self.state.get.return_value=[b.JOURNAL]
        self.state.row_values.return_value=[self.week,self.item[2],'SENDING']
        self.state.acell.return_value.value=''
        self.state.update_acell.side_effect=lambda _,v:setattr(self.state.acell.return_value,'value',v)
        self.http.get.return_value=self.reply({'data':{'username':b.ACCOUNT}})
        self.token={'scope':' '.join(b.REQUIRED),'access_token':'short','refresh_token':'second'}
        self.http.post.side_effect=[self.reply(self.token),self.reply({'data':{'id':'123'}})]

    def reply(self,d):
        r=Mock(status_code=200)
        r.json.return_value=d
        return r

    def send(self):
        with patch('builtins.print'):
            b.send(self.sheet,self.state,self.http,self.week,self.item)

    def test_done(self):
        self.send()
        self.sheet.update_cell.assert_called_with(2,1,1)
        self.state.update_cell.assert_called_with(2,3,'https://x.com/knockknock_at/status/123')
        self.assertNotEqual(self.state.acell.return_value.value,'second')
        self.http.post.side_effect=[self.reply(self.token)]
        b.identity(self.state,self.http)
        self.assertEqual(self.http.post.call_args.kwargs['data']['refresh_token'],'second')

    def test_wrong(self):
        self.http.get.return_value=self.reply({'data':{'username':'DATA_Noodler'}})
        with self.assertRaises(PermissionError): self.send()
        self.assertEqual(self.http.post.call_count,1)

    def test_scope(self):
        self.token['scope']='users.read'
        with self.assertRaises(PermissionError): self.send()
        self.http.get.assert_not_called()

    def test_draft(self):
        self.r[0]='下書き'
        self.assertIsNone(b.queue(self.rows))

    def test_duplicate(self):
        with self.assertRaises(RuntimeError): b.queue(self.rows+[self.r])

    def test_budget(self):
        self.state.get.return_value=[b.JOURNAL]+[[str(i),'d','https://x.com/knockknock_at/status/123'] for i in range(22)]
        self.send()
        self.http.post.assert_not_called()

    def test_repeat(self):
        self.state.get.return_value=[b.JOURNAL,[self.week,'d','https://x.com/knockknock_at/status/123']]
        self.send()
        self.http.post.assert_not_called()

    def test_ambiguous(self):
        self.http.post.side_effect=[self.reply(self.token),TimeoutError]
        with self.assertRaises(TimeoutError): self.send()
        self.sheet.update_cell.assert_called_once_with(2,1,'SENDING')
        self.state.get.return_value=[b.JOURNAL,[self.week,'d','SENDING']]
        with self.assertRaises(RuntimeError): self.send()
        self.assertEqual(self.http.post.call_count,2)
