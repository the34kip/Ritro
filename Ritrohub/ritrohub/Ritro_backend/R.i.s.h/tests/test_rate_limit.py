from fastapi import FastAPI, Request
from fastapi.testclient import TestClient
from app.core.rate_limit import SlidingWindowLimiter
from fastapi import HTTPException

app = FastAPI()
limiter = SlidingWindowLimiter()

@app.get("/limited")
def limited(request: Request):
    limiter.check(request, bucket="test", limit=2, window_seconds=60)
    return {"ok": True}

def test_limiter_blocks_after_limit():
    client = TestClient(app)
    assert client.get("/limited").status_code == 200
    assert client.get("/limited").status_code == 200
    response = client.get("/limited")
    assert response.status_code == 429
    assert response.headers.get("retry-after")
