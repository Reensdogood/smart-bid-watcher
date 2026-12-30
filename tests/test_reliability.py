from datetime import datetime, timedelta
from pathlib import Path
import ssl

import pytest
from smart_bid_watcher import tls, monitor
from smart_bid_watcher.models import AppConfig, Notice
from smart_bid_watcher.storage import Storage
from smart_bid_watcher.providers.g2b import G2BProvider
from smart_bid_watcher.providers.pre_spec import PreSpecificationProvider


@pytest.fixture(autouse=True)
def isolated(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))


def test_cleanup_and_race(monkeypatch):
    path = Path(tls.ca_path())
    monkeypatch.setattr(tls.certifi, "where", lambda: "missing")
    for i in range(200):
        if i % 2:
            path.unlink()
        else:
            path.write_bytes(b"broken")
        assert Path(tls.ca_path()).read_bytes() == tls._bundle
    attempts = []
    def request(url, verify):
        attempts.append(url)
        if len(attempts) == 1:
            path.unlink()
            raise OSError("Could not find a suitable TLS CA certificate bundle, invalid path")
        return ssl.create_default_context(cafile=verify).cert_store_stats()["x509_ca"]
    assert tls.secure_request(request, "test") > 0
    assert len(attempts) == 2


def test_long_gap_and_partial_failure(monkeypatch):
    storage = Storage()
    start = datetime.now() - timedelta(days=24)
    storage.set_meta("checked_bid_notice", start.isoformat())
    storage.set_meta("baseline_initialized", "1")
    calls = []
    def fetch(self, begin, end):
        calls.append((begin, end))
        self.last_errors = ["partial"]
        return [Notice("G2B", "1", "스마트 경로당")]
    monkeypatch.setattr(G2BProvider, "fetch", fetch)
    config = AppConfig(g2b_api_key="dummy", notice_types=["bid_notice"], ntfy_enabled=False)
    worker = monitor.MonitorWorker(config)
    for _ in range(3):
        worker._check_once()
    assert storage.get_meta("failures") == "3"
    assert storage.get_meta("checked_bid_notice") == start.isoformat()
    assert calls[3][0] <= start
    assert all(end - begin <= timedelta(days=7) for begin, end in calls)
    assert len(storage.pending_notices()) == 1
    monkeypatch.setattr(G2BProvider, "fetch", lambda *args: [])
    worker._check_once()
    assert storage.get_meta("failures") == "0"
    assert storage.get_meta("last_ok")


@pytest.mark.parametrize("provider", [G2BProvider, PreSpecificationProvider])
def test_more_than_ten_pages(provider, monkeypatch):
    obj = provider("test")
    pages = []
    class Response:
        def raise_for_status(self):
            pass
        def json(self):
            return {"body": {"items": [{"bidNtceNo":"1", "bfSpecRgstNo":"1"}]*100,
                             "totalCount":1100}}
    def get(url, params, **kwargs):
        pages.append(params["pageNo"])
        return Response()
    monkeypatch.setattr(obj.session, "get", get)
    obj._fetch_category("용역", "test", datetime.now(), datetime.now())
    assert pages == list(range(1, 12))
