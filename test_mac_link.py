import unittest
from unittest.mock import patch
import mac_link as m


@patch("mac_link.read_token", return_value=b"dummy")
@patch("mac_link.gh")
class LinkTests(unittest.TestCase):
    def test_skip(self, gh, read):
        gh.side_effect = [b"ganase", b""]
        with patch("builtins.input", return_value=""):
            m.link()
        self.assertEqual(gh.call_count, 2)

    def test_other(self, gh, read):
        gh.return_value = b"someone"
        m.link()
        self.assertEqual(gh.call_count, 1)

    def test_existing(self, gh, read):
        gh.side_effect = [b"ganase", m.NAME.encode()]
        m.link()
        self.assertEqual(gh.call_count, 2)

    def test_set(self, gh, read):
        gh.side_effect = [b"ganase", b"", b"", m.NAME.encode()]
        with patch("builtins.input", return_value="LINK"):
            m.link()
        gh.assert_any_call("secret", "set", m.NAME, "-R", m.REPO, payload=b"dummy")


class KeychainTests(unittest.TestCase):
    def test_decode(self):
        data = dict(scope='users.read tweet.read tweet.write offline.access', refresh_token='demo')
        raw = m.base64.urlsafe_b64encode(m.json.dumps(data).encode()).rstrip(b'=')
        with patch('subprocess.check_output', return_value=raw):
            self.assertEqual(m.read_token(), b'demo')

    def test_missing(self):
        with patch('subprocess.check_output', return_value=b'e30'):
            with self.assertRaises(KeyError):
                m.read_token()
