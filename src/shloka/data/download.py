"""Download the pinned dataset file and fingerprint files with SHA-256."""

import hashlib
import shutil
from pathlib import Path

from huggingface_hub import hf_hub_download

_CHUNK_SIZE = 64 * 1024


def sha256_of_file(path: Path) -> str:
    """Return the SHA-256 of a file as 64 lowercase hex characters, reading it in chunks."""
    digest = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(_CHUNK_SIZE):
            digest.update(chunk)
    return digest.hexdigest()


def download_raw_dataset(dataset_id: str, filename: str, revision: str, dest_dir: Path) -> Path:
    """Fetch one file of a Hugging Face dataset at an exact revision and copy it into dest_dir.

    Network errors are not caught: a failed download must stop the build.
    """
    cached = hf_hub_download(repo_id=dataset_id, repo_type="dataset", filename=filename, revision=revision)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / Path(filename).name
    shutil.copy2(cached, dest)
    return dest
