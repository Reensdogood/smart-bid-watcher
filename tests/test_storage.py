from smart_bid_watcher.models import Notice
from smart_bid_watcher.storage import Storage


def test_notice_is_unique_and_pending_can_be_updated(tmp_path):
    storage = Storage(tmp_path / "test.db")
    item = Notice("G2B", "2026-00", "스마트 경로당", matched_keywords=["경로당"])
    assert storage.save_notice(item)
    assert not storage.save_notice(item)
    assert storage.has_seen("G2B", "2026-00")
    assert len(storage.pending_notices()) == 1
    storage.mark_notification(item, "sent")
    assert storage.pending_notices() == []


def test_metadata_round_trip(tmp_path):
    storage = Storage(tmp_path / "test.db")
    assert storage.get_meta("baseline") == ""
    storage.set_meta("baseline", "1")
    assert storage.get_meta("baseline") == "1"


def test_pending_can_be_silenced_when_filter_baseline_changes(tmp_path):
    storage = Storage(tmp_path / "test.db")
    item = Notice("G2B", "pending-1", "기존 공고")
    storage.save_notice(item, status="pending")
    storage.mark_all_pending_as_baseline()
    assert storage.pending_notices() == []


def test_recover_misclassified_baseline_after_latest_sent_notice(tmp_path):
    storage = Storage(tmp_path / "test.db")
    sent = Notice("G2B", "sent-1", "먼저 알린 공고")
    hidden = Notice("G2B", "hidden-1", "잘못 숨겨진 신규 공고")
    storage.save_notice(sent, status="sent")
    storage.save_notice(hidden, status="baseline")
    with storage._connect() as connection:
        connection.execute(
            "UPDATE notices SET first_seen_at = '2026-10-01 00:00:00' WHERE notice_id = 'sent-1'"
        )
        connection.execute(
            "UPDATE notices SET first_seen_at = '2026-10-02 00:00:00' WHERE notice_id = 'hidden-1'"
        )

    assert storage.recover_misclassified_baselines() == 1
    assert [notice.notice_id for notice in storage.pending_notices()] == ["hidden-1"]
    assert storage.recover_misclassified_baselines() == 0


def test_recovery_does_not_replay_a_first_install_baseline(tmp_path):
    storage = Storage(tmp_path / "test.db")
    storage.save_notice(Notice("G2B", "baseline-1", "설치 전 기존 공고"), status="baseline")

    assert storage.recover_misclassified_baselines() == 0
    assert storage.pending_notices() == []
