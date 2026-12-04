import io
import unittest
import urllib.error
import urllib.request
from unittest.mock import patch, MagicMock
import http_reads
import publish


class ReadRetryTests(unittest.TestCase):
    def response(self):
        response=MagicMock()
        response.__enter__.return_value.read.return_value=b'validated bytes'
        return response

    @patch.object(http_reads.time,'sleep')
    def test_503_then_timeout_then_success(self, sleep):
        error=urllib.error.HTTPError('https://example.com/media',503,'Unavailable',{},io.BytesIO())
        with patch.object(http_reads.urllib.request,'urlopen',side_effect=[error,TimeoutError(),self.response()]) as fetch:
            self.assertEqual(http_reads.read_bytes('https://example.com/media'),b'validated bytes')
            self.assertEqual(fetch.call_count,3)
            self.assertEqual([c.args[0] for c in sleep.call_args_list],[1,2])

    @patch.object(http_reads.time,'sleep')
    def test_permanent_error_is_not_retried(self, sleep):
        error=urllib.error.HTTPError('https://example.com/missing',404,'Missing',{},None)
        with patch.object(http_reads.urllib.request,'urlopen',side_effect=error) as fetch:
            with self.assertRaises(urllib.error.HTTPError):http_reads.read_bytes('https://example.com/missing')
            self.assertEqual(fetch.call_count,1)
            sleep.assert_not_called()

    @patch.object(http_reads.time,'sleep')
    def test_persistent_failure_stops_after_four_attempts(self, sleep):
        with patch.object(http_reads.urllib.request,'urlopen',side_effect=TimeoutError()) as fetch:
            with self.assertRaises(TimeoutError):http_reads.read_bytes('https://example.com/media')
            self.assertEqual(fetch.call_count,4)

    def test_mutations_cannot_enter_read_retry(self):
        request=urllib.request.Request('https://example.com',data=b'{}')
        with patch.object(http_reads.urllib.request,'urlopen') as fetch:
            with self.assertRaises(ValueError):http_reads.read_bytes(request)
            fetch.assert_not_called()

    def test_publishing_timeout_still_makes_only_one_attempt(self):
        with patch.object(publish.urllib.request,'urlopen',side_effect=TimeoutError()) as fetch:
            with self.assertRaises(RuntimeError):publish.request('https://example.com','token',{'mutation':'create'})
            self.assertEqual(fetch.call_count,1)
