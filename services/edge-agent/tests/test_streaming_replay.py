from app.streaming_replay import StreamingReplayDriver


def test_replay_driver_yields_small_batches_and_progress_cursor():
    packets = [
        {"timestamp": 0.0, "five_tuple": ("a", 1, "b", 2, "TCP")},
        {"timestamp": 0.1, "five_tuple": ("a", 1, "b", 2, "TCP")},
        {"timestamp": 0.2, "five_tuple": ("c", 3, "d", 4, "TCP")},
    ]

    driver = StreamingReplayDriver(batch_size=2)
    batches = list(driver.iter_batches(packets))

    assert len(batches) == 2
    assert batches[0].cursor.packets_ingested == 2
    assert batches[1].cursor.packets_ingested == 3
