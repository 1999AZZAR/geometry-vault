import pytest
from fastapi.testclient import TestClient

from api.main import app, cached_render_svg, limiter
from api.models import GenerateRequest


@pytest.fixture
def client():
    limiter.reset()
    return TestClient(app)


def status(client, path, **params):
    return client.get(path, params=params).status_code


def first_429(client, path, limit, **params):
    for n in range(1, limit + 2):
        code = status(client, path, **params)
        if code == 429:
            return n
        assert code == 200, (path, n, code)
    return None


def test_cors_allows_any_origin(client):
    r = client.get("/api/health", headers={"Origin": "https://example.org"})
    assert r.headers["access-control-allow-origin"] in ("*", "https://example.org")


@pytest.mark.parametrize(
    "params",
    [
        {"seed": "x" * 129},
        {"colors": "#" + "a" * 256},
        {"ratio_w": 0},
        {"ratio_h": 17},
        {"format": "gif"},
        {"format": "png", "scale": 799},
        {"format": "png", "scale": 4801},
    ],
)
def test_rejects_out_of_range_input(client, params):
    assert status(client, "/api/generate", **params) == 422


def test_palette_keeps_only_hex_colors():
    assert GenerateRequest(colors="red, #112233, #abc").colors == "#112233, #abc"
    assert GenerateRequest(colors="red, blue").colors == GenerateRequest().colors


def test_generation_limited_to_20_per_minute(client):
    assert first_429(client, "/api/generate", 20, seed="rate") == 21


def test_preview_limited_to_30_per_minute(client):
    assert first_429(client, "/api/preview", 30, seed="rate") == 31


def test_svg_cache_holds_1024_entries():
    assert cached_render_svg.cache_info().maxsize == 1024


def test_post_generation_limited_to_20_per_minute(client):
    codes = [client.post("/api/generate", json={"seed": "rate"}).status_code for _ in range(21)]
    assert codes[:20] == [200] * 20 and codes[20] == 429
