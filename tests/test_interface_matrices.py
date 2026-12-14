"""
Tests how the OpenReview interface loads scores and conflicts into matrices.
"""

import logging
import tracemalloc

import numpy as np
import pytest

from fake_client import AFFINITY, BID, CONFLICT, edge, make_interface
from matcher.core import SOLVER_MAP
from matcher.encoder import Encoder, EncoderError


def test_scores_are_loaded_into_a_matrix_with_the_default():
    interface = make_interface(
        {
            (AFFINITY, "paper0"): [
                edge("paper0", "~Reviewer2", weight=0.5),
                edge("paper0", "~NotInGroup1", weight=0.9),
                edge("paper0", "~NotInGroup2", weight="invalid"),
                {"head": "paper0", "weight": 0.9},
            ],
            (AFFINITY, "paper1"): [],
        },
        {AFFINITY: {"weight": 1, "default": 0.1}},
        papers=3,
    )

    assert list(interface.scores_by_type) == [AFFINITY]
    assert interface.scores_by_type[AFFINITY].tolist() == [
        [0.1, 0.1, 0.5],
        [0.1, 0.1, 0.1],
        [0.1, 0.1, 0.1],
    ]


def test_labels_are_translated_to_scores():
    interface = make_interface(
        {(BID, "paper1"): [edge("paper1", "~Reviewer0", label="High")]},
        {BID: {"weight": 1, "translate_map": {"High": 1, "Low": -1}}},
    )

    assert interface.scores_by_type[BID].tolist() == [[0, 0, 0], [1, 0, 0]]


@pytest.mark.parametrize("values", [{"label": "Maybe"}, {}])
def test_unknown_or_missing_label_is_reported(values):
    interface = make_interface(
        {(BID, "paper1"): [edge("paper1", "~Reviewer0", **values)]},
        {BID: {"weight": 1, "translate_map": {"High": 1}}},
    )

    with pytest.raises(EncoderError, match="Cannot translate label"):
        interface.scores_by_type[BID]


@pytest.mark.parametrize("values", [{"weight": "high"}, {}])
def test_missing_or_non_numeric_weight_is_reported(values):
    interface = make_interface(
        {(AFFINITY, "paper0"): [edge("paper0", "~Reviewer0", **values)]}
    )

    with pytest.raises(EncoderError, match="neither float nor int"):
        interface.scores_by_type[AFFINITY]


def test_conflicts_are_loaded_into_a_one_byte_matrix():
    interface = make_interface(
        {
            (CONFLICT, "paper0"): [edge("paper0", "~Reviewer1", weight=-1)],
            (CONFLICT, "paper1"): [edge("paper1", "~Reviewer2", weight=1)],
        }
    )

    assert interface.constraints.dtype == np.int8
    assert interface.constraints.tolist() == [[0, -1, 0], [0, 0, 1]]


@pytest.mark.parametrize(
    "values", [{"weight": 300}, {"weight": -0.5}, {"weight": "high"}, {}]
)
def test_unsupported_conflict_is_reported(values):
    interface = make_interface(
        {(CONFLICT, "paper0"): [edge("paper0", "~Reviewer1", **values)]}
    )

    with pytest.raises(EncoderError, match="must be a whole number"):
        interface.constraints


def test_scores_are_requested_every_time_a_type_is_read():
    interface = make_interface(
        {}, {AFFINITY: {"weight": 1}, BID: {"weight": 1}}
    )

    scores = interface.scores_by_type
    assert BID in scores
    assert interface.client.requested_invitations == []

    scores[BID]
    assert interface.client.requested_invitations == [BID] * 2

    scores[BID]
    assert interface.client.requested_invitations == [BID] * 4


def test_loading_does_not_hold_the_raw_scores():
    papers, reviewers = 400, 500

    def edges(invitation, head):
        return [
            edge(head, "~Reviewer{}".format(i), weight=i / 7)
            for i in range(reviewers)
        ]

    interface = make_interface(edges, papers=papers, reviewers=reviewers)
    interface.papers, interface.reviewers

    tracemalloc.start()
    try:
        matrix = interface.scores_by_type[AFFINITY]
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    raw_scores_size = papers * reviewers * 200
    assert retained < 2 * matrix.nbytes
    assert peak < raw_scores_size / 2


def test_loading_stops_at_the_first_invalid_score():
    """
    Each error keeps the edges of its paper in memory until all the requests
    finish, so an error in every paper would hold the whole invitation.
    """
    papers = 200
    interface = make_interface(
        lambda invitation, head: [edge(head, "~Reviewer0", weight="high")],
        papers=papers,
    )

    with pytest.raises(EncoderError, match="neither float nor int"):
        interface.scores_by_type[AFFINITY]

    assert len(interface.client.requested_invitations) < papers / 2


def test_loading_stops_when_a_request_fails():
    papers = 200

    def edges(invitation, head):
        raise ConnectionError("no response")

    interface = make_interface(edges, papers=papers)

    with pytest.raises(ConnectionError, match="no response"):
        interface.scores_by_type[AFFINITY]

    assert len(interface.client.requested_invitations) < papers / 2


def test_memory_is_logged_after_each_load(caplog):
    interface = make_interface({})

    with caplog.at_level(logging.INFO):
        interface.scores_by_type[AFFINITY]

    assert "Memory after loading {}".format(AFFINITY) in caplog.text


@pytest.mark.parametrize("solver", SOLVER_MAP)
def test_solvers_do_not_assign_conflicts(solver):
    """The best reviewer of each paper has a conflict with it."""
    papers, reviewers = 3, 4

    def edges(invitation, paper):
        best = int(paper[-1])
        if invitation == CONFLICT:
            return [edge(paper, "~Reviewer{}".format(best), weight=-1)]
        return [
            edge(
                paper,
                "~Reviewer{}".format(reviewer),
                weight=1 if reviewer == best else 0.2 + reviewer / 10,
            )
            for reviewer in range(reviewers)
        ]

    interface = make_interface(edges, papers=papers, reviewers=reviewers)
    encoder = Encoder(
        interface.reviewers,
        interface.papers,
        interface.constraints,
        interface.scores_by_type,
        interface.weight_by_type,
        probability_limits=interface.probability_limits,
    )
    solver = SOLVER_MAP[solver](
        [0] * reviewers, [2] * reviewers, [1] * papers, encoder
    )

    solution = np.asarray(solver.solve())

    assert solver.solved
    assert solution.sum(axis=1).tolist() == [1] * papers
    assert [solution[i, i] for i in range(papers)] == [0] * papers
