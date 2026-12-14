"""
Responsible for:
1) encoding OpenReview objects into a compatible format for the matcher.
2) decoding the result of the matcher and translating into OpenReview objects.
"""

from collections import defaultdict
from functools import cached_property
import logging

import numpy as np

CONSTRAINT_DTYPE = np.int8
MIN_CONSTRAINT = int(np.iinfo(CONSTRAINT_DTYPE).min)
MAX_CONSTRAINT = int(np.iinfo(CONSTRAINT_DTYPE).max)


def _score_to_cost(score, scaling_factor=100):
    """
    Simple helper function for converting a score into a cost.

    Scaling factor is arbitrary and usually shouldn't be changed.
    """
    return score * -scaling_factor


class EncoderError(Exception):
    """Exception wrapper class for errors related to Encoder"""

    pass


def encode_constraint(value):
    """Convert a constraint to an integer that fits the constraint matrix."""
    try:
        constraint = float(value)
    except (TypeError, ValueError, OverflowError):
        constraint = float("nan")
    if (
        not constraint.is_integer()
        or not MIN_CONSTRAINT <= constraint <= MAX_CONSTRAINT
    ):
        raise EncoderError(
            "Constraint {} must be a whole number between {} and {}".format(
                value, MIN_CONSTRAINT, MAX_CONSTRAINT
            )
        )
    return int(constraint)


