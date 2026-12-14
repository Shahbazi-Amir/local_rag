"""Publish immutable local artifacts on one filesystem."""

from hashlib import file_digest
import os
from pathlib import Path
from tempfile import NamedTemporaryFile


def publish_artifact(path, write):
    """Write and fsync privately before publishing without replacement."""
    with NamedTemporaryFile(dir=path.parent, prefix=".artifact-", delete=False) as staged:
        temp_path = Path(staged.name)
        try:
            write(staged)
            staged.flush()
            os.fsync(staged.fileno())
            staged.seek(0)
            digest = file_digest(staged, "sha256").hexdigest()
            os.link(temp_path, path)
            directory = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory)
            finally:
                os.close(directory)
        finally:
            temp_path.unlink()
    return digest
