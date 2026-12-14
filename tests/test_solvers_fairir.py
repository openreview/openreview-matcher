from collections import namedtuple
from unittest.mock import Mock
import pytest
from matcher.core import SolverException
import numpy as np
from matcher.solvers import FairIR
from conftest import assert_arrays

encoder = namedtuple('Encoder', ['aggregate_score_matrix', 'constraint_matrix', 'attribute_constraints'])

def check_solution(solver, expected_cost):
    assert solver.optimal_cost == solver.cost, "Minimum cost solution is not the sum of the flows * unit cost in result matrix"
    assert solver.cost == expected_cost,  "Lowest cost solution should have cost = {}".format(expected_cost)

def test_solvers_fairir_random():
    '''When costs are all zero, compute random assignments'''
    aggregate_score_matrix_A = np.transpose(np.array([
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0]
    ]))
    constraint_matrix = np.zeros(np.shape(aggregate_score_matrix_A))
    solver_A = FairIR(
        [1,1,1,1],
        [2,2,2,2],
        [2,2,2],
        encoder(aggregate_score_matrix_A, constraint_matrix, None)
    )
    res_A = solver_A.solve()
    print(res_A)
    assert res_A.shape == (3,4)

def test_solvers_fairir_simple_attribute_constraint():
    '''Test constraint that each paper must have reviewer[3] as a reviewer'''
    aggregate_score_matrix_A = np.transpose(np.array([
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0]
    ]))
    constraint_matrix = np.zeros(np.shape(aggregate_score_matrix_A))
    attr_constraints = [{
            'name': 'Seniority',
            'comparator': '<=',
            'bound': 1,
            'members': [3]
        }]
    solver_A = FairIR(
        [0,0,0,0],
        [2,2,2,3],
        [2,2,2],
        encoder(aggregate_score_matrix_A, constraint_matrix, attr_constraints)
    )
    res_A = solver_A.solve()
    print(res_A)
    for paper_idx in range(3):
        assert res_A[paper_idx][3] == 1
    assert res_A.shape == (3,4)

def test_solvers_fairir_positive_constraint():
    '''Test constraint that each paper must have reviewer[3] as a reviewer via positive constraints'''
    aggregate_score_matrix_A = np.transpose(np.array([
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0]
    ]))
    constraint_matrix = np.zeros(np.shape(aggregate_score_matrix_A))
    for i in range(3):
        constraint_matrix[i, 3] = 1

    solver_A = FairIR(
        [0,0,0,0],
        [2,2,2,3],
        [2,2,2],
        encoder(aggregate_score_matrix_A, constraint_matrix, None)
    )
    res_A = solver_A.solve()
    print(res_A)
    for paper_idx in range(3):
        assert res_A[paper_idx][3] == 1
    assert res_A.shape == (3,4)

def test_solvers_fairir_two_positive_constraint():
    '''Test constraint that each paper must have reviewer[3] and reviewer[2] as a reviewer via positive constraints'''
    aggregate_score_matrix_A = np.transpose(np.array([
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0]
    ]))
    constraint_matrix = np.zeros(np.shape(aggregate_score_matrix_A))
    for i in range(3):
        constraint_matrix[i, 3] = 1
        constraint_matrix[i, 2] = 1

    solver_A = FairIR(
        [0,0,0,0],
        [2,2,3,3],
        [2,2,2],
        encoder(aggregate_score_matrix_A, constraint_matrix, None)
    )
    res_A = solver_A.solve()
    print(res_A)
    for paper_idx in range(3):
        assert res_A[paper_idx][3] == 1

    for paper_idx in range(3):
        assert res_A[paper_idx][2] == 1

    assert res_A.shape == (3,4)    

def test_solvers_fairir_structure_attribute_constraint():
    '''Test constraint that each paper must have reviewer[3] as a reviewer as well as obey similarity structure'''
    aggregate_score_matrix_A = np.transpose(np.array([
        [0.5, 0, 0],
        [0, 0.5, 0],
        [0, 0, 0.5],
        [0.1, 0.1, 0.1]
    ]))
    constraint_matrix = np.zeros(np.shape(aggregate_score_matrix_A))
    attr_constraints = [{
            'name': 'Seniority',
            'comparator': '>=',
            'bound': 1,
            'members': [3]
    }]
    solver_A = FairIR(
        [0,0,0,0],
        [2,2,2,3],
        [2,2,2],
        encoder(aggregate_score_matrix_A, constraint_matrix, attr_constraints)
    )
    res_A = solver_A.solve()
    print(res_A)
    for paper_idx in range(3):
        assert res_A[paper_idx][3] == 1

    assert res_A[0][0] == 1
    assert res_A[1][1] == 1
    assert res_A[2][2] == 1
    assert res_A.shape == (3,4)

