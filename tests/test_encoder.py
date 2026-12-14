"""
Unit test suite for `matcher/encoder.py`
"""

import itertools
import tracemalloc
import weakref
from collections import namedtuple
from collections.abc import Mapping

import pytest
import numpy as np

from matcher.encoder import Encoder, EncoderError
from conftest import assert_arrays

MockNote = namedtuple("Note", ["id", "forum"])
MockEdge = namedtuple("Edge", ["head", "tail", "weight", "label"])


@pytest.fixture
def encoder_context():
    """pytest fixture for Encoder testing"""

    def _encoder_context(n_reviewers=4, n_papers=3):
        num_reviewers = n_reviewers
        num_papers = n_papers

        papers = ["paper{}".format(i) for i in range(num_papers)]
        reviewers = ["reviewer{}".format(i) for i in range(num_reviewers)]

        matrix_shape = (num_papers, num_reviewers)

        return papers, reviewers, matrix_shape

    return _encoder_context


def test_encoder_basic(encoder_context):
    """Basic test of Encoder functionality, without constraints."""
    papers, reviewers, matrix_shape = encoder_context()

    scores_by_type = {
        "mock/-/score_edge": {
            "edges": [
                (forum, reviewer, 0.5)
                for forum, reviewer in itertools.product(papers, reviewers)
            ]
        },
        "mock/-/bid_edge": {
            "edges": [
                (forum, reviewer, 1)
                for forum, reviewer in itertools.product(papers, reviewers)
            ]
        },
    }

    weight_by_type = {"mock/-/bid_edge": 1, "mock/-/score_edge": 1}

    constraints = []

    encoder = Encoder(
        reviewers, papers, constraints, scores_by_type, weight_by_type
    )

    assert encoder.aggregate_score_matrix.shape == matrix_shape
    assert (encoder.aggregate_score_matrix == 1.5).all()

    mock_solution = np.asarray([[1, 0, 0, 0], [0, 1, 0, 1], [0, 0, 1, 0]])

    assignments_by_forum = encoder.decode_assignments(mock_solution)

    paper0_assigned = [
        entry["user"] for entry in assignments_by_forum["paper0"]
    ]
    paper1_assigned = [
        entry["user"] for entry in assignments_by_forum["paper1"]
    ]
    paper2_assigned = [
        entry["user"] for entry in assignments_by_forum["paper2"]
    ]

    assert len(paper0_assigned) == 1
    assert len(paper1_assigned) == 2
    assert len(paper2_assigned) == 1

    # only test that a reviewer is in the list of assigned, not the order.
    assert "reviewer0" in paper0_assigned
    assert "reviewer1" in paper1_assigned
    assert "reviewer2" in paper2_assigned
    assert "reviewer3" in paper1_assigned

    alternates_by_forum = encoder.decode_alternates(mock_solution, 3)

    paper0_alternates = [
        entry["user"] for entry in alternates_by_forum["paper0"]
    ]
    paper1_alternates = [
        entry["user"] for entry in alternates_by_forum["paper1"]
    ]
    paper2_alternates = [
        entry["user"] for entry in alternates_by_forum["paper2"]
    ]

    assert len(paper0_alternates) == 3
    assert len(paper1_alternates) == 2
    assert len(paper2_alternates) == 3

    # only test that the assigned reviewer is *not* in the list of alternates.
    assert "reviewer0" not in paper0_alternates
    assert "reviewer1" not in paper1_alternates
    assert "reviewer2" not in paper2_alternates
    assert "reviewer3" not in paper1_alternates


