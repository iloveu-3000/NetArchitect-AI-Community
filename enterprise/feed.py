"""Read-only HTTPS supplier adapter. Only the operator selects the destination."""

import os
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

from pydantic import Field

from designer.models import Form
from enterprise.supply import PROFILES, Sheet, read_quote


class Refresh(Form):
    code: str = Field(max_length=16)
    consent: bool = False


class FeedError(Exception):
    pass


def enabled():
    return bool(os.getenv("NA_SUPPLIER_URL", "").strip())


def refresh(code):
    if code not in PROFILES:
        raise ValueError("Select an equipment catalogue.")
    try:
        url = urlsplit(os.getenv("NA_SUPPLIER_URL", "").strip())
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username is not None
            or url.password is not None
            or url.fragment
            or url.query
            or url.port not in (443, None)
        ):
            raise FeedError(
                "Configure an HTTPS supplier base URL on port 443 without credentials, fragment or query."
            )
        conn = HTTPSConnection(url.hostname, timeout=10)
        headers = {"Accept": "text/csv", "Cache-Control": "no-cache"}
        token = os.getenv("NA_SUPPLIER_TOKEN", "").strip()
        if token:
            headers["Authorization"] = "Bearer " + token
        try:
            conn.request("GET", url.path.rstrip("/") + "/" + code + ".csv", headers=headers)
            reply = conn.getresponse()
            if reply.status != 200:
                raise FeedError(
                    f"Supplier HTTP {reply.status}. Check catalogue availability and authentication."
                )
            data = reply.read(16001)
            if len(data) > 16000:
                raise FeedError("The supplier response exceeded 16 KB.")
        finally:
            conn.close()
        return read_quote(Sheet(code=code, text=data.decode("utf-8-sig")))
    except (HTTPException, OSError, ValueError):
        raise FeedError(
            "No valid current quote. Check TLS, dates, switch SKUs and five SGD lines. Existing prices are unchanged."
        ) from None