def test_solvers_fairir_override_structure_attribute_constraint():
    '''Test constraint that each paper must have reviewer[3] as a reviewer but gets relaxed since reviewer[2] and reviewer[1] are required'''
    aggregate_score_matrix_A = np.transpose(np.array([
        [0.5, 0.01, 0.01],
        [0.01, 0.5, 0.01],
        [0.01, 0.01, 0.5],
        [0.01, 0.01, 0.01]
    ]))
    constraint_matrix = np.zeros(np.shape(aggregate_score_matrix_A))

    for i in range(3):
        constraint_matrix[i, 1] = 1
        constraint_matrix[i, 2] = 1
    print(constraint_matrix)

    attr_constraints = [{
            'name': 'Seniority',
            'comparator': '>=',
            'bound': 1,
            'members': [3]
    }]
    solver_A = FairIR(
        [0,0,0,0],
        [2,3,3,3],
        [2,2,2],
        encoder(aggregate_score_matrix_A, constraint_matrix, attr_constraints)
    )
    res_A = solver_A.solve()
    print(res_A)
    for paper_idx in range(3):
        assert res_A[paper_idx][2] == 1

    for paper_idx in range(3):
        assert res_A[paper_idx][1] == 1

    assert res_A.shape == (3,4)

def test_solvers_fairir_attribute_constraint_over_similarity():
    '''Test multiple constraint sets that go against highest similarity'''
    aggregate_score_matrix_A = np.transpose(np.array([
        [0.5, 0.01, 0.01],
        [0.5, 0.01, 0.01],
        [0.01, 0.01, 0.5],
        [0.01, 0.01, 0.5]
    ]))
    constraint_matrix = np.zeros(np.shape(aggregate_score_matrix_A))
    attr_constraints = [{
            'name': 'constr1',
            'comparator': '<=',
            'bound': 1,
            'members': [0, 1]
        },
        {
            'name': 'constr2',
            'comparator': '<=',
            'bound': 1,
            'members': [2, 3]
    }]
    solver_A = FairIR(
        [0,0,0,0],
        [2,2,2,3],
        [2,2,2],
        encoder(aggregate_score_matrix_A, constraint_matrix, attr_constraints)
    )
    res_A = solver_A.solve()
    print(res_A)
    assert res_A.shape == (3,4)
    assert bool(res_A[0][0] == 1) ^ bool(res_A[0][1] == 1)
    assert bool(res_A[2][2] == 1) ^ bool(res_A[2][3] == 1)

def test_solvers_fairir_conflict():
    '''When reviewer[1] has conflicts with all papers, assert that no assignments were made to them'''
    conflicted_reviewer_idx = 1

    aggregate_score_matrix_A = np.transpose(np.array([
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0],
        [0, 0, 0]
    ])) + 0.01
    constraint_matrix = np.transpose(np.array([
        [0, 0, 0],
        [-1, -1, -1],
        [0, 0, 0],
        [0, 0, 0]
    ]))
    solver_A = FairIR(
        [1,1,1,1],
        [2,2,2,2],
        [2,2,2],
        encoder(aggregate_score_matrix_A, constraint_matrix, None)
    )
    res_A = solver_A.solve()
    print(res_A)
    assert res_A.shape == (3,4)
    for paper_idx in range(3):
        assert res_A[paper_idx][conflicted_reviewer_idx] == 0

