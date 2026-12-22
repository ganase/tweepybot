import sys, unittest
from unittest.mock import Mock,patch
import detadon as d


class Weekly(unittest.TestCase):
    def setUp(self):
        self.now=d.dt.datetime(2026,12,28,8,30,tzinfo=d.JST)
        self.url=d.PREFIX+'test/'
        self.ev={'startDate':'2026-12-29T02:00:00Z','name':'Tableau Tokyo'}
        self.sheet=Mock()
        self.rows=[d.HEADER]
        self.sheet.get_all_values.return_value=self.rows
        self.sheet.append_row.side_effect=lambda r,**kw:self.rows.append(r)
        self.sheet.row_values.side_effect=lambda n:self.rows[n-1]
        self.req=Mock()
        self.req.get.return_value.json.return_value={'data':{'username':'DATA_Noodler'}}
        self.req.post.return_value.json.return_value={'data':{'id':'123'}}

    def send(self):
        with patch.dict(sys.modules,requests=self.req), patch("builtins.print"):
            d.publish(self.sheet,d.select([(self.url,self.ev)],set(),self.now),self.now,Mock())

    def test_success(self):
        self.send()
        self.req.post.assert_called_once()
        self.sheet.update_cell.assert_called_once_with(2,4,'https://x.com/DATA_Noodler/status/123')

    def test_wrong(self):
        self.req.get.return_value.json.return_value={'data':{'username':'other'}}
        with self.assertRaises(PermissionError): self.send()
        self.req.post.assert_not_called()

    def test_timeout(self):
        self.req.post.side_effect=TimeoutError
        with self.assertRaises(TimeoutError): self.send()
        with self.assertRaises(RuntimeError): self.send()
        self.req.post.assert_called_once()

    def test_week(self):
        self.rows.append(['2026-W53','other','text','receipt'])
        with self.assertRaises(RuntimeError): self.send()
        self.req.get.assert_not_called()

    def test_invalid(self):
        for changes in [{'eventStatus':'EventCancelled'},{'startDate':'2026-12-27T02:00:00Z'},{'name':'@other'}]:
            self.assertIsNone(d.select([(self.url,self.ev|changes)],set(),self.now))
        self.assertIsNone(d.select([(self.url,self.ev)],{self.url.rstrip('/')},self.now))

    def test_tuesday(self):
        self.now+=d.dt.timedelta(days=1)
        self.send()
        self.req.get.assert_not_called()
