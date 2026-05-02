import asyncio
from contextlib import asynccontextmanager
from typing import Optional

import requests as http_requests
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from ikpu.config import (
    DEFAULT_LANG,
    CRON_INTERVAL,
    MXIK_HISTORY_URL,
    LANG_PACKAGE_NAME_MAP,
)
from ikpu.indexer import get_all_indexes, find_by_barcode, find_top_matches
from ikpu.updater import check_and_update

INDEX = {}
BUSY = False
BUSY_REASON = ""


def fetch_mxik_details(ikpu_code, language):
    try:
        resp = http_requests.get(f"{MXIK_HISTORY_URL}/{ikpu_code}", timeout=5)
        resp.raise_for_status()
        body = resp.json()
        if not body.get("success") or not body.get("data"):
            return None

        data = body["data"]
        result = {
            "created_at": data.get("createdAt"),
            "updated_at": data.get("updatedAt"),
            "is_active": data.get("isActive"),
            "status": data.get("status"),
            "package_code": None,
            "package_name": None,
            "package_type": None,
        }

        packages = data.get("packageNames")
        if packages and len(packages) > 0:
            pkg = packages[0]
            result["package_code"] = pkg.get("code")
            name_field = LANG_PACKAGE_NAME_MAP.get(language, "nameRu")
            result["package_name"] = pkg.get(name_field)
            result["package_type"] = pkg.get("packageType")

        return result
    except Exception:
        return None


async def cron_update_loop():
    while True:
        await asyncio.sleep(CRON_INTERVAL)
        await run_update()


async def run_update():
    global BUSY, BUSY_REASON
    if BUSY:
        return
    BUSY = True
    BUSY_REASON = "check-update"
    try:
        loop = asyncio.get_event_loop()
        updated = await loop.run_in_executor(None, check_and_update)
        if updated:
            print("Updates found — rebuilding indexes...")
            BUSY_REASON = "rebuild-cache (after update)"
            indexes = await loop.run_in_executor(None, lambda: get_all_indexes(force_rebuild=True))
            INDEX.update(indexes)
            print("Indexes updated")
    except Exception as e:
        print(f"Update error: {e}")
    finally:
        BUSY = False
        BUSY_REASON = ""


@asynccontextmanager
async def lifespan(app: FastAPI):
    print("Loading indexes...")
    indexes = get_all_indexes()
    INDEX.update(indexes)
    langs = list(INDEX.keys())
    total = sum(len(v["ikpu_df"]) for v in INDEX.values())
    print(f"Service ready: {langs}, {total} IKPU entries")

    cron_task = asyncio.create_task(cron_update_loop())
    print(f"Cron started: checking updates every {CRON_INTERVAL // 60} min")

    yield

    cron_task.cancel()
    INDEX.clear()


app = FastAPI(
    title="IKPU Matcher API",
    description="Match products with IKPU codes by name or barcode",
    lifespan=lifespan,
)


class SearchRequest(BaseModel):
    query: Optional[str] = None
    barcode: Optional[str] = None
    language: str = DEFAULT_LANG
    top_k: int = 5


class MatchResult(BaseModel):
    ikpu: str
    name: str
    similarity: float
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    is_active: Optional[str] = None
    status: Optional[int] = None
    package_code: Optional[int] = None
    package_name: Optional[str] = None
    package_type: Optional[str] = None


class SearchResponse(BaseModel):
    query: Optional[str] = None
    barcode: Optional[str] = None
    language: str
    results: list[MatchResult]


@app.get("/health")
async def health():
    langs = {}
    for lang, idx in INDEX.items():
        langs[lang] = len(idx["ikpu_df"])
    return {
        "status": "ok",
        "languages": langs,
        "busy": BUSY,
        "busy_reason": BUSY_REASON,
    }


def enrich_results(matches, language, top_k):
    results = []
    for m in matches[:top_k]:
        details = fetch_mxik_details(m["ikpu"], language)
        result = MatchResult(
            ikpu=m["ikpu"],
            name=m["name"],
            similarity=m["similarity"],
        )
        if details:
            result.created_at = details["created_at"]
            result.updated_at = details["updated_at"]
            result.is_active = details["is_active"]
            result.status = details["status"]
            result.package_code = details["package_code"]
            result.package_name = details["package_name"]
            result.package_type = details["package_type"]
        results.append(result)
    return results


@app.post("/search", response_model=SearchResponse)
async def search(req: SearchRequest):
    if not req.query and not req.barcode:
        raise HTTPException(400, "Provide query or barcode")

    if req.language not in INDEX:
        available = list(INDEX.keys())
        raise HTTPException(400, f"Language '{req.language}' not available. Available: {available}")

    idx = INDEX[req.language]
    ikpu_df = idx["ikpu_df"]

    if req.barcode:
        bc_matches = find_by_barcode(req.barcode, ikpu_df)
        if bc_matches:
            loop = asyncio.get_event_loop()
            results = await loop.run_in_executor(
                None, lambda: enrich_results(bc_matches, req.language, req.top_k)
            )
            return SearchResponse(query=req.query, barcode=req.barcode, language=req.language, results=results)

    if req.query:
        matches = find_top_matches(
            req.query,
            idx["vectorizer"],
            idx["tfidf_matrix"],
            ikpu_df,
            top_k=req.top_k,
        )
        loop = asyncio.get_event_loop()
        results = await loop.run_in_executor(
            None, lambda: enrich_results(matches, req.language, req.top_k)
        )
    else:
        results = []

    return SearchResponse(query=req.query, barcode=req.barcode, language=req.language, results=results)


async def _rebuild_in_background():
    global BUSY, BUSY_REASON
    try:
        loop = asyncio.get_event_loop()
        indexes = await loop.run_in_executor(None, lambda: get_all_indexes(force_rebuild=True))
        INDEX.update(indexes)
        print("Cache rebuilt for all languages")
    finally:
        BUSY = False
        BUSY_REASON = ""


@app.post("/rebuild-cache")
async def rebuild_cache():
    global BUSY, BUSY_REASON
    if BUSY:
        return {"status": "in_progress", "message": f"Busy: {BUSY_REASON}"}
    BUSY = True
    BUSY_REASON = "rebuild-cache"
    asyncio.create_task(_rebuild_in_background())
    return {"status": "accepted", "message": "Rebuild started"}


@app.post("/check-update")
async def check_update():
    global BUSY
    if BUSY:
        return {"status": "in_progress", "message": f"Busy: {BUSY_REASON}"}
    asyncio.create_task(run_update())
    return {"status": "accepted", "message": "Update check started"}


def main():
    import uvicorn

    uvicorn.run("ikpu.api:app", host="0.0.0.0", port=8044)
