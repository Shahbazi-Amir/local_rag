"""Verify release review identity against a separately pinned OpenSSH signer policy."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from release_review import pinned_release_review


def _verified_document(path, signature, allowed_signers, *, review_sha, signer_policy_sha,
                       principal, namespace):
    payload = path.read_bytes()
    trust_policy = allowed_signers.read_bytes()
    if sha256(payload).hexdigest() != review_sha:
        raise ValueError("review SHA-256 mismatch")
    if sha256(trust_policy).hexdigest() != signer_policy_sha:
        raise ValueError("signer policy SHA-256 mismatch")
    if not principal or any(char.isspace() for char in principal):
        raise ValueError("invalid review principal")
    evidence = json.loads(payload)
    if evidence.get("reviewer_principal") != principal:
        raise ValueError("signed review principal mismatch")
    with TemporaryDirectory() as work:
        root = Path(work)
        signers, signed = root / "signers", root / "review.sig"
        signers.write_bytes(trust_policy)
        signed.write_bytes(signature.read_bytes())
        check = subprocess.run(
            ["ssh-keygen", "-Y", "verify", "-f", str(signers), "-I", principal,
             "-n", namespace, "-s", str(signed)],
            input=payload, capture_output=True, timeout=10,
        )
        if check.returncode:
            raise ValueError("release review signature not trusted")
    return evidence


def verified_release_review(path, signature, allowed_signers, *, review_sha, signer_policy_sha,
                            principal, release_policy_sha, operation):
    _verified_document(path, signature, allowed_signers, review_sha=review_sha,
                       signer_policy_sha=signer_policy_sha, principal=principal,
                       namespace="local-rag-release-v1")
    return pinned_release_review(path, review_sha, release_policy_sha, operation)


def verified_restore_source(bundle, authorization, signature, allowed_signers, *,
                            authorization_sha, signer_policy_sha, principal, restore_policy_sha,
                            review):
    """Require independent, current pinned authorization AND a release review.

    The caller must obtain the current authorization SHA and signer policy
    from a trusted authority, never derive trust solely from the bundle.
    """
    import re
    from knowledge_restore import RestoreSource

    evidence = _verified_document(authorization, signature, allowed_signers,
                                  review_sha=authorization_sha, signer_policy_sha=signer_policy_sha,
                                  principal=principal, namespace="local-rag-restore-v1")
    fields = {"schema", "policy_sha256", "reviewer_principal", "corpus_id", "active_id",
              "manifest_sha256", "retirement_sha256", "identity_sha256"}
    pins = ("policy_sha256", "active_id", "manifest_sha256", "retirement_sha256", "identity_sha256")
    if (set(evidence) != fields or evidence["schema"] != "active-restore-authorization.v1"
            or evidence["policy_sha256"] != restore_policy_sha
            or not isinstance(evidence["corpus_id"], str) or not evidence["corpus_id"].strip()
            or any(not isinstance(evidence[key], str) or not re.fullmatch(r"[a-f0-9]{64}", evidence[key])
                   for key in pins)):
        raise ValueError("invalid signed restore authorization")

    def reviewed(receipt, rollback):
        if (receipt["id"], receipt["corpus_id"]) != (evidence["active_id"], evidence["corpus_id"]):
            return None
        release = review(receipt, rollback)
        return (f"{release}; restore-authorization-sha256={authorization_sha}"
                if isinstance(release, str) and release.strip() else None)

    return RestoreSource(bundle, evidence["manifest_sha256"], evidence["retirement_sha256"],
                         reviewed, evidence["identity_sha256"], evidence["active_id"], evidence["corpus_id"])