class Encoder:
    """
     Responsible for keeping track of paper and reviewer indexes.

     Arguments:
     - `reviewers`:
         a list of IDs, each representing a reviewer.

     - `papers`:
         a list of IDs, each representing a paper.

     - `constraints`:
         a list of triples, formatted as follows:
         (<str paper_ID>, <str reviewer_ID>, <int [-1, 0, or 1]>)
         OR a (papers, reviewers) int8 matrix of those values.

     - `scores_by_type`:
         a mapping, keyed on string IDs representing score 'types',
         where each value is a (papers, reviewers) matrix of scores
         OR a dict with an optional "default" score and a list of "edges",
         which are triples formatted as follows:
         (<str paper_ID>, <str reviewer_ID>, <float score>)
         Matrix rows and columns follow the order of `papers` and `reviewers`.
         Each value is read once and released before the next one is read,
         so a mapping that loads its matrices on access keeps one in memory.

    - `weight_by_type`:
         a dict, keyed on string IDs that match those in `scores_by_type`,
         where each value is a float, indicating the relative weight of the corresponding
         score type.

     - `normalization_types`:
         an array of score types where we need to apply normalization.

     - `probability_limits`:
         a list of triples, formatted as follows:
         (<str paper_ID>, <str reviewer_ID>, <float limit>)
         OR a float, indicating the probability limit for all reviewer-paper pairs

     - `perturbation`:
         a float, the perturbation factor for the Perturbed Maximization Solver.

     - `bad_match_thresholds`:
         a list of floats, representing the thresholds in affinity score for 
         categorizing a paper-reviewer match, used by the Perturbed Maximization Solver.
    """

    def __init__(
        self,
        reviewers,
        papers,
        constraints,
        scores_by_type,
        weight_by_type,
        normalization_types=[],
        probability_limits=[],
        attribute_constraints=None,
        perturbation=0.0,
        bad_match_thresholds=[],
        logger=logging.getLogger(__name__),
    ):
        self.logger = logger

        if len(reviewers) == 0:
            raise EncoderError("Reviewers List can not be empty.")

        if len(papers) == 0:
            raise EncoderError("Papers List can not be empty.")

        self.reviewers = reviewers
        self.papers = papers

        self.index_by_user = {r: i for i, r in enumerate(self.reviewers)}
        self.user_by_index = {v: k for k, v in self.index_by_user.items()}
        self.index_by_forum = {n: i for i, n in enumerate(self.papers)}

        self.logger.debug("Init encoding")
        self.logger.info("Use normalization={}".format(normalization_types))

        self.matrix_shape = (len(self.papers), len(self.reviewers))

        self.logger.debug("Init conflicts")
        self.constraint_matrix = self._encode_constraints(constraints)
        self.prob_limit_matrix = self._encode_probability_limits(
            probability_limits
        )

        self.perturbation = perturbation
        self.bad_match_thresholds = [
            _score_to_cost(threshold) for threshold in bad_match_thresholds
        ]

        # Parse attribute constraints -> reviewers to indices
        self.logger.debug("Init attribute constraints")
        constraints_list = None
        if attribute_constraints:
            self.logger.debug("Attribute constraints detected")
            constraints_list = []
            for name, constraint_dict in attribute_constraints.items():
                try:
                    members = []
                    for member in constraint_dict['members']:
                        if member not in self.index_by_user:
                            print(f"Member {member} is not in the reviewers")
                        else:
                            members.append(self.index_by_user[member])                
                except Exception as e:
                    raise EncoderError(f"Not all {name} members are in the reviewers")
                constraints_list.append({
                    'name': name,
                    'comparator': constraint_dict['comparator'],
                    'bound': constraint_dict['bound'],
                    'members': members
                })
        self.attribute_constraints = constraints_list

        self.logger.debug("Init score matrices")
        self.aggregate_score_matrix = self._aggregate_scores(
            scores_by_type, weight_by_type, normalization_types
        )

    @cached_property
    def cost_matrix(self):
        return _score_to_cost(self.aggregate_score_matrix)

    def _aggregate_scores(
        self, scores_by_type, weight_by_type, normalization_types
    ):
        """
        Return the weighted sum of all the scores. Score types in
        `normalization_types` contribute their weighted average over the types
        with a non-zero score instead.
        """
        normalized_types = [
            score_type
            for score_type in scores_by_type
            if score_type in normalization_types
        ]
        total = np.zeros(self.matrix_shape)

        for score_type in scores_by_type:
            if score_type not in normalized_types:
                self._add_weighted(
                    total,
                    scores_by_type[score_type],
                    weight_by_type[score_type],
                )

        if normalized_types:
            normalized_total = np.zeros(self.matrix_shape)
            normalized_weights = np.zeros(self.matrix_shape)
            for score_type in normalized_types:
                self._add_weighted(
                    normalized_total,
                    scores_by_type[score_type],
                    weight_by_type[score_type],
                    normalized_weights,
                )
            for row, row_total, row_weights in zip(
                total, normalized_total, normalized_weights
            ):
                normalizer = np.divide(
                    1,
                    row_weights,
                    out=np.zeros_like(row_weights),
                    where=row_weights != 0,
                )
                row += normalizer * row_total

        return total

    def _add_weighted(self, total, scores, weight, weights=None):
        """
        Add the weighted scores to `total` and, where a score is not zero, its
        weight to `weights`. Goes row by row because a weighted copy of the
        whole matrix would take as much memory as the matrix itself.
        """
        matrix = self._encode_scores(scores)
        for index, row in enumerate(matrix):
            total[index] += row * weight
            if weights is not None:
                weights[index] += (row != 0) * weight

    def _check_shape(self, matrix):
        if matrix.shape != self.matrix_shape:
            raise EncoderError(
                "Matrix of shape {} must be papers x reviewers: {}".format(
                    matrix.shape, self.matrix_shape
                )
            )

    def _encode_scores(self, scores):
        """return a matrix containing unweighted scores."""
        if isinstance(scores, np.ndarray):
            self._check_shape(scores)
            return np.asarray(scores, dtype=float)

        default = scores.get("default", 0)
        edges = scores.get("edges", [])
        score_matrix = np.full(self.matrix_shape, default, dtype=float)

        for forum, user, score in edges:
            coordinates = (
                self.index_by_forum[forum],
                self.index_by_user[user],
            )
            score_matrix[coordinates] = score

        return score_matrix

    def _encode_constraints(self, constraints):
        """
        return a matrix containing constraint values. label should have no bearing on the outcome.
        """
        if isinstance(constraints, np.ndarray):
            self._check_shape(constraints)
            if constraints.dtype != CONSTRAINT_DTYPE:
                raise EncoderError(
                    "Constraint matrix must be {}, not {}".format(
                        np.dtype(CONSTRAINT_DTYPE), constraints.dtype
                    )
                )
            return constraints

        constraint_matrix = np.zeros(self.matrix_shape, dtype=CONSTRAINT_DTYPE)
        for forum, user, constraint in constraints:
            coordinates = (
                self.index_by_forum[forum],
                self.index_by_user[user],
            )
            constraint_matrix[coordinates] = encode_constraint(constraint)

        return constraint_matrix

    def _encode_probability_limits(self, probability_limits):
        """
        return a matrix containing probability limits, which is a read-only
        view of a single value when all the pairs have the same limit
        """
        if isinstance(probability_limits, float):
            prob_limit_matrix = np.broadcast_to(
                probability_limits, self.matrix_shape
            )
        else:  # list of tuples
            prob_limit_matrix = np.full(
                self.matrix_shape, 1, dtype=float
            )  # default to no limit
            for forum, user, limit in probability_limits:
                coordinates = (
                    self.index_by_forum[forum],
                    self.index_by_user[user],
                )
                prob_limit_matrix[coordinates] = limit
        return prob_limit_matrix

    def decode_assignments(self, flow_matrix):
        """
        Return a dictionary, keyed on forum IDs, with lists containing dicts
        representing assigned users.
        """
        assignments_by_forum = defaultdict(list)

        for paper_index, paper_flows in enumerate(flow_matrix):
            paper_id = self.papers[paper_index]
            for reviewer_index, flow in enumerate(paper_flows):
                reviewer = self.reviewers[reviewer_index]

                if flow:
                    coordinates = (paper_index, reviewer_index)
                    paper_user_entry = {
                        "aggregate_score": self.aggregate_score_matrix[
                            coordinates
                        ],
                        "user": reviewer,
                    }
                    assignments_by_forum[paper_id].append(paper_user_entry)

        return dict(assignments_by_forum)

    def decode_alternates(self, flow_matrix, num_alternates):
        """
        Return a dictionary, keyed on forum IDs, with lists containing dicts
        representing alternate suggested users.

        """
        alternates_by_forum = {}

        for paper_index, paper_flows in enumerate(flow_matrix):
            paper_id = self.papers[paper_index]
            unassigned = []
            for reviewer_index, flow in enumerate(paper_flows):
                reviewer = self.reviewers[reviewer_index]

                # alternates must not be assigned
                if not flow:
                    coordinates = (paper_index, reviewer_index)
                    paper_user_entry = {
                        "aggregate_score": self.aggregate_score_matrix[
                            coordinates
                        ],
                        "user": reviewer,
                    }
                    unassigned.append(paper_user_entry)

            unassigned.sort(
                key=lambda entry: entry["aggregate_score"], reverse=True
            )

            alternates_by_forum[paper_id] = unassigned[:num_alternates]

        return alternates_by_forum

    def decode_selected_alternates(self, alternates_by_index):
        """
        Convert a dictionary of
            paper_index -> [list of reviewer_index]
        into a dictionary of alternates keyed on IDs. Used by RandomizedSolver
        to carefully choose alternates.
        """
        alternates_by_forum = {}
        for paper_index, reviewer_indices in alternates_by_index.items():
            paper_id = self.papers[paper_index]
            reviewer_list = []
            for reviewer_index in reviewer_indices:
                reviewer_id = self.reviewers[reviewer_index]
                entry = {
                    "aggregate_score": self.aggregate_score_matrix[
                        (paper_index, reviewer_index)
                    ],
                    "user": reviewer_id,
                }
                reviewer_list.append(entry)
            alternates_by_forum[paper_id] = reviewer_list
        return alternates_by_forum
