from __future__ import annotations

import unittest
from unittest.mock import Mock

from app.cross_edge_correlator import correlate_cross_edge, find_cross_edge_groups


class CrossEdgeCorrelatorTests(unittest.TestCase):
    def _event(
        self,
        *,
        event_id: str,
        edge_id: str | None,
        dst_ip: str | None,
        case_id: str | None = None,
    ) -> dict:
        payload = {
            "event_id": event_id,
            "edge_id": edge_id,
            "event": {
                "flow_summary": {"dst_ip": dst_ip},
            },
        }
        if case_id is not None:
            payload["case_id"] = case_id
        return payload

    def test_single_edge_dst_ip_is_not_grouped(self):
        events = [
            self._event(event_id="event-a", edge_id="edge-a", dst_ip="1.1.1.1"),
            self._event(event_id="event-b", edge_id="edge-a", dst_ip="1.1.1.1"),
        ]

        self.assertEqual(find_cross_edge_groups(events), [])

    def test_two_edges_sharing_dst_ip_form_group(self):
        first = self._event(event_id="event-a", edge_id="edge-a", dst_ip="1.1.1.1")
        second = self._event(event_id="event-b", edge_id="edge-b", dst_ip="1.1.1.1")

        groups = find_cross_edge_groups([first, second])

        self.assertEqual(groups, [("1.1.1.1", [first, second])])

    def test_same_dst_ip_same_edge_only_does_not_form_group(self):
        events = [
            self._event(event_id="event-a", edge_id="edge-a", dst_ip="1.1.1.1"),
            self._event(event_id="event-b", edge_id="edge-a", dst_ip="1.1.1.1"),
            self._event(event_id="event-c", edge_id="edge-a", dst_ip="1.1.1.1"),
        ]

        self.assertEqual(find_cross_edge_groups(events), [])

    def test_malformed_events_and_blank_fields_are_ignored(self):
        valid_first = self._event(event_id="event-a", edge_id="edge-a", dst_ip="1.1.1.1")
        valid_second = self._event(event_id="event-b", edge_id="edge-b", dst_ip="1.1.1.1")
        events = [
            None,
            {},
            {"event": "bad"},
            {"edge_id": "edge-x", "event": {}},
            {"edge_id": "edge-x", "event": {"flow_summary": "bad"}},
            {"edge_id": "edge-x", "event": {"flow_summary": {}}},
            {"edge_id": "", "event": {"flow_summary": {"dst_ip": "1.1.1.1"}}},
            {"edge_id": " ", "event": {"flow_summary": {"dst_ip": "1.1.1.1"}}},
            {"edge_id": "edge-x", "event": {"flow_summary": {"dst_ip": ""}}},
            {"edge_id": "edge-x", "event": {"flow_summary": {"dst_ip": " "}}},
            valid_first,
            valid_second,
        ]

        self.assertEqual(find_cross_edge_groups(events), [("1.1.1.1", [valid_first, valid_second])])

    def test_different_dst_ips_stay_separate(self):
        events = [
            self._event(event_id="event-a", edge_id="edge-a", dst_ip="1.1.1.1"),
            self._event(event_id="event-b", edge_id="edge-b", dst_ip="2.2.2.2"),
            self._event(event_id="event-c", edge_id="edge-c", dst_ip="3.3.3.3"),
        ]

        self.assertEqual(find_cross_edge_groups(events), [])

    def test_correlate_merges_distinct_case_into_first_case_for_dst_ip(self):
        store = Mock()
        store.list_recent_events.return_value = [
            self._event(event_id="event-a", edge_id="edge-a", dst_ip="1.1.1.1", case_id="c1"),
            self._event(event_id="event-b", edge_id="edge-b", dst_ip="1.1.1.1", case_id="c2"),
        ]
        store.merge_case_into.return_value = 3

        result = correlate_cross_edge(store, hours=12)

        store.list_recent_events.assert_called_once_with(hours=12)
        store.merge_case_into.assert_called_once_with(source_case_id="c2", target_case_id="c1")
        self.assertEqual(result, {"merged_count": 3, "correlation_keys": ["1.1.1.1"]})

    def test_correlate_skips_duplicate_case_ids(self):
        store = Mock()
        store.list_recent_events.return_value = [
            self._event(event_id="event-a", edge_id="edge-a", dst_ip="1.1.1.1", case_id="c1"),
            self._event(event_id="event-b", edge_id="edge-b", dst_ip="1.1.1.1", case_id="c1"),
            self._event(event_id="event-c", edge_id="edge-c", dst_ip="1.1.1.1", case_id="c2"),
        ]
        store.merge_case_into.return_value = 2

        result = correlate_cross_edge(store)

        store.merge_case_into.assert_called_once_with(source_case_id="c2", target_case_id="c1")
        self.assertEqual(result, {"merged_count": 2, "correlation_keys": ["1.1.1.1"]})

    def test_correlate_continues_after_merge_error(self):
        store = Mock()
        store.list_recent_events.return_value = [
            self._event(event_id="event-a", edge_id="edge-a", dst_ip="1.1.1.1", case_id="c1"),
            self._event(event_id="event-b", edge_id="edge-b", dst_ip="1.1.1.1", case_id="c2"),
            self._event(event_id="event-c", edge_id="edge-c", dst_ip="2.2.2.2", case_id="c3"),
            self._event(event_id="event-d", edge_id="edge-d", dst_ip="2.2.2.2", case_id="c4"),
        ]
        store.merge_case_into.side_effect = [RuntimeError("boom"), 5]

        result = correlate_cross_edge(store)

        self.assertEqual(
            store.merge_case_into.call_args_list,
            [
                unittest.mock.call(source_case_id="c2", target_case_id="c1"),
                unittest.mock.call(source_case_id="c4", target_case_id="c3"),
            ],
        )
        self.assertEqual(result, {"merged_count": 5, "correlation_keys": ["1.1.1.1", "2.2.2.2"]})


if __name__ == "__main__":
    unittest.main()
