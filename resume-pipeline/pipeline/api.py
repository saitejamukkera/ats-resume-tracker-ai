import json
import os
import re
import secrets
from contextlib import asynccontextmanager

import httpx
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, ValidationError

from .provider import PATTERNS, Client, ProviderError, RateLimited
from .runner import Generation
from .telemetry import Store, now, report


@asynccontextmanager
async def lifespan(app):
    app.state.store = Store()
    async with httpx.AsyncClient(timeout=90) as http:
        app.state.http = http
        yield


app = FastAPI(lifespan=lifespan)


class Input(BaseModel):
    jobDescription: str = ""
    baseResumeLatex: str = ""
    userInfo: str | None = None
    masterSubjects: str | None = None
    customPrompt: str | None = None
    llmProvider: str | None = None
    apiKeys: dict[str, str | None] | None = None
    provider: str = ""
    apiKey: str = ""


@app.get("/health")
async def health():
    return {"status": "ok", "service": "resume-pipeline", "timestamp": now()}


async def stream(generation):
    try:
        async for event, data in generation.events():
            yield f"event: {event}\ndata: {json.dumps(data)}\n\n"
    except Exception as exc:  # noqa: BLE001 - sanitize all unexpected server errors
        data = {
            "error": str(exc)
            if isinstance(exc, ProviderError)
            else "Pipeline execution failed"
        }
        if isinstance(exc, RateLimited):
            data.update(rateLimited=True, retryAfterSeconds=exc.seconds)
        yield f"event: error\ndata: {json.dumps(data)}\n\n"


@app.post("/validate-key")
@app.post("/parse-jd")
@app.post("/generate")
@app.post("/generate-stream")
async def post(request: Request):
    raw = bytearray()
    async for chunk in request.stream():
        if len(raw) + len(chunk) > 5 * 1024**2:
            return JSONResponse({"error": "Request too large"}, 413)
        raw.extend(chunk)
    try:
        body = Input.model_validate_json(raw).model_dump()
    except ValidationError:
        return JSONResponse({"error": "Invalid request body"}, 400)
    path = request.url.path
    http = app.state.http
    if path == "/validate-key":
        provider, key = body["provider"], body["apiKey"].strip()
        if provider not in PATTERNS:
            return {"valid": False, "message": "Invalid provider."}
        if not re.fullmatch(PATTERNS[provider], key, re.ASCII):
            return {
                "valid": False,
                "message": f"Invalid {provider.upper()} API key format."
                if key
                else "Key is empty.",
            }
        try:
            await Client(
                http, {"apiKeys": {provider: key}, "llmProvider": provider}
            ).ask("hi")
            return {"valid": True}
        except ProviderError as exc:
            return {"valid": False, "message": str(exc)}
    parsing = path == "/parse-jd"
    if not body["jobDescription"].strip() or (
        not parsing and not body["baseResumeLatex"].strip()
    ):
        return JSONResponse(
            {
                "error": "Missing required field: jobDescription"
                if parsing
                else "Missing required fields: baseResumeLatex, jobDescription"
            },
            400,
        )
    client = Client(http, body)
    try:
        if parsing:
            job = await client.parse(body["jobDescription"])
            return job.model_dump(exclude={"educationLevel"})
        generation = Generation(client, body, app.state.store)
        if path == "/generate-stream":
            return StreamingResponse(
                stream(generation),
                media_type="text/event-stream",
                headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
            )
        async for _ in generation.events():
            pass
        return generation.result
    except RateLimited as exc:
        return JSONResponse(
            {
                "error": "Rate limit exceeded",
                "message": str(exc),
                "retryAfterSeconds": exc.seconds,
            },
            429,
        )
    except Exception as exc:  # noqa: BLE001 - sanitize all unexpected server errors
        return JSONResponse(
            {
                "error": "JD parsing failed"
                if parsing
                else "Pipeline execution failed",
                "message": str(exc)
                if isinstance(exc, ProviderError)
                else "Unable to process request",
            },
            500,
        )


@app.get("/admin/traces")
@app.get("/admin/analytics")
async def admin(request: Request):
    key = os.getenv("ADMIN_API_KEY")
    if not key:
        return JSONResponse({"error": "ADMIN_API_KEY not configured"}, 403)
    if not secrets.compare_digest(
        request.headers.get("authorization", "").encode(), f"Bearer {key}".encode()
    ):
        return JSONResponse({"error": "Unauthorized"}, 401)
    items = app.state.store.items
    if request.url.path.endswith("/analytics"):
        return report(items)
    try:
        limit = int(request.query_params.get("limit", "10"))
    except ValueError:
        limit = 10
    return list(items)[: max(1, min(100, limit or 10))]
