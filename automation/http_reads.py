"""Bounded retries for idempotent HTTP GETs only; never publishing mutations."""
import http.client
import sys
import time
import urllib.error
import urllib.request


def read_bytes(url, attempts=4, timeout=30):
    request = urllib.request.Request(url) if isinstance(url, str) else url
    if request.get_method() != 'GET':
        raise ValueError('Read retries require GET')
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                return response.read()
        except urllib.error.HTTPError as exc:
            retryable = exc.code in (408,429,500,502,503,504)
            exc.close()
            if not retryable or attempt == attempts-1:
                raise
        except (urllib.error.URLError, TimeoutError, ConnectionError, http.client.IncompleteRead):
            if attempt == attempts-1:
                raise
        print(f'Temporary read failure; retry {attempt+1}/{attempts-1}', file=sys.stderr)
        time.sleep(2 ** attempt)
