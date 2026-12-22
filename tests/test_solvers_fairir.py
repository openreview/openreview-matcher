from collections import namedtuple
from unittest.mock import Mock
import pytest
from gurobipy import GRB, Model
from matcher.core import SolverException
import numpy as np
from matcher.solvers import FairIR
from matcher.solvers.fairir import is_feasible, snap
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


def fairir(
    scores,
    demands,
    limits=None,
    minimums=None,
    maximums=1,
    constraints=None,
    **options,
):
    scores = np.array(scores, dtype=float)
    num_reviewers = scores.shape[1]
    if constraints is None:
        constraints = np.zeros(scores.shape)
    return FairIR(
        minimums or [0] * num_reviewers,
        [maximums] * num_reviewers,
        demands,
        encoder(scores, constraints, limits),
        **options,
    )


def fairness(solver):
    return {
        constraint.ConstrName: constraint.RHS
        for constraint in solver.m.getConstrs()
        if constraint.ConstrName.startswith("ms")
    }


def count_rounds(solver):
    solver.round_fractional = Mock(wraps=solver.round_fractional)
    return solver.round_fractional


class CountingModel:
    def __init__(self, model):
        self.model = model
        self.solves = 0

    def optimize(self):
        self.solves += 1
        self.model.optimize()

    def __getattr__(self, name):
        return getattr(self.model, name)


def test_solvers_fairir_find_ms_checks_every_solve(monkeypatch):
    """
    Purpose: The search for the makespan checks the status of every LP it
    solves, and solves none whose result it does not use.
    """
    checked = Mock(wraps=is_feasible)
    monkeypatch.setattr("matcher.solvers.fairir.is_feasible", checked)
    solver = solver_with_locked_paper()
    solver.m = CountingModel(solver.m)

    makespan = solver.find_ms()

    assert makespan == pytest.approx(0.896484375)
    assert solver.m.solves == 10
    assert checked.call_count == 10


@pytest.mark.parametrize(
    "scores", [[0.9, 0.9, 0.9, 0.1], [0.1, 0.1, 0.1, -0.9]]
)
def test_solvers_fairir_overlapping_attribute_constraints(scores):
    """
    Purpose: Overlapping limits can make half assignments optimal, with or
    without fairness. The solver must still return whole assignments, even
    when a low bid gives the paper a negative score.
    """
    solver = fairir([scores], [2], at_most(1, (0, 1), (1, 2), (0, 2)))
    rounds = count_rounds(solver)

    result = solver.solve()

    assert result[0, :3].sum() == 1
    assert result[0, 3] == 1
    assert solver.solved
    assert rounds.call_count < 5


def has_solution(scores, demand, groups, maximum):
    """Return whether a model without rounding or fairness has a solution."""
    num_papers, num_reviewers = scores.shape
    model = Model()
    assigned = model.addMVar(scores.shape, vtype=GRB.BINARY)
    model.addConstr(assigned.sum(axis=1) == demand)
    model.addConstr(assigned.sum(axis=0) <= maximum)
    for members in groups:
        model.addConstr(assigned[:, members].sum(axis=1) <= 1)
    for paper, reviewer in np.argwhere(scores == 0).tolist():
        assigned[paper, reviewer].UB = 0
    model.optimize()
    return model.Status == GRB.OPTIMAL


