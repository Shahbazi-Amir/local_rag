"""Verify release authority against disposable OpenSSH identities."""

from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from release_trust import verified_release_review


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def main():
    with TemporaryDirectory() as directory:
        root = Path(directory)
        key = root / "reviewer"
        subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
        allowed = root / "allowed_signers"
        allowed.write_text('reviewer namespaces="local-rag-release-v1" '
                           + key.with_suffix(".pub").read_text())
        policy = "1" * 64
        target = {key: key for key in ("id", "corpus_id", "membership_sha256", "model_revision",
                                      "dense_sha256", "sparse_sha256")}
        evidence = {"schema": "release-review.v1", "operation": "confirm", "policy_sha256": policy,
                    "gates": {"G1": "PASS", "G2": "PASS"}, "review_reference": "isolated fixture",
                    "reviewer_principal": "reviewer", "target": target}
        review = root / "review.json"
        review.write_text(json.dumps(evidence))
        subprocess.run(["ssh-keygen", "-Y", "sign", "-f", str(key), "-n", "local-rag-release-v1",
                        str(review)], check=True, capture_output=True)
        sig = review.with_suffix(".json.sig")
        params = dict(review_sha=digest(review), signer_policy_sha=digest(allowed),
                      principal="reviewer", release_policy_sha=policy, operation="confirm")
        callback = verified_release_review(review, sig, allowed, **params)
        assert callback(target, False) == params["review_sha"]
        for invalid in ({"principal": "other"}, {"signer_policy_sha": "0"*64}):
            try:
                verified_release_review(review, sig, allowed, **{**params, **invalid})
            except ValueError:
                pass
            else:
                raise AssertionError("untrusted review accepted")
        evidence["review_reference"] = "tampered"
        review.write_text(json.dumps(evidence))
        try:
            verified_release_review(review, sig, allowed, **{**params, "review_sha": digest(review)})
        except ValueError as exc:
            assert "signature not trusted" in str(exc)
        else:
            raise AssertionError("tampered signed bytes accepted")
        print(json.dumps({"exit": 0, "valid_signature": True, "wrong_principal_rejected": True,
                          "wrong_signer_policy_rejected": True, "tampered_signature_rejected": True,
                          "authority": "isolated Ed25519 fixture"}, indent=2))


if __name__ == "__main__":
    main()
