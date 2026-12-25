import io
import os
import random

import httpx
from fastapi import FastAPI, HTTPException
from PIL import Image, ImageDraw
from pydantic import BaseModel

IPFS_NODE_URL = os.getenv("IPFS_NODE_URL", "http://ipfs-node-1:8000").rstrip("/")

app = FastAPI(title="IPFS uploader")


class UploadResponse(BaseModel):
    cid: str
    size: int
    chunks: int


def make_image(width: int = 512, height: int = 512) -> bytes:
    bg = (random.randint(20, 180), random.randint(20, 180), random.randint(20, 180))
    img = Image.new("RGB", (width, height), bg)
    draw = ImageDraw.Draw(img)

    for _ in range(40):
        x = random.randint(0, width - 1)
        y = random.randint(0, height - 1)
        size = random.randint(20, 150)
        color = (random.randint(0, 255), random.randint(0, 255), random.randint(0, 255))
        if random.random() < 0.5:
            draw.ellipse((x, y, x + size, y + size), fill=color)
        else:
            draw.rectangle((x, y, x + size, y + size), fill=color)

    noise = Image.frombytes("RGB", (width, height), os.urandom(width * height * 3))
    img = Image.blend(img, noise, 0.08)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


@app.post("/generate", status_code=201, response_model=UploadResponse)
def generate_and_upload():
    image_bytes = make_image()
    try:
        with httpx.Client(timeout=20.0, trust_env=False) as client:
            resp = client.put(
                f"{IPFS_NODE_URL}/files",
                files={"file": ("generated.png", image_bytes, "image/png")},
            )
            resp.raise_for_status()
    except httpx.HTTPError as exc:
        raise HTTPException(status_code=502, detail=f"upload failed: {exc}")

    return resp.json()
