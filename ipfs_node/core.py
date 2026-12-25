import hashlib
import json
import re
from pathlib import Path

CHUNK_SIZE = 32 * 1024
CID_RE = re.compile(r"[0-9a-f]{64}")


class InvalidCIDError(ValueError):
    pass


def is_valid_cid(cid: str) -> bool:
    return bool(CID_RE.fullmatch(cid))


def compute_cid(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def split_chunks(data: bytes, chunk_size: int = CHUNK_SIZE) -> list[bytes]:
    if chunk_size <= 0:
        raise ValueError("chunk_size must be positive")
    return [data[i : i + chunk_size] for i in range(0, len(data), chunk_size)]


def encode_manifest(manifest: dict) -> bytes:
    return json.dumps(manifest, sort_keys=True, separators=(",", ":")).encode("utf-8")


def assemble_file(manifest: dict, get_block) -> bytes:
    chunks = manifest.get("chunks")
    if not isinstance(chunks, list):
        raise ValueError("invalid manifest")

    parts = []
    for cid in chunks:
        block = get_block(cid)
        if block is None:
            raise FileNotFoundError(f"missing block {cid}")
        if compute_cid(block) != cid:
            raise ValueError(f"checksum mismatch for {cid}")
        parts.append(block)

    result = b"".join(parts)
    if "size" in manifest and len(result) != manifest["size"]:
        raise ValueError("assembled file size mismatch")
    return result


class BlockStore:
    def __init__(self, data_dir: str | Path) -> None:
        base = Path(data_dir)
        self.blocks_dir = base / "blocks"
        self.manifests_dir = base / "manifests"
        self.blocks_dir.mkdir(parents=True, exist_ok=True)
        self.manifests_dir.mkdir(parents=True, exist_ok=True)

    def block_path(self, cid: str) -> Path:
        if not is_valid_cid(cid):
            raise InvalidCIDError(f"invalid cid: {cid}")
        return self.blocks_dir / cid

    def manifest_path(self, cid: str) -> Path:
        if not is_valid_cid(cid):
            raise InvalidCIDError(f"invalid cid: {cid}")
        return self.manifests_dir / f"{cid}.json"

    def save_block(self, data: bytes, expected_cid: str | None = None) -> str:
        cid = compute_cid(data)
        if expected_cid is not None and cid != expected_cid:
            raise ValueError(f"cid mismatch: expected {expected_cid}, got {cid}")
        path = self.blocks_dir / cid
        if not path.exists():
            path.write_bytes(data)
        return cid

    def get_block(self, cid: str) -> bytes | None:
        path = self.block_path(cid)
        return path.read_bytes() if path.exists() else None

    def save_manifest(self, manifest: dict) -> str:
        raw = encode_manifest(manifest)
        cid = compute_cid(raw)
        path = self.manifests_dir / f"{cid}.json"
        if not path.exists():
            path.write_bytes(raw)
        return cid

    def save_manifest_raw(self, cid: str, raw: bytes) -> None:
        path = self.manifest_path(cid)
        if compute_cid(raw) != cid:
            raise ValueError("manifest cid mismatch")
        manifest = json.loads(raw)
        if (
            not isinstance(manifest, dict)
            or not isinstance(manifest.get("chunks"), list)
            or not all(isinstance(c, str) and is_valid_cid(c) for c in manifest["chunks"])
            or not isinstance(manifest.get("size"), int)
            or manifest["size"] < 0
        ):
            raise ValueError("invalid manifest structure")
        if not path.exists():
            path.write_bytes(raw)

    def get_manifest_raw(self, cid: str) -> bytes | None:
        path = self.manifest_path(cid)
        return path.read_bytes() if path.exists() else None

    def save_file(self, data: bytes, chunk_size: int = CHUNK_SIZE) -> tuple[str, dict]:
        chunk_cids = [self.save_block(chunk) for chunk in split_chunks(data, chunk_size)]
        manifest = {"size": len(data), "chunks": chunk_cids}
        cid = self.save_manifest(manifest)
        return cid, manifest
