from training.adapter_pipeline.evaluation import select_stratified_rows


def test_select_stratified_rows_covers_labels_before_second_examples() -> None:
    rows = [
        {"sample_id": "a1", "source_label": "A"},
        {"sample_id": "a2", "source_label": "A"},
        {"sample_id": "b1", "source_label": "B"},
        {"sample_id": "c1", "source_label": "C"},
        {"sample_id": "b2", "source_label": "B"},
    ]

    selected = select_stratified_rows(rows, max_rows=4, label_order=["A", "B", "C"])

    assert [row["sample_id"] for row in selected] == ["a1", "b1", "c1", "a2"]


def test_select_stratified_rows_uses_target_label_and_preserves_unbounded_rows() -> None:
    rows = [
        {"sample_id": "a", "target": {"raw_label": "A"}},
        {"sample_id": "b", "target": {"raw_label": "B"}},
    ]

    assert select_stratified_rows(rows, max_rows=1, label_order=["B", "A"]) == [rows[1]]
    assert select_stratified_rows(rows, max_rows=-1, label_order=["A", "B"]) == rows
