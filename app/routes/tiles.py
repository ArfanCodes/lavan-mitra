"""Satellite tile cache. Tiles (Sentinel-2 cloudless 2021 by EOX) are fetched once and kept on our server in India,
so maps load fast for Indian users. Only tiles covering India are served, so this cannot be used as an open proxy."""
from __future__ import annotations

import math
import threading

import httpx
from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import Response

from app import config, security

router = APIRouter()
UPSTREAM = "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2021_3857/default/g/{z}/{y}/{x}.jpg"
INDIA = (5.0, 66.0, 38.5, 99.0)  # south, west, north, east (includes Andaman and Nicobar)
MAX_Z = 14
_client = httpx.Client(timeout=httpx.Timeout(12.0, connect=4.0), limits=httpx.Limits(max_connections=16, max_keepalive_connections=8),
                       headers={"User-Agent": "LavanMitra/1.0 (student project tile cache)"})
_lock = threading.Lock()
CACHE_HEADERS = {"Cache-Control": "public, max-age=2592000, immutable", "Cross-Origin-Resource-Policy": "same-origin"}


def _tile_range(z: int) -> tuple[int, int, int, int]:
    s, w, n, e = INDIA
    def x_of(lon):
        return int((lon + 180.0) / 360.0 * (1 << z))
    def y_of(lat):
        r = math.radians(lat)
        return int((1.0 - math.asinh(math.tan(r)) / math.pi) / 2.0 * (1 << z))
    return x_of(w), x_of(e), y_of(n), y_of(s)


@router.get("/tiles/sat/{z}/{x}/{y}.jpg", dependencies=[Depends(security.rate_limit("tiles", 600, 60))])
def sat_tile(z: int, x: int, y: int):
    if not 0 <= z <= MAX_Z:
        raise HTTPException(status_code=404, detail="No tile")
    x0, x1, y0, y1 = _tile_range(z)
    if not (x0 - 1 <= x <= x1 + 1 and y0 - 1 <= y <= y1 + 1):
        raise HTTPException(status_code=404, detail="Outside India")
    path = config.AUDIO_CACHE_DIR.parent / "tiles" / str(z) / str(x) / f"{y}.jpg"
    if path.exists():
        return Response(path.read_bytes(), media_type="image/jpeg", headers={**CACHE_HEADERS, "X-Cache": "hit"})
    try:
        r = _client.get(UPSTREAM.format(z=z, x=x, y=y))
    except httpx.HTTPError:
        raise HTTPException(status_code=504, detail="Tile service slow")
    if r.status_code != 200 or not r.headers.get("content-type", "").startswith("image/"):
        raise HTTPException(status_code=404, detail="No tile")
    with _lock:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(r.content)
    return Response(r.content, media_type="image/jpeg", headers={**CACHE_HEADERS, "X-Cache": "miss"})