def test_solvers_fairir_custom_demands():
    """
    Tests 3 papers, 4 reviewers.
    Reviewers review min: 1, max: 2 papers.
    Papers need [2,1,3] reviews.
    No constraints.
    Purpose: Assert that papers demands are matched.
    """
    aggregate_score_matrix_A = np.transpose(
        np.array(
            [
                [0.2, 0.1, 0.4],
                [0.5, 0.2, 0.3],
                [0.2, 0.0, 0.6],
                [0.7, 0.9, 0.3],
            ]
        )
    )
    constraint_matrix = np.zeros(np.shape(aggregate_score_matrix_A))
    demands = [2, 1, 3]
    solver_A = FairIR(
        [1, 1, 1, 1],
        [2, 2, 2, 2],
        demands,
        encoder(aggregate_score_matrix_A, constraint_matrix, None),
    )
    res_A = solver_A.solve()
    assert res_A.shape == (3, 4)
    result = [assignments for assignments in np.sum(res_A, axis=1)]
    assert_arrays(result, demands)

def test_solvers_fairir_custom_supply():
    """
    Tests 3 papers, 4 reviewers.
    Reviewers review min: 1, max: [2,1,3,1] papers respectively.
    Each papers needs 2 reviews.
    No constraints.
    Purpose: Assert that reviewers are assigned papers correctly based on their supply.
    """
    aggregate_score_matrix_A = np.transpose(
        np.array(
            [
                [0.2, 0.1, 0.4],
                [0.5, 0.2, 0.3],
                [0.2, 0.0, 0.6],
                [0.7, 0.9, 0.3],
            ]
        )
    )
    constraint_matrix = np.zeros(np.shape(aggregate_score_matrix_A))
    demands = [2, 2, 2]
    solver_A = FairIR(
        [1, 1, 1, 1],
        [2, 1, 3, 1],
        demands,
        encoder(aggregate_score_matrix_A, constraint_matrix, None),
    )
    res_A = solver_A.solve()
    assert res_A.shape == (3, 4)
    result = [assignments for assignments in np.sum(res_A, axis=1)]
    assert_arrays(result, demands)

def test_solvers_fairir_custom_demands_paper_with_0_demand():
    """
    Tests 3 papers, 4 reviewers.
    Reviewers review min: 0, max: 2 papers.
    The 3 Papers need 2,1,0 reviews.
    No constraints.
    Purpose: Assert that reviewers demanding 0 papers get 0 assignments.
    """
    aggregate_score_matrix_A = np.transpose(
        np.array(
            [
                [0.2, 0.1, 0.4],
                [0.5, 0.2, 0.3],
                [0.2, 0.0, 0.6],
                [0.7, 0.9, 0.3],
            ]
        )
    )
    constraint_matrix = np.zeros(np.shape(aggregate_score_matrix_A))
    demands = [2, 1, 0]
    solver_A = FairIR(
        [0, 0, 0, 0],
        [2, 2, 2, 2],
        demands,
        encoder(aggregate_score_matrix_A, constraint_matrix, None),
    )
    res_A = solver_A.solve()
    assert res_A.shape == (3, 4)
    result = [assignments for assignments in np.sum(res_A, axis=1)]
    assert_arrays(result, demands)


def at_most(bound, *groups):
    return [
        {
            "name": "Group{}".format(index),
            "comparator": "<=",
            "bound": bound,
            "members": list(members),
        }
        for index, members in enumerate(groups)
    ]


# Two triangles of reviewers where each pair shares a limit of one. Their best
# fractional assignment is half of every reviewer, three in total, but at most
# one reviewer of each triangle can be assigned.
TRIANGLES = [(0, 1), (1, 2), (0, 2), (3, 4), (4, 5), (3, 5)]


def test_solvers_fairir_overlapping_attribute_constraints():
    """
    Purpose: Overlapping limits can make half assignments optimal, with or
    without fairness. The solver must still return whole assignments.
    """
    scores = np.array([[0.9, 0.9, 0.9, 0.1]])
    solver = FairIR(
        [0, 0, 0, 0],
        [1, 1, 1, 1],
        [2],
        encoder(
            scores,
            np.zeros(scores.shape),
            at_most(1, (0, 1), (1, 2), (0, 2)),
        ),
    )
    solver.round_fractional = Mock(wraps=solver.round_fractional)

    result = solver.solve()

    assert set(np.unique(result)) == {0, 1}
    assert result[0, :3].sum() == 1
    assert result[0, 3] == 1
    assert solver.solved
    assert solver.round_fractional.call_count < 5


