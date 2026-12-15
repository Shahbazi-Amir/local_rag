"""Load external, pinned release-review evidence bound to a concrete version."""

from hashlib import sha256
import json


_FIELDS = ("id", "corpus_id", "membership_sha256", "model_revision", "dense_sha256", "sparse_sha256")


def pinned_release_review(path, expected_sha, policy_sha, operation):
    raw = path.read_bytes()
    if sha256(raw).hexdigest() != expected_sha:
        raise ValueError("release review SHA-256 mismatch")
    evidence = json.loads(raw)
    if (evidence["schema"] != "release-review.v1" or evidence["policy_sha256"] != policy_sha
            or evidence["operation"] != operation or evidence["gates"] != {"G1": "PASS", "G2": "PASS"}
            or not isinstance(evidence["review_reference"], str)
            or not evidence["review_reference"].strip()):
        raise ValueError("release review does not satisfy the requested policy")

    def review(receipt, rollback):
        if evidence["operation"] != ("rollback" if rollback else "confirm"):
            return None
        if evidence["target"] != {key: receipt[key] for key in _FIELDS}:
            return None
        return expected_sha

    return review
