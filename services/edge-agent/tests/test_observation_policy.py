from app.deep_analysis_scheduler import DeepAnalysisScheduler, ScheduledWindow
from app.observation_policy import ObservationPolicy
from app.windowing import PacketEnvelope, SuspiciousWindowManager


FLOW_KEY = ("10.0.0.5", 50123, "8.8.8.8", 443, "TCP")
OTHER_FLOW_KEY = ("10.0.0.9", 50124, "8.8.4.4", 443, "TCP")


def test_increase_observation_expands_sampling_and_window_for_matching_entity():
    now = 100.0
    policy = ObservationPolicy(time_source=lambda: now)

    response = policy.apply_action(
        {
            "action_type": "increase_observation",
            "case_id": "case-001",
            "event_id": "event-001",
            "entity": {"ip": "10.0.0.5"},
            "tracking_ttl_seconds": 60,
        }
    )

    assert response["status"] == "accepted"
    assert response["action_type"] == "increase_observation"
    assert response["expires_at"] == 160.0
    assert policy.effective_flow_limits(FLOW_KEY, max_packet_count=10, max_time_window=60) == {
        "max_packet_count": 20,
        "max_time_window": 120,
    }
    assert policy.effective_window_limits(FLOW_KEY, packet_limit=32, time_limit_seconds=2, idle_timeout_seconds=1) == {
        "packet_limit": 64,
        "time_limit_seconds": 4.0,
        "idle_timeout_seconds": 2.0,
    }
    assert policy.effective_flow_limits(OTHER_FLOW_KEY, max_packet_count=10, max_time_window=60) == {
        "max_packet_count": 10,
        "max_time_window": 60,
    }


def test_track_entity_raises_priority_and_expires():
    now = 200.0
    policy = ObservationPolicy(time_source=lambda: now)

    policy.apply_action(
        {
            "action_type": "track_entity",
            "case_id": "case-001",
            "event_id": "event-001",
            "entity": "10.0.0.5",
            "tracking_ttl_seconds": 5,
        }
    )

    assert policy.should_track_flow(FLOW_KEY)
    assert policy.effective_scheduler_limits(FLOW_KEY, max_inflight=2, promotion_confidence=0.85) == {
        "max_inflight": 3,
        "promotion_confidence": 0.5,
    }

    now = 206.0

    assert not policy.should_track_flow(FLOW_KEY)
    assert policy.effective_scheduler_limits(FLOW_KEY, max_inflight=2, promotion_confidence=0.85) == {
        "max_inflight": 2,
        "promotion_confidence": 0.85,
    }


def test_window_manager_uses_policy_window_limits_for_tracked_flow():
    policy = ObservationPolicy()
    policy.apply_action(
        {
            "action_type": "increase_observation",
            "case_id": "case-001",
            "event_id": "event-001",
            "entity": {"ip": "10.0.0.5"},
        }
    )
    manager = SuspiciousWindowManager(
        packet_limit=4,
        time_limit_seconds=2,
        idle_timeout_seconds=1,
        observation_policy=policy,
    )

    closed = []
    for idx in range(4):
        closed.extend(
            manager.ingest(
                flow_key=FLOW_KEY,
                packet=PacketEnvelope(timestamp=idx * 0.1, tcp_flags=set(), payload_preview=f"pkt-{idx}"),
            )
        )

    assert closed == []
    assert manager.active_window_count(FLOW_KEY) == 1


def test_scheduler_promotes_low_confidence_tracked_flow():
    policy = ObservationPolicy()
    policy.apply_action(
        {
            "action_type": "track_entity",
            "case_id": "case-001",
            "event_id": "event-001",
            "entity": "10.0.0.5",
        }
    )
    scheduler = DeepAnalysisScheduler(max_inflight=1, promotion_confidence=0.85, observation_policy=policy)

    scheduler.enqueue(ScheduledWindow(window_id="tracked", flow_key=FLOW_KEY, svm_confidence=0.55))
    scheduler.enqueue(ScheduledWindow(window_id="other", flow_key=OTHER_FLOW_KEY, svm_confidence=0.55))

    assert scheduler.queued_count == 1
    assert scheduler.pending_promotion_count == 1
    assert scheduler.start_available()[0].window_id == "tracked"