@pytest.mark.parametrize("seed", [0, 1, 56, 160])
def test_solvers_fairir_students_and_countries(seed):
    """
    Purpose: At most two students and two reviewers of each country per paper.
    The limits overlap because every student has a country.
    """
    random = np.random.default_rng(seed)
    num_papers, num_reviewers = 24, 24
    country = random.choice(4, num_reviewers, p=[0.4, 0.3, 0.2, 0.1])
    student = random.random(num_reviewers) < 0.6
    shape = (num_papers, num_reviewers)
    scores = (
        random.random(shape) * 0.6 + 0.25 * student + 0.15 * (country == 0)
    )
    scores = np.round(scores, 3)
    scores[random.random(shape) < 0.35] = 0
    scores += 0.1 * (random.random(shape) < 0.1) * (scores > 0)
    groups = [np.flatnonzero(student)] + [
        np.flatnonzero(country == index) for index in np.unique(country)
    ]
    solver = FairIR(
        [0] * num_reviewers,
        [4] * num_reviewers,
        [3] * num_papers,
        encoder(scores, np.zeros(shape), at_most(2, *groups)),
    )

    result = solver.solve()

    assert set(np.unique(result)) == {0, 1}
    assert (result.sum(axis=1) == 3).all()
    assert (result.sum(axis=0) <= 4).all()
    assert (scores[result == 1] > 0).all()
    for members in groups:
        assert (result[:, members].sum(axis=1) <= 2).all()


def solver_with_locked_paper(forced=False):
    """
    Paper 0 needs reviewer 6, who is better for paper 1 and can only take one
    paper. The fractional solution gives reviewer 6 to paper 1.
    """
    scores = np.array(
        [
            [0.9, 0.9, 0.9, 0.9, 0.9, 0.9, 0.1, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.9, 0.1],
        ]
    )
    constraints = np.zeros(scores.shape)
    if forced:
        constraints[1, 6] = 1
    return FairIR(
        [0] * 8,
        [1] * 8,
        [3, 1],
        encoder(scores, constraints, at_most(1, *TRIANGLES)),
    )


def test_solvers_fairir_reassigns_other_papers_when_needed():
    """
    Purpose: When the papers with fractional assignments have no solution of
    their own, the papers that hold their reviewers are solved with them.
    """
    result = solver_with_locked_paper().solve()

    assert set(np.unique(result)) == {0, 1}
    assert result[0, :3].sum() == 1
    assert result[0, 3:6].sum() == 1
    assert result[0, 6] == 1
    assert result[1, 7] == 1


def test_solvers_fairir_keeps_forced_assignments():
    """
    Purpose: A forced assignment is not undone to find a solution.
    """
    with pytest.raises(SolverException, match="could not find a solution"):
        solver_with_locked_paper(forced=True).solve()


def test_solvers_fairir_only_fractional_solution():
    """
    Purpose: Stop early when only a fractional assignment meets the limits.
    """
    scores = np.full((1, 6), 0.9)
    solver = FairIR(
        [0] * 6,
        [1] * 6,
        [3],
        encoder(scores, np.zeros(scores.shape), at_most(1, *TRIANGLES)),
    )
    solver.round_fractional = Mock(wraps=solver.round_fractional)

    with pytest.raises(SolverException, match="could not find a solution"):
        solver.solve()

    assert solver.round_fractional.call_count < 5


def test_solvers_fairir_no_solution(tmp_path, monkeypatch):
    """
    Purpose: Stop at the first round when no assignment meets the limits.
    """
    monkeypatch.chdir(tmp_path)
    scores = np.full((1, 3), 0.9)
    solver = FairIR(
        [0] * 3,
        [1] * 3,
        [2],
        encoder(scores, np.zeros(scores.shape), at_most(1, (0, 1, 2))),
    )
    solver.round_fractional = Mock(wraps=solver.round_fractional)

    with pytest.raises(SolverException, match="could not find a solution"):
        solver.solve()

    assert solver.round_fractional.call_count == 1


