"""Pull the last fenced block of a language out of an answer."""
import json
import re


def last_block(text, lang):
    blocks = re.findall(r"```" + lang + r"[^\n]*\n(.*?)```", text or "", re.S | re.I)
    return blocks[-1] if blocks else None


def last_json(text):
    """The last ```json block that parses, else the last {...} that parses, else None."""
    for b in reversed(re.findall(r"```json[^\n]*\n(.*?)```", text or "", re.S | re.I)):
        try:
            return json.loads(b)
        except ValueError:
            continue
    for m in reversed(list(re.finditer(r"\{", text or ""))):
        try:
            return json.JSONDecoder().raw_decode(text[m.start():])[0]
        except ValueError:
            continue
    return None
