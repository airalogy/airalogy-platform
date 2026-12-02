"""UTF-8 timed text interchange. Times are integer milliseconds from recording start."""

import html
import re
from io import StringIO
from pathlib import Path
from typing import Literal
from uuid import UUID, uuid5

import webvtt
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from webvtt.errors import MalformedFileError, WebVTTError

from app.models.meeting_workspace import MeetingTranscript


class Cue(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    start: int | None = Field(default=None, ge=0)
    end: int | None = Field(default=None, ge=0)
    speaker: str = Field(default="", max_length=255)
    account_id: UUID | None = None
    segment_id: UUID | None = None
    text: str = Field(min_length=1, max_length=200000)

    @model_validator(mode="after")
    def valid_range(self):
        if (
            (self.start is None) != (self.end is None)
            or self.start is not None
            and self.end < self.start
        ):
            raise ValueError("Invalid cue time range")
        if "\n" in self.speaker or "\r" in self.speaker:
            raise ValueError("Speaker labels must fit on one line")
        return self


def identified_cues(identity: UUID, cues: list[dict]) -> list[dict]:
    """Give original and pre-citation segments stable IDs without rewriting on read."""
    return [
        c if c.get("segment_id") else {**c, "segment_id": str(uuid5(identity, str(i)))}
        for i, c in enumerate(cues)
    ]


VOICE = re.compile(r"<v(?:\.[^\s>]+)*[ \t]+([^>]+)>(.*?)(?:</v>|(?=<v[ .])|$)", re.S)
PREFIX = re.compile(r"^(?:>>\s*)?([^:\n：<>]{1,64})[：:]\s*(?!/)(.+)$", re.S)
MARKUP = re.compile(r"</?(?:[biu]|ruby|rt|lang|c)(?:[. ][^>]*)?>|<\d[\d:.]*>")


def timestamp(value):
    seconds, ms = divmod(value, 1000)
    minutes, seconds = divmod(seconds, 60)
    hours, minutes = divmod(minutes, 60)
    return f"{hours:02}:{minutes:02}:{seconds:02}.{ms:03}"


def spoken_parts(body):
    pos = 0
    for voice in VOICE.finditer(body):
        if body[pos : voice.start()].strip():
            yield "", body[pos : voice.start()]
        yield html.unescape(voice[1]), voice[2]
        pos = voice.end()
    if body[pos:].strip():
        yield "", body[pos:]


def srt_speakers(body):
    """Many exporters place separate named utterances on lines of one SRT cue."""
    speaker, lines = "", []
    for line in body.splitlines():
        label = PREFIX.match(line.removeprefix("- ").strip())
        if label:
            if lines:
                yield speaker, "\n".join(lines)
            speaker, words = label.groups()
            lines = [words]
        else:
            lines.append(line)
    if lines:
        yield speaker, "\n".join(lines)


# Recognize an exporter header only in its structural position, not when someone
# mentions a time or an arrow during ordinary speech.
TIMED_TXT_HEADER = re.compile(
    r"^[^:：\r\n]{1,255}?[（(]\d{1,3}:\d{2}(?::\d{2})?[)）]\s*[:：]"
)
SUBTITLE_TIMING = re.compile(r"^\s*(?:\d+:)?\d{2}:\d{2}[,.]\d{1,3}\s*-->")
SRT_TIMECODE_START = re.compile(r"^\s*\d+:\d{2}:\d{2}[,.]\d+")
BINARY_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def parse_transcript(filename: str, original: bytes) -> list[Cue]:
    ext = Path(filename).suffix.lower()
    try:
        text = original.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ValueError("Save the transcript as UTF-8 text") from None
    if BINARY_CONTROL.search(text):
        raise ValueError("The transcript contains binary control characters")
    if ext == ".txt":
        lines = text.splitlines()
        first_content = True
        for number, line in enumerate(lines, 1):
            stripped = line.strip()
            if not stripped:
                continue
            header = first_content and stripped.split(maxsplit=1)[0] == "WEBVTT"
            first_content = False
            if header or SUBTITLE_TIMING.match(stripped):
                raise ValueError(
                    f"Line {number}: timed subtitle in TXT. Upload as SRT or WebVTT"
                )
            if TIMED_TXT_HEADER.match(stripped):
                raise ValueError(
                    f"Line {number}: convert the timestamped speaker export to SRT or WebVTT to keep its timeline"
                )
        blocks = ((None, None, line) for line in lines if line.strip())
    elif ext in {".srt", ".vtt"}:
        if ext == ".srt":
            # A damaged separator after a cue number is otherwise absorbed into the previous speech.
            lines = text.splitlines()
            for number, (index, timing) in enumerate(zip(lines, lines[1:]), 2):
                if (
                    index.strip().isdigit()
                    and SRT_TIMECODE_START.match(timing)
                    and "-->" not in timing
                ):
                    raise ValueError(
                        f"Invalid subtitle timing on line {number}: expected -->"
                    )
        try:
            document = webvtt.from_buffer(
                StringIO(text, newline=None), format=ext[1:], strict=ext == ".vtt"
            )
        except MalformedFileError:
            raise ValueError(f"Invalid {ext[1:].upper()} header or first cue") from None
        except WebVTTError as exc:
            location = re.search(r"\bline (\d+)\b", str(exc))
            where = f" near line {location[1]}" if location else ""
            raise ValueError(
                f"Invalid subtitle{where}: check timing and cue structure"
            ) from None
        if document.parse_issues:
            raise ValueError(
                "Invalid subtitle near line " + str(document.parse_issues[0].line)
            )
        blocks = (
            (c.start_in_milliseconds, c.end_in_milliseconds, c.raw_text)
            for c in document
        )
    else:
        raise ValueError("Choose SRT, WebVTT or TXT")
    cues = []
    for index, (start, end, body) in enumerate(blocks, 1):
        if start is not None and end < start:
            raise ValueError(f"Cue {index}: end time precedes start time")
        if not body.strip():
            raise ValueError(f"Cue {index}: missing speech text")
        parts = (
            spoken_parts(body)
            if ext == ".vtt"
            else srt_speakers(body)
            if ext == ".srt"
            else [("", body)]
        )
        for speaker, words in parts:
            if ext != ".txt":
                words = html.unescape(MARKUP.sub("", words)).strip()
            prefix = PREFIX.match(words) if not speaker else None
            if prefix:
                speaker, words = prefix.groups()
            try:
                cues.append(Cue(start=start, end=end, speaker=speaker, text=words))
            except ValidationError as exc:
                issue = exc.errors(include_input=False, include_url=False)[0]
                raise ValueError(f"Cue {index}: {issue['msg']}") from None
            if len(cues) > 20000:
                raise ValueError("Too many transcript segments")
    if not cues:
        raise ValueError("Empty transcript")
    return cues


def export_transcript(cues: list[Cue], fmt: Literal["vtt", "srt", "txt"]) -> str:
    def labeled(c):
        return f"{c.speaker}：{c.text}" if c.speaker else c.text

    if fmt == "txt":
        return "\n\n".join(labeled(c) for c in cues) + "\n"
    captions = []
    for c in cues:
        if c.start is None or c.end is None:
            raise ValueError("Timed subtitles need a time range for every segment")
        words = html.escape(c.text, quote=False)
        if c.speaker and fmt == "vtt":
            words = f"<v {html.escape(c.speaker, quote=False)}>{words}</v>"
        elif fmt == "srt":
            words = html.escape(labeled(c), quote=False)
        # WebVTT playback requires a positive duration; archive and SRT keep the point.
        end = c.start + 1 if fmt == "vtt" and c.end == c.start else c.end
        captions.append(webvtt.Caption(timestamp(c.start), timestamp(end), words))
    out = StringIO()
    webvtt.WebVTT(captions=captions).write(out, format=fmt)
    return out.getvalue()


def transcript_summary(filename, cues):
    return {
        "transcript_format": Path(filename).suffix.lower()[1:],
        "segment_count": len(cues),
        "has_timeline": all(cue["start"] is not None for cue in cues),
    }


async def import_original(db, identity, filename: str, original: bytes, *, save=True):
    if len(original) > 4 * 1024 * 1024:
        raise HTTPException(413, "Transcript exceeds 4 MiB")
    previous = await db.get(MeetingTranscript, identity)
    if previous:
        if original != previous.original:
            raise HTTPException(409, "This meeting already has an original transcript")
        # Allow an idempotent retry of original bytes archived under older parsing rules.
        return {
            "revision": previous.revision,
            **transcript_summary(previous.filename, previous.cues),
        }
    filename = Path(filename).name[:255]
    try:
        cues = parse_transcript(filename, original)
    except ValueError as exc:
        raise HTTPException(422, "Invalid transcript: " + str(exc)[:200]) from None
    data = [cue.model_dump() for cue in cues]
    result = {
        "revision": 1,
        **transcript_summary(filename, data),
    }
    if not save:
        return result
    db.add(
        MeetingTranscript(
            meeting_id=identity,
            original=original,
            filename=filename,
            revision=1,
            cues=identified_cues(identity, data),
        )
    )
    return result