def test_solvers_fairir_ignores_rounding_noise():
    """
    Purpose: Gurobi can return 0.9999999 for a whole assignment.
    """
    scores = np.array([[0.9, 0.5, 0.1], [0.2, 0.8, 0.3]])
    solver = FairIR(
        [0, 0, 0],
        [1, 1, 1],
        [1, 1],
        encoder(scores, np.zeros(scores.shape), None),
    )
    lp_values = solver.lp_values
    solver.lp_values = lambda: [abs(value - 1e-7) for value in lp_values()]
    solver.round_fractional = Mock(wraps=solver.round_fractional)

    result = solver.solve()

    assert result.tolist() == [[1, 0, 0], [0, 1, 0]]
    assert solver.round_fractional.call_count == 1


def test_solvers_fairir_dropped_fairness_stays_dropped():
    """
    Purpose: A paper whose fairness constraint was dropped must not get it
    back when the makespan changes.
    """
    scores = np.array([[0.9, 0.5, 0.1], [0.2, 0.8, 0.3]])
    solver = FairIR(
        [0, 0, 0],
        [1, 1, 1],
        [1, 1],
        encoder(scores, np.zeros(scores.shape), None),
    )

    def fairness():
        return {
            constraint.ConstrName: constraint.RHS
            for constraint in solver.m.getConstrs()
            if constraint.ConstrName.startswith("ms")
        }

    solver.change_makespan(0.2)
    assert fairness() == {"ms0": 0.2, "ms1": 0.2}
    solver.m.remove(solver.makespan_constraints.pop(0))
    solver.change_makespan(0.1)
    assert fairness() == {"ms1": 0.1}
    solver.change_makespan(0.0)
    assert fairness() == {}


@pytest.mark.parametrize("bound, solvable", [(2, True), (1, False)])
def test_solvers_fairir_configured_makespan_too_high(
    bound, solvable, tmp_path, monkeypatch
):
    """
    Purpose: A makespan that no assignment can reach is lowered, and a match
    without solution still stops early.
    """
    monkeypatch.chdir(tmp_path)
    scores = np.full((1, 3), 0.9)
    solver = FairIR(
        [0] * 3,
        [1] * 3,
        [2],
        encoder(scores, np.zeros(scores.shape), at_most(bound, (0, 1, 2))),
        thresh=100,
    )
    solver.round_fractional = Mock(wraps=solver.round_fractional)

    if solvable:
        assert solver.solve().sum() == 2
        assert solver.makespan > 1.7
    else:
        with pytest.raises(SolverException, match="could not find a solution"):
            solver.solve()

    assert solver.round_fractional.call_count < 5


def fairir(scores, demands, limits=None, minimums=None, maximums=1):
    scores = np.array(scores, dtype=float)
    num_reviewers = scores.shape[1]
    return FairIR(
        minimums or [0] * num_reviewers,
        [maximums] * num_reviewers,
        demands,
        encoder(scores, np.zeros(scores.shape), limits),
    )


def solve_exactly(solver, papers, makespan=0.0):
    solver.change_makespan(makespan)
    assignments = np.full((solver.n_rev, solver.n_pap), -1.0)
    solver.solve_exactly(set(papers), assignments)
    return [
        np.flatnonzero(assignments[:, paper] == 1).tolist() for paper in papers
    ]


def test_solvers_fairir_minimum_load_on_a_locked_paper():
    """
    Purpose: Reviewers 0 to 2 need a paper each, but papers 0 and 1 can only
    take two of them. The third one fits in paper 2, which is locked to a
    reviewer who has no score for the other papers.
    """
    solver = fairir(
        [
            [0.9, 0.9, 0.9, 0.1, 0.0, 0.0],
            [0.9, 0.9, 0.9, 0.0, 0.1, 0.0],
            [0.1, 0.1, 0.1, 0.0, 0.0, 0.9],
        ],
        [2, 2, 1],
        at_most(1, (0, 1), (1, 2), (0, 2)),
        minimums=[1, 1, 1, 0, 0, 0],
    )

    result = solver.solve()

    assert result.sum(axis=1).tolist() == [2, 2, 1]
    assert result.sum(axis=0).tolist() == [1, 1, 1, 1, 1, 0]


def test_solvers_fairir_negative_scores():
    """
    Purpose: Low bids have negative scores. A paper that needs one to have
    enough reviewers must not be left without a solution.
    """
    solver = fairir(
        [[0.1, 0.1, 0.1, -0.9]], [2], at_most(1, (0, 1), (1, 2), (0, 2))
    )

    result = solver.solve()

    assert result[0, :3].sum() == 1
    assert result[0, 3] == 1


