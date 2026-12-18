"""Read a claim file that already holds the claim as JSON, without calling the AI model.

A claim file may contain the nested claim schema as a JSON object, either on its own or inside
one fenced code block (other Markdown, such as a heading, may surround the block).
`parse_json_claim` turns that object into a `ClaimExtraction`, the same
shape the AI model fills, so the usual field checks run on it. Only fields intake owns are
copied: claim `status`, line `adjudication` and the totals other than `total_billed` are left
out, as with the AI model. Values become strings as written, so the format checks treat them
the same way whichever path read the file.
"""

import json
import re
from typing import Any

from pydantic import ValidationError

from claims.models import ClaimExtraction

# A fenced code block anywhere in the file; text such as a heading may surround it.
FENCED_BLOCK = re.compile(
    r"^[ \t]*```[A-Za-z]*[ \t]*\n(.*?)\n[ \t]*```[ \t]*$", re.DOTALL | re.MULTILINE
)


def _as_text(value: Any) -> Any:
    """Return JSON leaf values as text ("as written"), keeping None, lists and objects."""
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, int | float):
        return str(value)
    if isinstance(value, dict):
        return {key: _as_text(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_as_text(item) for item in value]
    return value


def parse_json_claim(text: str) -> ClaimExtraction | None:
    """Return the claim fields if `text` is a JSON claim object, else None.

    None means the file is not JSON (for example a free-text claim) and needs the AI model.
    A JSON object whose values do not fit the claim fields also returns None.
    """
    try:
        data = json.loads(text)
    except json.JSONDecodeError:
        blocks = FENCED_BLOCK.findall(text)
        if len(blocks) != 1:  # none, or several (ambiguous): leave it to the AI model
            return None
        try:
            data = json.loads(blocks[0])
        except json.JSONDecodeError:
            return None
    if not isinstance(data, dict):
        return None
    data = _as_text(data)
    totals = data.pop("totals", None)
    if isinstance(totals, dict):
        data["total_billed"] = totals.get("total_billed")
    try:
        return ClaimExtraction.model_validate(data)
    except ValidationError:
        return None