def test_encoder_no_scores(encoder_context):
    """Basic test of Encoder functionality, without scores."""
    papers, reviewers, _ = encoder_context()

    scores_by_type = {}

    weight_by_type = {}

    constraints = []

    encoder = Encoder(
        reviewers, papers, constraints, scores_by_type, weight_by_type
    )

    mock_solution = np.asarray([[1, 0, 0, 0], [0, 1, 0, 1], [0, 0, 1, 0]])

    assignments_by_forum = encoder.decode_assignments(mock_solution)

    paper0_assigned = [
        entry["user"] for entry in assignments_by_forum["paper0"]
    ]
    paper1_assigned = [
        entry["user"] for entry in assignments_by_forum["paper1"]
    ]
    paper2_assigned = [
        entry["user"] for entry in assignments_by_forum["paper2"]
    ]

    assert len(paper0_assigned) == 1
    assert len(paper1_assigned) == 2
    assert len(paper2_assigned) == 1

    # only test that a reviewer is in the list of assigned, not the order.
    assert "reviewer0" in paper0_assigned
    assert "reviewer1" in paper1_assigned
    assert "reviewer2" in paper2_assigned
    assert "reviewer3" in paper1_assigned

    alternates_by_forum = encoder.decode_alternates(mock_solution, 3)

    paper0_alternates = [
        entry["user"] for entry in alternates_by_forum["paper0"]
    ]
    paper1_alternates = [
        entry["user"] for entry in alternates_by_forum["paper1"]
    ]
    paper2_alternates = [
        entry["user"] for entry in alternates_by_forum["paper2"]
    ]

    assert len(paper0_alternates) == 3
    assert len(paper1_alternates) == 2
    assert len(paper2_alternates) == 3

    # only test that the assigned reviewer is *not* in the list of alternates.
    assert "reviewer0" not in paper0_alternates
    assert "reviewer1" not in paper1_alternates
    assert "reviewer2" not in paper2_alternates
    assert "reviewer3" not in paper1_alternates


def test_encoder_weighting(encoder_context):
    """Ensure that matrix weights are applied properly"""
    papers, reviewers, matrix_shape = encoder_context()

    scores_by_type = {
        "mock/-/score_edge": {
            "edges": [
                (forum, reviewer, 0.5)
                for forum, reviewer in itertools.product(papers, reviewers)
            ]
        },
        "mock/-/bid_edge": {
            "edges": [
                (forum, reviewer, 1)
                for forum, reviewer in itertools.product(papers, reviewers)
            ]
        },
        "mock/-/recommendation": {
            "edges": [
                (forum, reviewer, 5)
                for forum, reviewer in itertools.product(papers, reviewers)
            ]
        },
    }

    weight_by_type = {
        "mock/-/score_edge": -20,
        "mock/-/bid_edge": 1.5,
        "mock/-/recommendation": 0.5,
    }

    constraints = []

    encoder = Encoder(
        reviewers, papers, constraints, scores_by_type, weight_by_type
    )

    # all values in the aggregate score matrix should be:
    #   (0.5 * -20) + (1.0 * 1.5) + (5 * 0.5) = -6.0
    encoded_aggregate_matrix = encoder.aggregate_score_matrix
    correct_aggregate_matrix = np.full(matrix_shape, -6.0, dtype=float)
    assert encoded_aggregate_matrix.shape == correct_aggregate_matrix.shape
    assert (encoded_aggregate_matrix == correct_aggregate_matrix).all()


def test_encoder_constraints(encoder_context):
    """Ensure that constraints are being encoded properly"""
    papers, reviewers, matrix_shape = encoder_context()

    # computing constraints is completely separate from computing scores,
    # so we don't test them here.
    scores_by_type = {}
    weight_by_type = {}

    # label should have no bearing on the outcome
    # any positive weight should be encoded as 1
    # any negative weight should be encoded as -1
    # any zero weight should be encoded as 0
    constraints = [
        ("paper0", "reviewer0", 0),
        ("paper1", "reviewer0", 1),
        ("paper2", "reviewer0", -1),
        ("paper0", "reviewer1", 1),
    ]

    encoder = Encoder(
        reviewers, papers, constraints, scores_by_type, weight_by_type
    )

    correct_constraint_matrix = np.full(matrix_shape, 0, dtype=int)
    correct_constraint_matrix[0][0] = 0
    correct_constraint_matrix[1][0] = 1
    correct_constraint_matrix[2][0] = -1
    correct_constraint_matrix[0][1] = 1

    encoded_constraint_matrix = encoder.constraint_matrix
    assert encoded_constraint_matrix.shape == correct_constraint_matrix.shape
    assert (encoded_constraint_matrix == correct_constraint_matrix).all()