def test_solvers_fairir_reassigns_a_chain_of_papers():
    """
    Purpose: Paper 0 needs the reviewer of paper 1, who can only be replaced
    with the reviewer of paper 2.
    """
    solver = fairir(
        [
            [0.9, 0.9, 0.9, 0.9, 0.9, 0.9, 0.1, 0.0, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.9, 0.1, 0.0],
            [0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.9, 0.1],
        ],
        [3, 1, 1],
        at_most(1, *TRIANGLES),
    )

    result = solver.solve()

    assert result[0, 6] == result[1, 7] == result[2, 8] == 1


def test_solvers_fairir_exact_step_is_fair_to_each_paper():
    """
    Purpose: The exact step gives up some score to reach the makespan, and a
    paper that cannot reach it does not lower the others.
    """
    scores = [[0.9, 0.4, 0.0], [0.5, 0.05, 0.0], [0.0, 0.0, 0.1]]

    solver = fairir(scores, [1, 1, 1])

    assert solve_exactly(solver, [0, 1, 2]) == [[0], [1], [2]]
    solver = fairir(scores, [1, 1, 1])
    assert solve_exactly(solver, [0, 1, 2], makespan=0.4) == [[1], [0], [2]]


@pytest.mark.parametrize(
    "limits, minimums, expected",
    [
        (None, None, [0, 1]),
        (None, [0, 0, 1], [0, 2]),
        ([(">=", [2])], None, [0, 2]),
        ([("==", [0, 1])], None, [0, 2]),
        ([("<=", [0, 1])], None, [0, 2]),
    ],
)
def test_solvers_fairir_exact_step_meets_every_limit(
    limits, minimums, expected
):
    """
    Purpose: The exact step takes the best scores that each kind of limit
    allows.
    """
    limits = limits and [
        {"name": "G", "comparator": comparator, "bound": 1, "members": members}
        for comparator, members in limits
    ]
    solver = fairir([[0.9, 0.8, 0.1]], [2], limits, minimums)

    assert solve_exactly(solver, [0]) == [expected]


def test_solvers_fairir_drops_fairness_of_papers_with_few_fractions():
    """
    Purpose: Both papers want reviewer 0 and the makespan splits them.
    """
    solver = fairir([[0.9, 0.1], [0.9, 0.1]], [1, 1])
    solver.change_makespan(0.5)

    fractional_by_paper, can_progress = solver.round_fractional(
        np.full((2, 2), -1.0)
    )

    assert sorted(fractional_by_paper) == [0, 1]
    assert can_progress
    assert solver.makespan_constraints == {}


@pytest.mark.parametrize("max_variables, min_rounds", [(7, 1), (3, 10)])
def test_solvers_fairir_exact_step_is_too_large(
    max_variables, min_rounds, monkeypatch
):
    """
    Purpose: The size limit is not reported as a match without solution. When
    the papers that stall are over it, fairness is lowered as a last resort.
    """
    monkeypatch.setattr(
        "matcher.solvers.fairir.MAX_EXACT_VARIABLES", max_variables
    )
    solver = solver_with_locked_paper()
    solver.round_fractional = Mock(wraps=solver.round_fractional)

    with pytest.raises(RuntimeError, match="too many papers"):
        solver.solve()

    assert solver.round_fractional.call_count >= min_rounds


def test_solvers_fairir_exact_step_runs_out_of_time(monkeypatch):
    """
    Purpose: Running out of time is not reported as a match without solution.
    """
    monkeypatch.setattr("matcher.solvers.fairir.EXACT_TIME_LIMIT", 0)

    with pytest.raises(RuntimeError, match="ran out of time"):
        solver_with_locked_paper().solve()


def test_solvers_fairir_no_solution_without_diagnostics(tmp_path, monkeypatch):
    """
    Purpose: The error is the same when model.ilp cannot be written.
    """
    (tmp_path / "model.ilp").mkdir()
    monkeypatch.chdir(tmp_path)
    solver = fairir([[0.9] * 3], [2], at_most(1, (0, 1, 2)))

    with pytest.raises(SolverException, match="could not find a solution"):
        solver.solve()
