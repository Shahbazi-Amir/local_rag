"""Conservative source quality checks without altering extracted offsets."""

from dataclasses import dataclass
from hashlib import sha256
import unicodedata

from knowledge import normalize_persian


@dataclass(frozen=True)
class SourceQuality:
    source: str
    source_sha256: str
    accepted_parts: tuple[str, ...]
    rejected_parts: tuple[tuple[str, str], ...]
    mixed_direction_parts: tuple[str, ...]
    pages_without_text: tuple[int, ...]
    duplicate_parts: tuple[tuple[str, str], ...]


def inspect_source(source):
    accepted, rejected, mixed, duplicates = [], [], [], []
    seen = {}
    for part, text in source.parts:
        normalized = normalize_persian(text).text
        if not normalized:
            rejected.append((part, "no_normalized_text"))
            continue
        if not any(char.isalnum() for char in normalized) and any(
            char == "\ufffd" or unicodedata.category(char) == "Co" for char in normalized
        ):
            rejected.append((part, "unmapped_text"))
            continue
        directions = {unicodedata.bidirectional(char) for char in text}
        if "L" in directions and directions.intersection({"R", "AL"}):
            mixed.append(part)
        digest = sha256(normalized.encode()).hexdigest()
        if digest in seen:
            duplicates.append((part, seen[digest]))
        else:
            seen[digest] = part
        accepted.append(part)
    return SourceQuality(source.source, source.source_sha256, tuple(accepted), tuple(rejected),
                         tuple(mixed), source.pages_without_text, tuple(duplicates))
