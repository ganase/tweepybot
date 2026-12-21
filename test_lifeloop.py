import unittest
from unittest.mock import Mock
from lifeloop_bot import process, STORE, ACCOUNT


class Checks(unittest.TestCase):
    def setUp(self):
        self.api = Mock()
        self.api.get_me.return_value.data.username = ACCOUNT
        self.api.create_tweet.return_value.data = {'id': '123'}
        self.sheet = Mock()
        self.rows = [['完了', 'コメントjp', 'URL'], ['1','old',STORE], ['0','new',STORE]]
        self.sheet.get_all_values.return_value = self.rows

    def send(self):
        return process(self.sheet, self.api, live=True)

    def test_dry(self):
        process(self.sheet, self.api)
        self.assertFalse(self.api.method_calls)
        self.sheet.update_cell.assert_not_called()

    def test_empty(self):
        self.rows.pop()
        self.send()
        self.assertFalse(self.api.method_calls)

    def test_failed(self):
        self.api.create_tweet.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            self.send()
        self.sheet.update_cell.assert_called_once_with(3, 1, 'SENDING')

    def test_wrong(self):
        self.api.get_me.return_value.data.username = 'other'
        with self.assertRaises(PermissionError):
            self.send()
        self.api.create_tweet.assert_not_called()

    def test_done(self):
        self.assertEqual(self.send(), '123')
        self.sheet.update_cell.assert_called_with(3, 1, 1)
        self.api.create_tweet.assert_called_once_with(text='new ' + STORE, user_auth=False)

    def test_uncertain(self):
        self.rows[-1][0] = 'SENDING'
        with self.assertRaises(RuntimeError):
            self.send()
        self.api.create_tweet.assert_not_called()

    def test_bad_url(self):
        self.rows[-1][2] = 'https://example.com'
        with self.assertRaises(ValueError):
            self.send()
        self.assertFalse(self.api.method_calls)

    def test_read_error(self):
        self.sheet.get_all_values.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            self.send()
        self.assertFalse(self.api.method_calls)


    def test_changed(self):
        self.sheet.get_all_values.side_effect = [self.rows, self.rows[:2]]
        with self.assertRaises(RuntimeError):
            self.send()
        self.api.create_tweet.assert_not_called()

    def test_claim_failure(self):
        self.sheet.update_cell.side_effect = RuntimeError
        with self.assertRaises(RuntimeError):
            self.send()
        self.api.create_tweet.assert_not_called()

    def test_bad_receipt(self):
        self.api.create_tweet.return_value.data = {'id': None}
        with self.assertRaises(RuntimeError):
            self.send()
        self.sheet.update_cell.assert_called_once_with(3, 1, 'SENDING')


    def test_drafts_ignored(self):
        for flag in ('', '下書き', '保留'):
            self.rows[-1][0] = flag
            self.send()
        self.assertFalse(self.api.method_calls)

    def test_later_unknown_blocks_queue(self):
        self.rows.append(['SENDING', 'uncertain', STORE])
        with self.assertRaises(RuntimeError):
            self.send()
        self.assertFalse(self.api.method_calls)