def test_encoder_average_weighting(encoder_context):
    reviewers = [1, 2, 3, 4]
    papers = [1, 2, 3]

    scores_by_type = {
        "TPMS": {
            "edges": [
                (1, 1, 0),
                (1, 2, 1),
                (1, 3, 1),
                (1, 4, 1),
                (2, 1, 0.7),
                (2, 2, 1),
                (2, 3, 0),
                (2, 4, 1),
                (3, 1, 0.6),
                (3, 2, 0),
                (3, 3, 1),
                (3, 4, 0.3),
            ]
        },
        "Affinity": {
            "edges": [
                (1, 1, 0),
                (1, 2, 1),
                (1, 3, 1),
                (1, 4, 1),
                (2, 1, 0),
                (2, 2, 1),
                (2, 3, 1),
                (2, 4, 1),
                (3, 1, 0),
                (3, 2, 1),
                (3, 3, 0.5),
                (3, 4, 0.8),
            ]
        },
        "Bid": {
            "edges": [
                (1, 1, 0),
                (1, 2, 1),
                (1, 3, 1),
                (1, 4, 1),
                (2, 1, 0),
                (2, 2, -1),
                (2, 3, 1),
                (2, 4, -0.5),
                (3, 1, 0),
                (3, 2, 1),
                (3, 3, 0.5),
                (3, 4, 0.75),
            ]
        },
    }

    weight_by_type = {"TPMS": 0.8, "Affinity": 0.2, "Bid": 1}

    constraints = []

    encoder = Encoder(
        reviewers,
        papers,
        constraints,
        scores_by_type,
        weight_by_type,
        ["TPMS", "Affinity"],
    )

    encoded_aggregate_matrix = encoder.aggregate_score_matrix
    print(encoded_aggregate_matrix)
    expected_matrix = [[0, 2, 2, 2], [0.7, 0, 2, 0.5], [0.6, 2, 1.4, 1.15]]
    print("expected", expected_matrix)

    for a in range(0, 3):
        assert_arrays(encoded_aggregate_matrix[a], expected_matrix[a])


def test_encoder_score_use_correct_default(encoder_context):
    reviewers = [1, 2]
    papers = [1, 2, 3]

    scores_by_type = {
        "Bid": {
            "default": 0.25,
            "edges": [(1, 1, 0.7), (2, 2, 0.5), (3, 2, 0.1)],
        }
    }

    weight_by_type = {"Bid": 1}

    constraints = []

    encoder = Encoder(
        reviewers,
        papers,
        constraints,
        scores_by_type,
        weight_by_type,
        ["Affinity"],
    )

    encoded_aggregate_matrix = encoder.aggregate_score_matrix

    # Following expected matrix assumes a default of 0.25 for bid scores
    expected_matrix = [[0.7, 0.25], [0.25, 0.5], [0.25, 0.1]]

    for a in range(0, 3):
        assert_arrays(encoded_aggregate_matrix[a], expected_matrix[a])


def test_encoder_probability_limits(encoder_context):
    """Test of Encoder with probabililty limits"""
    papers, reviewers, matrix_shape = encoder_context()

    scores_by_type = {
        "mock/-/score_edge": {
            "edges": [
                (forum, reviewer, 0.5)
                for forum, reviewer in itertools.product(papers, reviewers)
            ]
        }
    }

    weight_by_type = {"mock/-/score_edge": 1}

    constraints = []

    # by default all limits should be 1
    encoder = Encoder(
        reviewers, papers, constraints, scores_by_type, weight_by_type
    )

    desired_limits = np.ones(matrix_shape)
    assert np.all(encoder.prob_limit_matrix == desired_limits)

    # test a list with all paper-reviewer pairs
    prob_limits = [
        (forum, reviewer, 0.6)
        for forum, reviewer in itertools.product(papers, reviewers)
    ]
    encoder = Encoder(
        reviewers,
        papers,
        constraints,
        scores_by_type,
        weight_by_type,
        probability_limits=prob_limits,
    )
    desired_limits = np.full(matrix_shape, 0.6)
    assert np.all(encoder.prob_limit_matrix == desired_limits)

    # test a list with only some paper-reviewer pairs
    prob_limits = [(papers[i], reviewers[i], 0.6) for i in range(2)]
    encoder = Encoder(
        reviewers,
        papers,
        constraints,
        scores_by_type,
        weight_by_type,
        probability_limits=prob_limits,
    )
    desired_limits = np.ones(matrix_shape)
    desired_limits[0, 0] = 0.6
    desired_limits[1, 1] = 0.6
    assert np.all(encoder.prob_limit_matrix == desired_limits)

    # test a single float limit
    prob_limits = 0.9
    encoder = Encoder(
        reviewers,
        papers,
        constraints,
        scores_by_type,
        weight_by_type,
        probability_limits=prob_limits,
    )
    desired_limits = np.full(matrix_shape, 0.9)
    assert np.all(encoder.prob_limit_matrix == desired_limits)


