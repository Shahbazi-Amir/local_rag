"""Verify release review identity against a separately pinned OpenSSH signer policy."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from release_review import pinned_release_review


def verified_release_review(path, signature, allowed_signers, *, review_sha, signer_policy_sha,
                            principal, release_policy_sha, operation):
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
             "-n", "local-rag-release-v1", "-s", str(signed)],
            input=payload, capture_output=True, timeout=10,
        )
        if check.returncode:
            raise ValueError("release review signature not trusted")
    return pinned_release_review(path, review_sha, release_policy_sha, operation)
