"""Versioned TXT lineage and source-aligned Persian normalization for R1."""

from dataclasses import dataclass
from hashlib import sha256
import unicodedata

from local_rag import PERSIAN_LETTERS


@dataclass(frozen=True)
class Document:
    corpus_id: str
    source_path: str
    source_id: str
    content_sha256: str
    text: str
    schema_version: str = "document.v1"
    part: str | None = None
    extractor: str | None = None

    @classmethod
    def from_txt(cls, corpus_id, source_path, raw):
        if not corpus_id.strip() or "\0" in corpus_id:
            raise ValueError("invalid corpus identity")
        if "\0" in source_path or any(p in ("", ".", "..") for p in source_path.split("/")):
            raise ValueError("source path must be canonical and relative")
        source_id = sha256(f"{corpus_id}\0{source_path}".encode()).hexdigest()
        return cls(corpus_id, source_path, source_id, sha256(raw).hexdigest(),
                   raw.decode("utf-8"))

    @classmethod
    def from_extracted_part(cls, corpus_id, source, source_sha256, extractor, part, text):
        source_doc = cls.from_txt(corpus_id, source, b"")
        identity = sha256(f"{source_doc.source_id}\0{extractor}\0{part}".encode()).hexdigest()
        return cls(corpus_id, source, identity, source_sha256, text,
                   part=part, extractor=extractor)

    def locate(self, start, end):
        if not 0 <= start < end <= len(self.text):
            raise ValueError("invalid original character span")
        return Locator(self.source_id, self.content_sha256, start, end, self.part, self.extractor)


@dataclass(frozen=True)
class Locator:
    source_id: str
    content_sha256: str
    start: int
    end: int

    part: str | None = None
    extractor: str | None = None

    def quote(self, document):
        if (self.source_id, self.content_sha256, self.part, self.extractor) != (
                document.source_id, document.content_sha256, document.part, document.extractor):
            raise ValueError("locator belongs to a different source or revision")
        if not 0 <= self.start < self.end <= len(document.text):
            raise ValueError("invalid original character span")
        return document.text[self.start:self.end]


@dataclass(frozen=True)
class TextChunk:
    id: str
    locator: Locator
    text: str
    schema_version: str = "chunk.v1"

    @classmethod
    def from_span(cls, document, start, end):
        locator = document.locate(start, end)
        identity = f"{locator.source_id}:{locator.content_sha256}:{start}:{end}"
        return cls(sha256(identity.encode()).hexdigest(), locator, locator.quote(document))


@dataclass(frozen=True)
class NormalizedText:
    text: str
    spans: tuple[tuple[int, int], ...]
    policy_version: str = "persian.v1"

    def original_span(self, start, end):
        if not 0 <= start < end <= len(self.spans):
            raise ValueError("invalid normalized character span")
        return self.spans[start][0], self.spans[end - 1][1]


def normalize_persian(text, policy="persian.v1"):
    """Normalize Persian text, leaving digits and original source text intact."""
    if policy not in ("persian.v1", "persian.v2"):
        raise ValueError("unknown Persian normalization policy")
    controls = "\ufeff\u200e\u200f\u2060"
    output = []
    spans = []
    index = 0
    while index < len(text):
        start = index
        index += 1
        char = text[start]
        if char in controls:
            between_letters = (start > 0 and index < len(text)
                               and text[start - 1].isalpha() and text[index].isalpha())
            if not between_letters:
                continue
            char = "\u200c"
        elif char == "\u00ad":
            continue
        elif char.isspace():
            while index < len(text) and text[index].isspace():
                index += 1
            if not output:
                continue
            if output[-1] == " ":
                spans[-1] = spans[-1][0], index
                continue
            char = " "
        else:
            while index < len(text) and unicodedata.category(text[index]).startswith("M"):
                index += 1
            segment = text[start:index]
            if policy == "persian.v2" and ("\ufb50" <= char <= "\ufdff" or "\ufe70" <= char <= "\ufefc"):
                segment = unicodedata.normalize("NFKC", segment)
            char = unicodedata.normalize("NFC", segment).translate(PERSIAN_LETTERS)
        output.extend(char)
        spans.extend([(start, index)] * len(char))
    if output and output[-1] == " ":
        output.pop()
        spans.pop()
    return NormalizedText("".join(output), tuple(spans), policy)