def test_specific_alternates(encoder_context):
    """Test the decode_selected_alternates function"""
    papers, reviewers, matrix_shape = encoder_context()

    scores_by_type = {
        "mock/-/score_edge": {
            "edges": [
                (forum, reviewer, 0.5)
                for forum, reviewer in itertools.product(papers, reviewers)
            ]
        }
    }

    weight_by_type = {"mock/-/score_edge": 1}

    constraints = []

    encoder = Encoder(
        reviewers, papers, constraints, scores_by_type, weight_by_type
    )

    alternates_by_index = {0: [0, 1], 1: [1, 3, 0], 2: [2]}

    alternates_by_forum = {
        "paper{}".format(i): [
            {"aggregate_score": 0.5, "user": "reviewer{}".format(j)}
            for j in alternates_by_index[i]
        ]
        for i in range(len(papers))
    }

    alternates = encoder.decode_selected_alternates(alternates_by_index)

    assert alternates == alternates_by_forum


def test_encoder_no_reviewers(encoder_context):
    papers, reviewers, matrix_shape = encoder_context(n_reviewers=0)

    scores_by_type = {
        "mock/-/score_edge": {
            "edges": [
                (forum, reviewer, 0.5)
                for forum, reviewer in itertools.product(papers, reviewers)
            ]
        }
    }

    weight_by_type = {"mock/-/score_edge": 1}

    constraints = []

    with pytest.raises(EncoderError) as exc:
        encoder = Encoder(
            reviewers, papers, constraints, scores_by_type, weight_by_type
        )

    assert "Reviewers List can not be empty." == str(exc.value)


def test_encoder_no_papers(encoder_context):
    papers, reviewers, matrix_shape = encoder_context(n_papers=0)

    scores_by_type = {
        "mock/-/score_edge": {
            "edges": [
                (forum, reviewer, 0.5)
                for forum, reviewer in itertools.product(papers, reviewers)
            ]
        }
    }

    weight_by_type = {"mock/-/score_edge": 1}

    constraints = []

    with pytest.raises(EncoderError) as exc:
        encoder = Encoder(
            reviewers, papers, constraints, scores_by_type, weight_by_type
        )

    assert "Papers List can not be empty." == str(exc.value)


def test_encoder_accepts_matrices_without_changing_them(encoder_context):
    papers, reviewers, matrix_shape = encoder_context()
    scores = np.arange(12, dtype=float).reshape(matrix_shape)
    expected_constraints = [[0, 0, 0, 0], [0, 0, -1, 0], [0, 0, 0, 1]]
    constraints = np.array(expected_constraints, dtype=np.int8)

    encoder = Encoder(
        reviewers, papers, constraints, {"affinity": scores}, {"affinity": 2}
    )

    expected = np.arange(12).reshape(matrix_shape)
    assert (encoder.aggregate_score_matrix == expected * 2).all()
    assert encoder.constraint_matrix.tolist() == expected_constraints
    assert constraints.tolist() == expected_constraints
    assert (scores == expected).all()


def test_encoder_normalization_counts_negative_scores():
    encoder = Encoder(
        ["r0"],
        ["p0"],
        [],
        {"bid": np.array([[-1.0]]), "affinity": np.array([[1.0]])},
        {"bid": 0.8, "affinity": 0.2},
        ["bid", "affinity"],
    )

    assert encoder.aggregate_score_matrix[0, 0] == pytest.approx(-0.6)


