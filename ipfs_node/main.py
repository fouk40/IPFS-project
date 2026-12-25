import json
import logging
import os
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, File, HTTPException, Request, Response, UploadFile
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from ipfs_node.core import BlockStore, CHUNK_SIZE, InvalidCIDError, assemble_file

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ipfs-node")

DATA_DIR = os.getenv("DATA_DIR", "./data")
IPFS_PEER = os.getenv("IPFS_PEER", "").rstrip("/")
PEER_HEADER = "X-From-Peer"


class UploadResponse(BaseModel):
    cid: str
    size: int
    chunks: int


class ManifestResponse(BaseModel):
    size: int
    chunks: list[str]


@asynccontextmanager
async def lifespan(app: FastAPI):
    app.state.store = BlockStore(DATA_DIR)
    app.state.http = httpx.Client(timeout=15.0, trust_env=False)
    try:
        yield
    finally:
        app.state.http.close()


app = FastAPI(title="IPFS node", lifespan=lifespan)


@app.exception_handler(InvalidCIDError)
def handle_invalid_cid(request: Request, exc: InvalidCIDError):
    return JSONResponse(status_code=400, content={"detail": str(exc)})


def get_from_peer(request: Request, path: str) -> bytes | None:
    if not IPFS_PEER:
        return None
    try:
        resp = request.app.state.http.get(
            f"{IPFS_PEER}{path}",
            headers={PEER_HEADER: "1"},
        )
        if resp.status_code == 200:
            return resp.content
    except httpx.HTTPError as exc:
        logger.warning(f"peer request {path} failed: {exc}")
    return None


def fetch_manifest(request: Request, cid: str, from_peer: bool = False) -> bytes:
    store: BlockStore = request.app.state.store
    raw = store.get_manifest_raw(cid)
    if raw is not None:
        return raw

    if not from_peer:
        content = get_from_peer(request, f"/manifests/{cid}")
        if content is not None:
            try:
                store.save_manifest_raw(cid, content)
                return content
            except ValueError as exc:
                logger.warning(f"invalid manifest {cid} from peer: {exc}")

    raise HTTPException(status_code=404, detail="manifest not found")


def fetch_block(request: Request, cid: str, from_peer: bool = False) -> bytes:
    store: BlockStore = request.app.state.store
    data = store.get_block(cid)
    if data is not None:
        return data

    if not from_peer:
        content = get_from_peer(request, f"/blocks/{cid}")
        if content is not None:
            try:
                store.save_block(content, expected_cid=cid)
                return content
            except ValueError as exc:
                logger.warning(f"invalid block {cid} from peer: {exc}")

    raise HTTPException(status_code=404, detail=f"block not found: {cid}")


def notify_peer(request: Request, cid: str) -> None:
    if not IPFS_PEER:
        return
    try:
        resp = request.app.state.http.post(f"{IPFS_PEER}/sync/{cid}")
        if resp.status_code >= 400:
            logger.warning(f"peer sync {cid} returned {resp.status_code}")
    except httpx.HTTPError as exc:
        logger.warning(f"peer unreachable during sync {cid}: {exc}")


@app.put("/files", status_code=201, response_model=UploadResponse)
def upload_file(request: Request, file: UploadFile = File(...)):
    data = file.file.read()
    cid, manifest = request.app.state.store.save_file(data, chunk_size=CHUNK_SIZE)
    notify_peer(request, cid)
    return UploadResponse(cid=cid, size=manifest["size"], chunks=len(manifest["chunks"]))


@app.get("/files/{cid}", response_class=Response)
def download_file(cid: str, request: Request):
    manifest = json.loads(fetch_manifest(request, cid))
    blocks = {}
    for chunk_cid in set(manifest["chunks"]):
        blocks[chunk_cid] = fetch_block(request, chunk_cid)

    content = assemble_file(manifest, blocks.get)
    return Response(
        content=content,
        media_type="application/octet-stream",
        headers={"Content-Disposition": f'attachment; filename="{cid}"'},
    )


@app.get("/manifests/{cid}", response_model=ManifestResponse)
def get_manifest(cid: str, request: Request):
    from_peer = request.headers.get(PEER_HEADER) == "1"
    raw = fetch_manifest(request, cid, from_peer=from_peer)
    return Response(content=raw, media_type="application/json")


@app.get("/blocks/{cid}", response_class=Response)
def get_block(cid: str, request: Request):
    from_peer = request.headers.get(PEER_HEADER) == "1"
    data = fetch_block(request, cid, from_peer=from_peer)
    return Response(content=data, media_type="application/octet-stream")


@app.post("/sync/{cid}", include_in_schema=False)
def sync_file(cid: str, request: Request):
    manifest = json.loads(fetch_manifest(request, cid))
    for chunk_cid in set(manifest["chunks"]):
        fetch_block(request, chunk_cid)
    return {"cid": cid}