def test_solvers_fairir_finds_every_match_with_a_solution(
    tmp_path, monkeypatch
):
    """
    Purpose: An independent exact solver agrees on which random matches have a
    solution, when every reviewer is in two groups.
    """
    monkeypatch.chdir(tmp_path)
    solved, num_exact = [], 0
    for seed in range(200):
        random = np.random.default_rng(seed)
        num_papers = random.integers(2, 7)
        num_reviewers = random.integers(6, 13)
        demand = random.integers(2, 4)
        maximum = -(-num_papers * demand // num_reviewers)
        scores = random.uniform(0.05, 1, (num_papers, num_reviewers)).round(2)
        scores[random.random(scores.shape) < 0.1] = 0
        groups = [
            members.tolist()
            for _ in range(2)
            for members in np.array_split(
                random.permutation(num_reviewers), num_reviewers // 3
            )
        ]
        solver = fairir(
            scores,
            [demand] * num_papers,
            at_most(1, *groups),
            maximums=maximum,
        )
        solver.solve_exactly = Mock(wraps=solver.solve_exactly)

        try:
            result = solver.solve()
        except SolverException:
            result = None

        solved.append(result is not None)
        num_exact += solver.solve_exactly.called
        assert solved[-1] == has_solution(scores, demand, groups, maximum)
        if result is not None:
            assert (result.sum(axis=1) == demand).all()
            assert (result.sum(axis=0) <= maximum).all()
            assert (scores[result == 1] > 0).all()
            for members in groups:
                assert (result[:, members].sum(axis=1) <= 1).all()

    assert 0 < sum(solved) < len(solved)
    assert num_exact > 0


@pytest.mark.parametrize("seed", [56, 160])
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
    solver = fairir(scores, [3] * num_papers, at_most(2, *groups), maximums=4)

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
    return fairir(
        scores, [3, 1], at_most(1, *TRIANGLES), constraints=constraints
    )


@pytest.mark.parametrize("max_rounds", [50, 1])
def test_solvers_fairir_reassigns_other_papers_when_needed(
    max_rounds, monkeypatch
):
    """
    Purpose: When the papers with fractional assignments have no solution of
    their own, the papers that hold their reviewers are solved with them. Also
    when rounding runs out of rounds, which keeps fairness.
    """
    monkeypatch.setattr("matcher.solvers.fairir.MAX_ROUNDS", max_rounds)

    solver = solver_with_locked_paper()

    result = solver.solve()

    assert solver.makespan > 0
    assert result.sum(axis=1).tolist() == [3, 1]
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
    solver = fairir([[0.9] * 6], [3], at_most(1, *TRIANGLES))
    rounds = count_rounds(solver)

    with pytest.raises(SolverException, match="could not find a solution"):
        solver.solve()

    assert rounds.call_count < 5


def test_solvers_fairir_no_solution(tmp_path, monkeypatch):
    """
    Purpose: Stop at the first round when no assignment meets the limits.
    """
    monkeypatch.chdir(tmp_path)
    solver = fairir([[0.9] * 3], [2], at_most(1, (0, 1, 2)))
    rounds = count_rounds(solver)

    with pytest.raises(SolverException, match="could not find a solution"):
        solver.solve()

    assert rounds.call_count == 1
    assert (tmp_path / "model.ilp").exists()


def test_solvers_fairir_ignores_rounding_noise():
    """
    Purpose: Gurobi can return 0.9999999 for a whole assignment.
    """
    solver = fairir([[0.9, 0.5, 0.1], [0.2, 0.8, 0.3]], [1, 1])
    lp_values = solver.lp_values
    solver.lp_values = lambda: [abs(value - 1e-7) for value in lp_values()]
    rounds = count_rounds(solver)

    result = solver.solve()

    assert result.tolist() == [[1, 0, 0], [0, 1, 0]]
    assert rounds.call_count == 1


def test_solvers_fairir_dropped_fairness_stays_dropped():
    """
    Purpose: A paper whose fairness constraint was dropped must not get it
    back when the makespan changes. Paper 0 has 3 fractional assignments and
    loses it, and paper 1 has 4 and keeps it.
    """
    solver = fairir(np.full((2, 4), 0.5), [1, 1], maximums=2)
    solver.lp_values = lambda: [0.3, 0.25, 0.3, 0.25, 0.4, 0.25, 0, 0.25]

    solver.change_makespan(0.2)
    assert fairness(solver) == {"ms0": 0.2, "ms1": 0.2}
    solver.round_fractional(np.full((4, 2), -1.0))
    assert fairness(solver) == {"ms1": 0.2}
    solver.change_makespan(0.1)
    assert fairness(solver) == {"ms1": 0.1}
    solver.change_makespan(0.0)
    assert fairness(solver) == {}


@pytest.mark.parametrize("bound, solvable", [(2, True), (1, False)])
def test_solvers_fairir_configured_makespan_too_high(
    bound, solvable, tmp_path, monkeypatch
):
    """
    Purpose: A makespan that no assignment can reach is lowered, and a match
    without solution still stops early.
    """
    monkeypatch.chdir(tmp_path)
    solver = fairir([[0.9] * 3], [2], at_most(bound, (0, 1, 2)), thresh=100)
    rounds = count_rounds(solver)

    if solvable:
        assert solver.solve().sum() == 2
        assert solver.makespan > 1.7
    else:
        with pytest.raises(SolverException, match="could not find a solution"):
            solver.solve()

    assert rounds.call_count < 5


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

    assert result.sum(axis=1).tolist() == [3, 1, 1]
    assert result[0, 6] == result[1, 7] == result[2, 8] == 1


@pytest.mark.parametrize(
    "scores, makespan, dropped, expected",
    [
        pytest.param(
            [[0.9, 0.1], [0.5, -0.2]],
            0,
            [],
            [[0], [1]],
            id="best total score without makespan",
        ),
        pytest.param(
            [[0.9, 0.4, 0], [0.5, 0.05, 0], [0, 0, 0.1]],
            0,
            [],
            [[0], [1], [2]],
            id="unfair without makespan",
        ),
        pytest.param(
            [[0.9, 0.4, 0], [0.5, 0.05, 0], [0, 0, 0.1]],
            0.4,
            [],
            [[1], [0], [2]],
            id="paper 2 cannot reach it and does not lower the others",
        ),
        pytest.param(
            [[0.5, 0.499], [0.9, 0.5]],
            0.5,
            [],
            [[0], [1]],
            id="no score is worth missing it",
        ),
        pytest.param(
            [[0.9, 0.8], [0.9, 0.7]],
            0.5,
            [],
            [[1], [0]],
            id="best total score among the assignments that reach it",
        ),
        pytest.param(
            [[0.9, 0.4], [0.5, 0.05]],
            0.4,
            [1],
            [[1], [0]],
            id="restored for a paper that lost it in rounding",
        ),
    ],
)
def test_solvers_fairir_exact_step_puts_fairness_before_score(
    scores, makespan, dropped, expected
):
    """
    Purpose: The exact step brings the papers as close to the makespan as
    possible, and then takes the best total score.
    """
    solver = fairir(scores, [1] * len(scores))
    for paper in dropped:
        solver.m.remove(solver.makespan_constraints.pop(paper))

    papers = range(len(scores))

    assert solve_exactly(solver, papers, makespan) == expected


def test_solvers_fairir_exact_step_counts_the_load_of_locked_papers():
    """
    Purpose: Reviewer 0 is the best one for paper 0, but papers 1 and 2 use
    both of the papers that reviewer 0 can take.
    """
    solver = fairir([[0.9, 0.1], [0.9, 0], [0.9, 0]], [1, 1, 1], maximums=2)
    assignments = np.array([[-1.0, 1, 1], [-1, 0, 0]])

    solver.solve_exactly({0}, assignments)

    assert assignments.tolist() == [[0, 1, 1], [1, 0, 0]]


def test_solvers_fairir_locked_papers_count_towards_the_minimum_load():
    """
    Purpose: Reviewer 0 needs one paper and already has paper 1, so paper 0
    goes to reviewer 1, who is better for it.
    """
    solver = fairir([[0.1, 0.9], [0.9, 0]], [1, 1], None, [1, 0], maximums=2)
    assignments = np.array([[-1.0, 1], [-1, 0]])

    solver.solve_exactly({0}, assignments)

    assert assignments.tolist() == [[0, 1], [1, 0]]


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
    assert fairness(solver) == {}


@pytest.mark.parametrize(
    "max_variables, keeps_fairness, solved",
    [(8, False, [{0}]), (7, False, [{0}]), (3, False, [])],
)
def test_solvers_fairir_exact_step_is_too_large(
    max_variables, keeps_fairness, solved, monkeypatch
):
    """
    Purpose: The size limit is not reported as a match without solution. When
    the papers that stall are over it, fairness is dropped as a last resort.
    """
    monkeypatch.setattr(
        "matcher.solvers.fairir.MAX_EXACT_VARIABLES", max_variables
    )
    solver = solver_with_locked_paper()
    solver._exact_model = Mock(wraps=solver._exact_model)
    rounds = count_rounds(solver)

    with pytest.raises(RuntimeError, match="too many papers"):
        solver.solve()

    papers = [call.args[0] for call in solver._exact_model.call_args_list]
    assert papers == solved
    assert (solver.makespan > 0) == keeps_fairness
    assert rounds.call_count < 5


@pytest.mark.parametrize(
    "max_variables, keeps_fairness", [(9, False), (10, False), (11, True)]
)
def test_solvers_fairir_exact_step_drops_fairness_that_does_not_fit(
    max_variables, keeps_fairness, monkeypatch
):
    """
    Purpose: When the papers solved exactly grow past the size limit, fairness
    is dropped before the match fails, since without it they can still fit.
    """
    monkeypatch.setattr(
        "matcher.solvers.fairir.MAX_EXACT_VARIABLES", max_variables
    )
    solver = solver_with_locked_paper()

    result = solver.solve()

    assert result.sum(axis=1).tolist() == [3, 1]
    assert result[0, 6] == 1
    assert result[1, 7] == 1
    assert (solver.makespan > 0) == keeps_fairness


@pytest.mark.parametrize("makespan, shortfalls", [(0.5, 2), (0, 0)])
def test_solvers_fairir_size_limit_counts_every_variable(makespan, shortfalls):
    """
    Purpose: The exact model has a variable for each assignment and, with
    fairness, one more for each paper.
    """
    solver = solver_with_locked_paper()
    solver.change_makespan(makespan)

    model, _ = solver._exact_model({0, 1}, np.full((8, 2), -1.0))
    model.update()

    assert model.NumVars == 9 + shortfalls
    assert solver._num_vars({0, 1}) == model.NumVars


@pytest.mark.parametrize(
    "max_variables, keeps_fairness", [(5, True), (4, False)]
)
def test_solvers_fairir_drops_fairness_that_does_not_fit(
    max_variables, keeps_fairness, monkeypatch
):
    """
    Purpose: A paper that only fits in the exact step without fairness is
    solved, even when rounding has already relaxed its constraint.
    """
    monkeypatch.setattr(
        "matcher.solvers.fairir.MAX_EXACT_VARIABLES", max_variables
    )
    solver = fairir(
        [[0.9, 0.9, 0.9, 0.1]],
        [2],
        at_most(1, (0, 1), (1, 2), (0, 2)),
        thresh=0.5,
    )
    solver.m.remove(solver.makespan_constraints.pop(0))

    result = solver.solve()

    assert result[0, :3].sum() == 1
    assert result[0, 3] == 1
    assert (solver.makespan > 0) == keeps_fairness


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


def test_solvers_fairir_no_solution_when_diagnostics_take_too_long(
    tmp_path, caplog, monkeypatch
):
    """
    Purpose: Looking for the infeasible constraints stops at its time limit.
    """
    monkeypatch.setattr("matcher.solvers.fairir.IIS_TIME_LIMIT", 0)
    monkeypatch.chdir(tmp_path)
    caplog.set_level("DEBUG")

    with pytest.raises(SolverException, match="could not find a solution"):
        fairir([[0.9] * 3], [2], at_most(1, (0, 1, 2))).solve()

    assert not (tmp_path / "model.ilp").exists()
    assert "constraints could not be written" in caplog.text


def test_solvers_fairir_no_solution_in_a_large_match(tmp_path, monkeypatch):
    """
    Purpose: Finding the infeasible constraints of a large match is too slow.
    """
    monkeypatch.setattr("matcher.solvers.fairir.MAX_IIS_VARIABLES", 2)
    monkeypatch.chdir(tmp_path)

    with pytest.raises(SolverException, match="could not find a solution"):
        fairir([[0.9] * 3], [2], at_most(1, (0, 1, 2))).solve()

    assert not (tmp_path / "model.ilp").exists()


@pytest.mark.parametrize("comparator", [None, "<=", ">=", "=="])
def test_solvers_fairir_paper_without_reviewers(
    comparator, tmp_path, monkeypatch
):
    """
    Purpose: A paper whose reviewers all have a conflict or no score has no
    solution, unless it needs no reviewers.
    """
    monkeypatch.chdir(tmp_path)
    scores = [[0.9, 0.5], [0, 0]]
    limits = comparator and [
        {"name": "G", "comparator": comparator, "bound": 1, "members": [0, 1]}
    ]

    assert fairir(scores, [1, 0], limits).solve().tolist() == [[1, 0], [0, 0]]
    with pytest.raises(SolverException, match="could not find a solution"):
        fairir(scores, [1, 1], limits).solve()


@pytest.mark.parametrize("makespan", [0, 0.5])
def test_solvers_fairir_gurobi_failure(makespan):
    """
    Purpose: A failure of Gurobi is not reported as a match without solution,
    and stops the search for the makespan too.
    """
    solver = fairir([[0.9, 0.5]], [1], thresh=makespan)
    # Gurobi frees a model that nothing refers to.
    _model, solver.m = solver.m, Mock(Status=GRB.NUMERIC)

    with pytest.raises(RuntimeError, match="status NUMERIC"):
        solver.solve()

    assert solver.m.optimize.call_count == 1


def test_solvers_fairir_exact_step_uses_best_solution_in_time():
    """
    Purpose: A solution that Gurobi could not prove optimal in time is used.
    """
    solver = fairir([[0.9, 0.8, 0.1]], [2])
    exact_model = solver._exact_model
    # Gurobi frees a model that nothing refers to.
    models = []

    def out_of_time(*args):
        model, exact_vars = exact_model(*args)
        model.optimize()
        models.append(model)
        return Mock(Status=GRB.TIME_LIMIT, SolCount=1), exact_vars

    solver._exact_model = out_of_time

    assert solve_exactly(solver, [0]) == [[0, 1]]


def test_solvers_fairir_exact_step_ignores_rounding_noise():
    """
    Purpose: Gurobi can return 0.9999999 for a binary variable.
    """
    solver = fairir([[0.9, 0.8, 0.1]], [2])
    values = {(0, 0): 1 - 1e-7, (1, 0): 1, (2, 0): 1e-7}
    solver._exact_model = Mock(
        return_value=(
            Mock(Status=GRB.OPTIMAL),
            {pair: Mock(X=value) for pair, value in values.items()},
        )
    )
    assignments = np.full((3, 1), -1.0)

    solver.solve_exactly({0}, assignments)

    assert assignments.tolist() == [[1], [1], [0]]


@pytest.mark.parametrize(
    "reviewers, size_limit, papers, holder, expected",
    [
        pytest.param(
            [2, 2, 2, 2], 100, {0}, None, {0, 1}, id="at most twice as many"
        ),
        pytest.param(
            [2, 2, 2, 2], 6, {0, 1}, None, {0, 1, 2}, id="up to the size limit"
        ),
        pytest.param(
            [2, 2, 2, 2], 6, {0, 1}, 3, {0, 1, 3}, id="with a reviewer first"
        ),
        pytest.param(
            [2, 4, 2], 4, {0}, None, {0, 2}, id="skips one that does not fit"
        ),
    ],
)
def test_solvers_fairir_adds_papers_little_by_little(
    reviewers, size_limit, papers, holder, expected, monkeypatch
):
    """
    Purpose: The exact model stays small when it needs more papers.
    """
    monkeypatch.setattr(
        "matcher.solvers.fairir.MAX_EXACT_VARIABLES", size_limit
    )
    scores = [[0.5] * n + [0] * (4 - n) for n in reviewers]
    solver = fairir(scores, [1] * len(scores), maximums=4)
    assignments = np.full((4, len(scores)), -1.0)
    if holder is not None:
        assignments[1, holder] = 1

    assert solver._add_neighbors(papers, assignments) == expected


@pytest.mark.parametrize("size_limit, expected", [(6, {0, 1}), (5, {0, 2})])
def test_solvers_fairir_adds_papers_that_fit_with_fairness(
    size_limit, expected, monkeypatch
):
    """
    Purpose: The variables that measure fairness use up the size limit too.
    """
    monkeypatch.setattr(
        "matcher.solvers.fairir.MAX_EXACT_VARIABLES", size_limit
    )
    solver = fairir([[0.5, 0, 0], [0.5] * 3, [0.5, 0.5, 0]], [1] * 3)
    solver.change_makespan(0.5)

    assert solver._add_neighbors({0}, np.full((3, 3), -1.0)) == expected


def test_solvers_fairir_keeps_fairness_of_papers_with_many_fractions():
    """
    Purpose: Only 2 or 3 fractional assignments drop a paper's fairness.
    """
    solver = solver_with_locked_paper()
    solver.change_makespan(0.5)

    assignments = np.full((8, 2), -1.0)

    fractional_by_paper, can_progress = solver.round_fractional(assignments)

    assert len(fractional_by_paper[0]) > 3
    assert 0 in solver.makespan_constraints
    assert can_progress
    assert not solver.round_fractional(assignments)[1]


@pytest.mark.parametrize("max_variables", [5, 4])
def test_solvers_fairir_logs_papers_that_stall(
    max_variables, caplog, monkeypatch
):
    """
    Purpose: The log says which reviewers and papers are fractional, also when
    they are too many to solve exactly with fairness.
    """
    monkeypatch.setattr(
        "matcher.solvers.fairir.MAX_EXACT_VARIABLES", max_variables
    )
    caplog.set_level("DEBUG")

    fairir(
        [[0.9, 0.9, 0.9, 0.1]], [2], at_most(1, (0, 1), (1, 2), (0, 2))
    ).solve()

    log, *after_drop = caplog.text.split("DROPPING FAIRNESS")
    assert bool(after_drop) == (max_variables == 4)
    assert "STALLED on 1 papers" in log
    assert "{0: [(0, 0.5), (1, 0.5)" in log


def test_solvers_fairir_logs_only_the_first_papers_that_stall(caplog):
    """
    Purpose: A match where many papers stall does not flood the log.
    """
    caplog.set_level("DEBUG")

    fairir([[0.9]], [1])._log_stalled(
        {paper: [(0, 0.5), (1, 0.5)] for paper in range(101)}
    )

    assert "STALLED on 101 papers" in caplog.text
    assert "99: [(0, 0.5)" in caplog.text
    assert "100: [(0, 0.5)" not in caplog.text


@pytest.mark.parametrize("solutions", [0, 1])
def test_solvers_fairir_gurobi_failure_in_exact_step(solutions):
    """
    Purpose: Other papers are not added after a failure of Gurobi, and a
    solution found before the failure is not used.
    """
    solver = solver_with_locked_paper()
    solver._exact_model = Mock(
        return_value=(Mock(Status=GRB.NUMERIC, SolCount=solutions), {})
    )

    with pytest.raises(RuntimeError, match="status NUMERIC"):
        solver.solve()


@pytest.mark.parametrize(
    "status, feasible",
    [
        (GRB.OPTIMAL, True),
        (GRB.SUBOPTIMAL, True),
        (GRB.INFEASIBLE, False),
        (GRB.INF_OR_UNBD, False),
    ],
)
def test_solvers_fairir_is_feasible(status, feasible):
    assert is_feasible(Mock(Status=status)) is feasible


@pytest.mark.parametrize(
    "value, expected",
    [(1 - 1e-7, 1), (1e-7, 0), (1 - 1e-5, 1 - 1e-5), (1e-5, 1e-5), (0.5, 0.5)],
)
def test_solvers_fairir_snap(value, expected):
    assert snap(value) == expected


# The result of a round that leaves paper 0 fractional and can still progress.
PROGRESS = ({0: [(0, 0.5), (1, 0.5)]}, True)


def start_with_rounds(solver, results):
    round_fractional = solver.round_fractional
    results = list(results)
    solver.round_fractional = lambda *args: (
        results.pop(0) if results else round_fractional(*args)
    )


@pytest.mark.parametrize(
    "max_rounds, progress", [(50, False), (1, False), (1, True)]
)
def test_solvers_fairir_continues_after_dropping_fairness(
    max_rounds, progress, monkeypatch
):
    """
    Purpose: Papers that are too many to solve exactly can be whole again
    without fairness, even when the last round stalls or still makes some
    progress.
    """
    monkeypatch.setattr("matcher.solvers.fairir.MAX_EXACT_VARIABLES", 0)
    monkeypatch.setattr("matcher.solvers.fairir.MAX_ROUNDS", max_rounds)
    solver = fairir([[0.9, 0.5], [0.2, 0.8]], [1, 1])
    start_with_rounds(solver, [(PROGRESS[0], progress)])

    assert solver.solve().tolist() == [[1, 0], [0, 1]]
    assert solver.makespan == 0


def test_solvers_fairir_continues_when_last_round_relaxes_every_paper(
    monkeypatch,
):
    """
    Purpose: The last round drops the fairness of both papers itself, and they
    still get the round without fairness that makes them whole.
    """
    monkeypatch.setattr("matcher.solvers.fairir.MAX_EXACT_VARIABLES", 0)
    monkeypatch.setattr("matcher.solvers.fairir.MAX_ROUNDS", 1)
    solver = fairir([[0.9, 0.1], [0.9, 0.1]], [1, 1])
    rounds = count_rounds(solver)

    result = solver.solve()

    assert result.sum(axis=0).tolist() == [1, 1]
    assert result.sum(axis=1).tolist() == [1, 1]
    assert rounds.call_count == 2


def test_solvers_fairir_locks_assignments_that_were_almost_whole():
    """
    Purpose: 0.9999 is not whole yet, so becoming 1 in a later round is
    progress.
    """
    solver = fairir(np.full((1, 4), 0.5), [2])
    assignments = np.full((4, 1), -1, dtype=np.int8)
    rounds = [[0.9999, 0.5, 0.5001, 0], [1, 0.5, 0.5, 0]]
    solver.lp_values = lambda: rounds.pop(0)

    solver.round_fractional(assignments)
    assert solver.lp_vars[3][0].UB == 0

    _, can_progress = solver.round_fractional(assignments)

    assert can_progress
    assert solver.lp_vars[0][0].LB == 1


@pytest.mark.parametrize(
    "results",
    [[None], [PROGRESS, None], [None, PROGRESS]],
    ids=["only_round", "after_progress", "before_progress"],
)
def test_solvers_fairir_infeasible_rounds_do_not_count(results, monkeypatch):
    """
    Purpose: A round that only lowers the makespan rounds nothing, so it does
    not use up a round.
    """
    monkeypatch.setattr("matcher.solvers.fairir.MAX_EXACT_VARIABLES", 0)
    monkeypatch.setattr("matcher.solvers.fairir.MAX_ROUNDS", len(results))
    solver = fairir([[0.9, 0.5], [0.2, 0.8]], [1, 1])
    start_with_rounds(solver, results)

    assert solver.solve().tolist() == [[1, 0], [0, 1]]
    assert solver.makespan > 0


def test_solvers_fairir_rounds_once_after_dropping_fairness(monkeypatch):
    """
    Purpose: Dropping fairness in the last round gives one more round, not an
    unlimited number of them.
    """
    monkeypatch.setattr("matcher.solvers.fairir.MAX_EXACT_VARIABLES", 0)
    monkeypatch.setattr("matcher.solvers.fairir.MAX_ROUNDS", 1)
    solver = fairir([[0.9, 0.5], [0.2, 0.8]], [1, 1])
    solver.round_fractional = Mock(side_effect=[PROGRESS, PROGRESS])

    with pytest.raises(RuntimeError, match="too many papers"):
        solver.solve()

    assert solver.round_fractional.call_count == 2


def test_solvers_fairir_infeasible_makespan_always_decreases():
    """
    Purpose: The search can return a makespan that has just been infeasible.
    """
    solver = fairir([[0.9] * 3], [2], thresh=1.9)
    solver.find_ms = lambda: 1.9
    rounds = count_rounds(solver)

    assert solver.solve().sum() == 2
    assert rounds.call_count == 2
    assert solver.makespan == pytest.approx(0.9 * 1.9)


def test_solvers_fairir_infeasible_makespan_decreases_only_as_needed():
    """
    Purpose: 1.8 is the highest makespan that two reviewers can reach.
    """
    solver = fairir([[0.9] * 3], [2], thresh=1.9)

    solver.solve()

    assert solver.makespan == pytest.approx(1.8)


def test_solvers_fairir_paper_with_0_demand_keeps_fairness():
    """
    Purpose: A paper that needs no reviewers must not make every makespan
    infeasible, which would drop the fairness of the others.
    """
    solver = fairir([[1, 0.5], [0.5, 0.1], [0.5, 0.5]], [1, 1, 0])

    assert solver.solve().tolist() == [[0, 1], [1, 0], [0, 0]]


def test_solvers_fairir_solves_only_the_papers_that_stall_exactly():
    """
    Purpose: The other papers are added only when they are needed.
    """
    solver = solver_with_locked_paper()
    solver._exact_model = Mock(wraps=solver._exact_model)

    solver.solve()

    papers = [call.args[0] for call in solver._exact_model.call_args_list]
    assert papers == [{0}, {0, 1}]


def test_solvers_fairir_no_demand():
    """
    Purpose: A match whose papers need no reviewers has no assignments.
    """
    assert fairir([[0.9, 0.5]], [0]).solve().tolist() == [[0, 0]]
