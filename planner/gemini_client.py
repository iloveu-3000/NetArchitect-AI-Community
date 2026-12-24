"""Optional Gemini transport for consented structured suggestions."""

import json
import os
from http.client import HTTPException, HTTPSConnection

HOST = "generativelanguage.googleapis.com"
MODEL = "gemini-3.1-flash-lite"
PATH = f"/v1beta/models/{MODEL}:generateContent"


class ProviderError(Exception):
    """Show a short explanation without printing authentication details or raw errors."""


def parse_structured(text, model):
    """Reject duplicate keys before the requested Pydantic model checks the fields."""

    def unique_fields(pairs):
        obj = {}
        for name, value in pairs:
            if name in obj:
                raise ValueError("Duplicate key")
            obj[name] = value
        return obj

    raw = json.loads(text, object_pairs_hook=unique_fields)
    return model.model_validate(raw)


def parse_reply(reply, model):
    """Read the generated text, then check the JSON inside it."""
    try:
        candidate = reply["candidates"][0]
        if candidate.get("finishReason") != "STOP":
            raise ProviderError("Generation did not finish normally. Discard this draft.")
        parts = candidate["content"]["parts"]
        text = "".join(p["text"] for p in parts if "text" in p and not p.get("thought"))
        result = parse_structured(text, model)
        metadata = reply.get("usageMetadata", {})
        counts = {
            name: metadata[name]
            for name in (
                "promptTokenCount",
                "candidatesTokenCount",
                "thoughtsTokenCount",
                "totalTokenCount",
            )
            if type(metadata.get(name)) is int and metadata[name] >= 0
        }
        return result, counts
    except (KeyError, IndexError, TypeError, AttributeError, ValueError, RecursionError):
        raise ProviderError(
            "No valid structured JSON draft was returned. Check the response format."
        ) from None


def send_structured_request(body, model):
    """Send one request with no automatic retry."""
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not key:
        raise ProviderError("GEMINI_API_KEY is missing. Run the offline example first.")
    connection = HTTPSConnection(HOST, timeout=30)
    try:
        headers = {"Content-Type": "application/json", "x-goog-api-key": key}
        connection.request("POST", PATH, body=json.dumps(body).encode(), headers=headers)
        response = connection.getresponse()
        if response.status != 200:
            hint = {
                400: "Check the request schema and API key configuration.",
                401: "Check API authentication.",
                403: "Check key restrictions and access to this model.",
                404: "Verify the model name and API version.",
                429: "Check the project's quota and rate limits.",
            }.get(response.status, "Check the provider status and configuration.")
            raise ProviderError(f"Gemini HTTP {response.status}. {hint}")
        return parse_reply(json.loads(response.read()), model)
    except (OSError, HTTPException, ValueError, UnicodeError):
        raise ProviderError("No usable HTTPS response. Check connectivity. No retry was made.") from None
    finally:
        connection.close()
