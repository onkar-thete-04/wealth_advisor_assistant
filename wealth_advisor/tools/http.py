"""One JSON request with timeout and retries. Errors never carry headers or bodies."""
import http.client
import json
import time
import urllib.error
import urllib.request
from decimal import Decimal

USER_AGENT = "wealth-advisor/1.0"


class HttpError(Exception):
    def __init__(self, message, status=None):
        super().__init__(message)
        self.status = status


def request_json(url, *, body=None, headers=None, timeout=5.0, retries=2,
                 sleep=time.sleep, opener=urllib.request.urlopen):
    data = None if body is None else json.dumps(body).encode("utf-8")
    headers = {"User-Agent": USER_AGENT, **(headers or {})}
    if data is not None:
        headers["Content-Type"] = "application/json"
    request = urllib.request.Request(url, data=data, headers=headers)
    for attempt in range(retries + 1):
        try:
            with opener(request, timeout=timeout) as response:
                return json.loads(response.read(), parse_float=Decimal)
        except urllib.error.HTTPError as error:
            failure = HttpError(f"HTTP {error.code}", error.code)
            retry = error.code == 429 or error.code >= 500
        except (OSError, http.client.HTTPException) as error:  # URLError and TimeoutError are OSError
            failure, retry = HttpError(f"network error: {type(error).__name__}"), True
        except ValueError:  # its message can quote a header, and so the API key
            raise HttpError("bad request or non-JSON response") from None
        if not retry or attempt == retries:
            raise failure from None
        sleep(0.5 * 2 ** attempt)
