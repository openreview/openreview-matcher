from collections import namedtuple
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


def count_rounds(solver):
    rounds = []
    round_fractional = solver.round_fractional

    def counted(*args, **kwargs):
        rounds.append(1)
        return round_fractional(*args, **kwargs)

    solver.round_fractional = counted
    return rounds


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
    rounds = count_rounds(solver)

    result = solver.solve()

    assert set(np.unique(result)) == {0, 1}
    assert result[0, :3].sum() == 1
    assert result[0, 3] == 1
    assert solver.solved
    assert len(rounds) < 5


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
    scores = random.random(shape) * 0.6 + 0.25 * student + 0.15 * (country == 0)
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
    rounds = count_rounds(solver)

    with pytest.raises(SolverException, match="could not find a solution"):
        solver.solve()

    assert len(rounds) < 5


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
    rounds = count_rounds(solver)

    with pytest.raises(SolverException, match="could not find a solution"):
        solver.solve()

    assert len(rounds) == 1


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
    sol_as_dict = solver.sol_as_dict
    solver.sol_as_dict = lambda: {
        name: abs(value - 1e-7) for name, value in sol_as_dict().items()
    }
    rounds = count_rounds(solver)

    result = solver.solve()

    assert result.tolist() == [[1, 0, 0], [0, 1, 0]]
    assert len(rounds) == 1


def test_solvers_fairir_change_makespan_keeps_only_the_given_papers():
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

    def papers_with_fairness():
        solver.m.update()
        names = [constraint.ConstrName for constraint in solver.m.getConstrs()]
        return [name for name in names if name.startswith("ms")]

    solver.change_makespan(0.2)
    assert papers_with_fairness() == ["ms0", "ms1"]
    solver.change_makespan(0.1, papers=[1])
    assert papers_with_fairness() == ["ms1"]
    solver.change_makespan(0.1, papers=[])
    assert papers_with_fairness() == []
