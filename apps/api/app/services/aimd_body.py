"""Normalize imported prose only. Snapshots, source archives and files stay immutable."""

import re

from fastapi import HTTPException

# The web importer also needs to preview unsaved files locally. Exercise both
# implementations against tests/fixtures/aimd-import.json.
_FENCE = re.compile(r"^([ \t>]*)(~{3,}|`{3,})([ \t]*)([^ \t\r\n]*)")
_RESERVED = {
    "assigner", "collectors", "connectors", "fig", "media", "quiz", "refs", "workflow"
}
_TOKEN = re.compile(
    r"`+|\{\{[ \t]*(?:var(?:_table)?|step|check|task|ref_(?:step|var|fig|media)|cite)[ \t]*\|"
)


def _examples(line: str) -> str:
    """Quote bare field examples as code, preserving existing code spans."""
    if "{{" not in line:
        return line
    last_end = line.rfind("}}")
    parts = []
    cursor = ticks = 0
    for match in _TOKEN.finditer(line):
        if match.start() < cursor:
            continue
        if match[0][0] == "`":
            if not ticks:
                ticks = len(match[0])
            elif ticks == len(match[0]):
                ticks = 0
            continue
        if ticks:
            continue
        end = -1 if match.start() >= last_end else line.find("}}", match.end())
        if end == -1:
            parts.extend((line[cursor:match.start()], "`{{`"))
            cursor = match.start() + 2
            continue
        end += 2
        parts.append(line[cursor:match.start()])
        example = line[match.start():end]
        if "`" in example:
            parts.append("`{{`")
            cursor = match.start() + 2
        else:
            parts.append("`" + example + "`")
            cursor = end
    return "".join(parts) + line[cursor:]


def aimd_body(body: str, source: str | None) -> str:
    if source != "md":
        return body
    result = []
    fence = ""
    for line in body.splitlines(keepends=True):
        match = _FENCE.match(line)
        if fence:
            if match and match[2].startswith(fence) and not line[match.end(2):].strip():
                fence = ""
        elif match:
            fence = match[2]
            # Keep examples of AIMD-specific blocks as inert, visible code.
            if match[4].lower() in _RESERVED:
                line = line[:match.start(4)] + "text " + line[match.start(4):]
        else:
            line = _examples(line)
        result.append(line)
    return "".join(result)


def stored_body(body: str, source: str | None) -> str:
    value = aimd_body(body, source)
    if len(value) > 200_000 or "\x00" in value:
        raise HTTPException(422, "Expected AIMD text up to 200000 characters")
    return value


def schema_source(body: str) -> str:
    """Adapt code examples for SDK validation without altering saved source.

    The SDK expects LF and recognizes only some backtick fences. Tildes
    and info strings such as c++ are also valid Markdown. Mask field
    delimiters inside ordinary code, leaving AIMD block payloads intact.
    """
    body = body.replace("\r\n", "\n").replace("\r", "\n")
    if "{{" not in body or ("~~~" not in body and "```" not in body):
        return body
    lines = body.split("\n")
    fence = ""
    ordinary = False
    for index, line in enumerate(lines):
        match = _FENCE.match(line)
        if fence:
            if match and match[2].startswith(fence) and not line[match.end(2):].strip():
                fence = ""
            elif ordinary:
                lines[index] = line.replace("{{", "  ")
        elif match:
            fence = match[2]
            ordinary = match[4].lower() not in _RESERVED
    return "\n".join(lines)
