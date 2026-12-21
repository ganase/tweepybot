import unittest
from unittest.mock import Mock
import tweepybot as bot
from plugin_loader import additions

URL = "https://usergroups.tableau.com/events/details/example/"
ROW = [URL, "0", "event"]


class Test(unittest.TestCase):
    def setUp(self):
        self.api, self.sheet = Mock(), Mock()
        self.api.get_me.return_value.data.username = 'test'
        self.api.create_tweet.return_value.data = {'id':'123'}
        self.sheet.get_all_values.return_value = [bot.HEAD, ROW]
        self.sheet.row_values.return_value = [URL, "SENDING"]

    def send(self):
        return bot.send_one(self.sheet, self.api, 'test', {URL})

    def test_empty(self):
        self.sheet.get_all_values.return_value = [bot.HEAD]
        self.send()
        self.assertFalse(self.api.method_calls)

    def test_read_error(self):
        self.sheet.get_all_values.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            self.send()
        self.assertFalse(self.api.method_calls)

    def test_failure(self):
        self.api.create_tweet.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            self.send()
        self.sheet.update_cell.assert_called_once_with(2, 2, "SENDING")

    def test_success(self):
        self.assertEqual(self.send(), "123")
        self.sheet.update_cell.assert_called_with(2, 2, 1)

    def test_duplicate(self):
        self.assertFalse(list(bot.pending([ROW,[URL,"1"]])))

    def test_hold(self):
        with self.assertRaises(RuntimeError):
            list(bot.pending([ROW,[URL,"SENDING"]]))

    def test_account(self):
        with self.assertRaises(PermissionError):
            bot.send_one(self.sheet,self.api,"other",{URL})
        self.assertFalse(self.sheet.update_cell.called)

    def test_merge(self):
        e = dict(URL=URL, コメントjp="x", 日付="today", date="date")
        self.assertEqual(len(additions([], [e,e])),1)
        self.assertFalse(additions([ROW], [e]))

    def test_tab(self):
        self.sheet.worksheets.return_value = [Mock(id=1),Mock(id=803084007)]
        self.assertEqual(bot.target(self.sheet).id,803084007)

    def test_headers(self):
        self.sheet.get_all_values.return_value = [
            ["URL","完了","コメント","曜日","AMPM","日付","date","コメントjp"],
            [URL, "0", "original", "", "", "", "", "日本語"],
            [URL, "0", "original"]]
        self.assertEqual([r[2] for r in bot.read(self.sheet)],["日本語","original"])

    def test_expired(self):
        bot.send_one(self.sheet, self.api, 'test', set())
        self.assertFalse(self.api.method_calls)
