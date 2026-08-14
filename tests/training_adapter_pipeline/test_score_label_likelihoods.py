from training.adapter_pipeline.scripts.score_label_likelihoods import rank_scores


def test_rank_scores_returns_largest_score_and_margin() -> None:
    label, margin = rank_scores(["A", "B", "C"], [-3.0, -1.0, -2.5])

    assert label == "B"
    assert margin == 1.5
