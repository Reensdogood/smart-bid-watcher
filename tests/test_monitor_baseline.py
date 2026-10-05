from smart_bid_watcher.models import AppConfig, Notice
from smart_bid_watcher.monitor import MonitorWorker
from smart_bid_watcher.storage import Storage


class FakeProvider:
    notices: list[Notice] = []

    def __init__(self, service_key: str) -> None:
        assert service_key == "test-key"
        self.last_errors = []

    def fetch(self, start, end):
        return list(self.notices)


def config(**changes) -> AppConfig:
    values = dict(
        keywords=["스마트 경로당"],
        notice_types=["bid_notice"],
        exclusions=[],
        g2b_api_key="test-key",
        ntfy_enabled=False,
    )
    values.update(changes)
    return AppConfig(**values)


def test_only_the_first_install_check_creates_a_baseline(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr("smart_bid_watcher.monitor.G2BProvider", FakeProvider)
    old = Notice("G2B", "old-1", "스마트 경로당 기존 사업")
    new = Notice("G2B", "new-1", "스마트 경로당 신규 사업")

    FakeProvider.notices = [old]
    first = MonitorWorker(config(), run_once=True)._check_once()
    assert first.baseline_created
    assert first.new_notices == []

    FakeProvider.notices = [old, new]
    second = MonitorWorker(config(), run_once=True)._check_once()
    assert not second.baseline_created
    assert [notice.notice_id for notice in second.new_notices] == ["new-1"]


def test_filter_change_does_not_hide_an_unseen_notice(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr("smart_bid_watcher.monitor.G2BProvider", FakeProvider)
    old = Notice("G2B", "old-1", "스마트 경로당 기존 사업")
    new = Notice("G2B", "new-1", "이천 스마트 경로당 확대 구축 사업")

    FakeProvider.notices = [old]
    MonitorWorker(config(), run_once=True)._check_once()

    FakeProvider.notices = [old, new]
    changed = MonitorWorker(
        config(keywords=["이천", "스마트 경로당"]), run_once=True
    )._check_once()

    assert not changed.baseline_created
    assert [notice.notice_id for notice in changed.new_notices] == ["new-1"]


def test_upgrade_with_existing_database_does_not_reset_baseline(monkeypatch, tmp_path):
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.setattr("smart_bid_watcher.monitor.G2BProvider", FakeProvider)
    storage = Storage(tmp_path / "SmartBidWatcher" / "bid.db")
    storage.save_notice(
        Notice("G2B", "sent-1", "스마트 경로당 과거 사업"), status="sent"
    )
    unseen = Notice("G2B", "new-1", "스마트 경로당 확대 구축 사업")
    FakeProvider.notices = [unseen]

    result = MonitorWorker(config(), run_once=True)._check_once()

    assert not result.baseline_created
    assert [notice.notice_id for notice in result.new_notices] == ["new-1"]
    assert [notice.notice_id for notice in storage.pending_notices()] == ["new-1"]