@pytest.mark.parametrize("normalization_types", [[], ["a", "b", "c"]])
def test_encoder_frees_each_score_matrix_before_loading_the_next(
    encoder_context, normalization_types
):
    papers, reviewers, matrix_shape = encoder_context()

    class TrackedScores(Mapping):
        loaded = []
        alive_at_load = []

        def __iter__(self):
            return iter("abc")

        def __len__(self):
            return 3

        def __getitem__(self, score_type):
            self.alive_at_load.append(
                sum(matrix() is not None for matrix in self.loaded)
            )
            matrix = np.ones(matrix_shape)
            self.loaded.append(weakref.ref(matrix))
            return matrix

    scores = TrackedScores()
    encoder = Encoder(
        reviewers,
        papers,
        [],
        scores,
        {"a": 1, "b": 1, "c": 1},
        normalization_types,
    )

    assert scores.alive_at_load == [0, 0, 0]
    assert all(matrix() is None for matrix in scores.loaded)
    expected = 1 if normalization_types else 3
    assert (encoder.aggregate_score_matrix == expected).all()


@pytest.mark.parametrize(
    "normalization_types, peak_limit", [([], 1.5), (["a", "b", "c"], 3.5)]
)
def test_encoder_keeps_one_score_matrix_and_small_constraints(
    normalization_types, peak_limit
):
    papers = list(range(300))
    reviewers = list(range(400))
    score_matrix_size = len(papers) * len(reviewers) * 8
    scores_by_type = {
        name: np.ones((len(papers), len(reviewers))) for name in "abc"
    }

    tracemalloc.start()
    try:
        encoder = Encoder(
            reviewers,
            papers,
            [],
            scores_by_type,
            {"a": 1, "b": 1, "c": 1},
            normalization_types,
            probability_limits=0.5,
        )
        retained, peak = tracemalloc.get_traced_memory()
    finally:
        tracemalloc.stop()

    assert encoder.prob_limit_matrix.shape == (300, 400)
    assert (encoder.prob_limit_matrix == 0.5).all()
    assert retained < 1.3 * score_matrix_size
    assert peak < peak_limit * score_matrix_size


def test_encoder_cost_matrix_is_scaled_negative_score():
    encoder = Encoder(
        ["r0", "r1"],
        ["p0"],
        [],
        {"affinity": {"edges": [("p0", "r0", 0.25)]}},
        {"affinity": 1},
    )

    assert encoder.cost_matrix.tolist() == [[-25, 0]]
    assert encoder.cost_matrix is encoder.cost_matrix


@pytest.mark.parametrize(
    "value, encoded", [(-128, -128), (127, 127), (1.0, 1), ("-1", -1)]
)
def test_encoder_constraint_values(value, encoded):
    encoder = Encoder(["r0"], ["p0"], [("p0", "r0", value)], {}, {})

    assert encoder.constraint_matrix.tolist() == [[encoded]]


@pytest.mark.parametrize(
    "value",
    [-129, 128, 300.0, 10**400, 0.9, -0.5, float("nan"), None, "", "high"],
    ids=lambda value: repr(value)[:8],
)
def test_encoder_rejects_unsupported_constraints(value):
    with pytest.raises(
        EncoderError, match="must be a whole number between -128 and 127"
    ):
        Encoder(["r0"], ["p0"], [("p0", "r0", value)], {}, {})


@pytest.mark.parametrize("shape", [(1, 3), (2, 1), (3, 2)])
def test_encoder_rejects_matrices_of_another_shape(shape):
    reviewers, papers = ["r0", "r1", "r2"], ["p0", "p1"]

    with pytest.raises(EncoderError, match="papers x reviewers"):
        Encoder(reviewers, papers, [], {"a": np.ones(shape)}, {"a": 1})
    with pytest.raises(EncoderError, match="papers x reviewers"):
        Encoder(reviewers, papers, np.zeros(shape, dtype=np.int8), {}, {})


def test_encoder_rejects_constraint_matrices_of_another_type():
    with pytest.raises(EncoderError, match="int8"):
        Encoder(["r0"], ["p0"], np.array([[0.9]]), {}, {})


def test_encoder_weights_integer_score_matrices_without_overflow():
    scores = np.array([[100, 1]], dtype=np.int8)

    encoder = Encoder(["r0", "r1"], ["p0"], [], {"a": scores}, {"a": 2})

    assert encoder.aggregate_score_matrix.tolist() == [[200, 2]]
