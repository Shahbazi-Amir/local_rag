"""Deterministic R1 membership manifests and version deltas for TXT ingestion."""

from hashlib import sha256
import json

from knowledge_retrieval import prepare_txt


def _digest(value):
    encoded = json.dumps(value, ensure_ascii=False, sort_keys=True,
                         separators=(",", ":")).encode()
    return sha256(encoded).hexdigest()


def build_txt_manifest(corpus_id, paths):
    return manifest_for_prepared(corpus_id, prepare_txt(corpus_id, paths))


def manifest_for_prepared(corpus_id, prepared, schema="txt-membership.v1", normalization="persian.v1"):
    members = []
    for original, normalized in prepared:
        member = {
            "id": original.id, "source": original.source,
            "source_sha256": original.sha256, "line": original.line,
            "start": original.start, "end": original.end,
            "normalized_sha256": sha256(normalized.quote.encode()).hexdigest(),
        }
        if original.part is not None:
            member.update(part=original.part, extractor=original.extractor)
        if original.part_bbox is not None:
            member["part_bbox"] = list(original.part_bbox)
        members.append(member)
    payload = {
        "schema_version": schema,
        "normalization": normalization,
        "corpus_id": corpus_id,
        "members": members,
    }
    return {**payload, "version_sha256": _digest(payload)}


def verify_manifest(manifest):
    payload = {key: value for key, value in manifest.items() if key != "version_sha256"}
    if manifest.get("schema_version") not in ("txt-membership.v1", "part-membership.v1"):
        raise ValueError("unsupported membership schema")
    if _digest(payload) != manifest.get("version_sha256"):
        raise ValueError("membership hash mismatch")
    ids = {row["id"] for row in manifest["members"]}
    if len(ids) != len(manifest["members"]):
        raise ValueError("duplicate membership identity")
    return ids


def compare_membership(previous, candidate):
    old = verify_manifest(previous)
    new = verify_manifest(candidate)
    if any(previous[key] != candidate[key] for key in ("corpus_id", "normalization", "schema_version")):
        raise ValueError("membership comparison requires the same corpus and policy")
    return {"added": sorted(new - old), "removed": sorted(old - new),
            "unchanged": sorted(old & new)}
