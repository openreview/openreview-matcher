import numpy as np
import time
import uuid
import logging
import math
import json
import psutil
from .core import SolverException

from .basic_gurobi import Basic
from gurobipy import *
from scipy import sparse
from itertools import product

# Gurobi returns whole assignments with small errors such as 0.9999999.
INTEGRALITY_TOLERANCE = 1e-6

# Variables that the exact model can have, to keep its memory near 1 GB.
MAX_EXACT_VARIABLES = 1_000_000

# Seconds that Gurobi can spend on each exact model.
EXACT_TIME_LIMIT = 600

# Score that the exact model gives up to bring a paper 1 closer to the makespan.
SHORTFALL_PENALTY = 100

MAX_ROUNDS = 50
MAKESPAN_BACKOFF = 0.1

NO_SOLUTION_MESSAGE = (
    "Solver could not find a solution. Try (1) increasing max papers "
    "(2) adding more reviewers or (3) using only more recent history for "
    "computing conflicts in the Paper Matching Setup to reduce conflicts."
)


def snap(value):
    """Return the nearest integer when the value is within the tolerance."""
    nearest = round(value)
    return nearest if abs(value - nearest) <= INTEGRALITY_TOLERANCE else value


class FairIR(Basic):
    """Fair paper matcher via iterative relaxation.

    """

    def __init__(
        self,
        minimums,
        maximums,
        demands,
        encoder,
        thresh=0.0,
        ##thresh=0.005, ## default value for NeurIPS
        allow_zero_score_assignments=False,
        logger=logging.getLogger(__name__)
        ):
        """Initialize.

        Args:
            loads (maximums) - a list of integers specifying the maximum number of papers
                  for each reviewer.
            loads_lb (minimums) - a list of ints specifying the minimum number of papers
                  for each reviewer.
            coverages (demands) - a list of integers specifying the number of reviews per
                 paper.
            weights (stored in encoder) - the affinity matrix (np.array) of papers to reviewers.
                   Rows correspond to reviewers and columns correspond to
                   papers.

            Returns:
                initialized makespan matcher.
        """

        # TODO: To allow zero score assignment, add small epsilon to all zero valued entries to avoid loss of data
        #     : during sparsification

        conflict_sims = encoder.constraint_matrix.T * (encoder.constraint_matrix <= -1).T ## -1 where constraints are -1, 0 else
        forced_matrix = (encoder.constraint_matrix >= 1).T ## 1 where constraints are 1, 0 else
        allowed_sims = encoder.aggregate_score_matrix.transpose() * (encoder.constraint_matrix >= 0).T ## unconstrained sims
        #weights = conflict_sims + allowed_sims ## R x P ## TODO: sparsify weights, build set of sparse tuples? group by paper?
        weights = allowed_sims

        # Sparsify weights
        sparse_weights = sparse.coo_matrix(weights)
        zero_weights = not np.any(weights)

        if not zero_weights:
            reviewer_idxs = sparse_weights.row
            paper_idxs = sparse_weights.col
        else:
            reviewer_idxs, paper_idxs = [], []
            for t in list(product(range(np.size(weights, axis=0)), range(np.size(weights, axis=1)))):
                reviewer_idxs.append(t[0])
                paper_idxs.append(t[1])

        self.papers_by_reviewer = {r: [] for r in reviewer_idxs}
        self.reviewers_by_paper = {p: [] for p in paper_idxs}
        self.rp_to_lp_idx = {r: {} for r in reviewer_idxs}
        for r, p in zip(reviewer_idxs, paper_idxs):
            self.papers_by_reviewer[r].append(p)
            self.reviewers_by_paper[p].append(r)

        self.logger = logger
        self.n_rev = np.size(weights, axis=0)
        self.n_pap = np.size(weights, axis=1)
        self.solved = False
        self.loads = maximums
        self.loads_lb = minimums
        self.coverages = demands
        self.allow_zero_score_assignments = allow_zero_score_assignments
        self.weights = weights
        self.attr_constraints = encoder.attribute_constraints
        # Example attr_constraints schema
        '''
        [{
            'name': 'Seniority',
            'bound': 1,
            'comparator': '>=',
            'members': [reviewer_indicies]
        }]
        '''

        # Build set of forced tuples (r, p)
        forced_list = []
        for r in self.papers_by_reviewer.keys():
            for p in self.papers_by_reviewer[r]:
                if forced_matrix[r, p] == 1:
                    forced_list.append(
                        (r, p)
                    )

        if not self.allow_zero_score_assignments:
            # Find reviewers with no non-zero affinity edges after constraints are applied and remove their load_lb
            bad_affinity_reviewers = np.where(
                np.all(
                    (encoder.aggregate_score_matrix.T * (encoder.constraint_matrix == 0).T)
                    == 0,
                    axis=1,
                )
            )[0]
            self.logger.debug(
                "Setting minimum load for {} reviewers to 0 "
                "because they do not have known affinity with any paper".format(
                    len(bad_affinity_reviewers)
                )
            )
            for rev_id in bad_affinity_reviewers:
                self.loads_lb[rev_id] = 0

        self._log_and_profile('Setting up model')
        self.id = uuid.uuid4()
        self.m = Model("%s : FairIR" % str(self.id))
        self.m.setParam('Threads', 50)
        self.makespan = thresh
        self.solution = None

        self.m.setParam('OutputFlag', 0)

        self.load_ub_name = 'lib'
        self.load_lb_name = 'llb'
        self.cov_name = 'cov'
        self.ms_constr_prefix = 'ms'
        self.round_constr_prefix = 'round'

        # primal variables
        start = time.time()
        self.lp_vars = []
        self.r_to_lp_idx = {}
        for rev_idx, i in enumerate(self.papers_by_reviewer.keys()):
            self.lp_vars.append([])
            papers = self.papers_by_reviewer[i]
            self.r_to_lp_idx[i] = rev_idx
            for idx, j in enumerate(papers):
                self.rp_to_lp_idx[i][j] = idx
                self.lp_vars[rev_idx].append(self.m.addVar(ub=1.0,
                                                     name=self.var_name(i, j)))
        self.m.update()
        self._log_and_profile('#info FairIR:Time to add vars %s' % (time.time() - start))

        start = time.time()
        # set the objective
        obj = LinExpr()
        for rev_idx, i in enumerate(self.papers_by_reviewer.keys()):
            papers = self.papers_by_reviewer[i]
            for paper_idx, j in enumerate(papers):
                obj += self.weights[i][j] * self.lp_vars[rev_idx][paper_idx]
        self.m.setObjective(obj, GRB.MAXIMIZE)
        self._log_and_profile('#info FairIR:Time to set obj %s' % (time.time() - start))

        start = time.time()
        # load upper bound constraints.
        for r_idx, r in enumerate(self.papers_by_reviewer.keys()):
            load = self.loads[r]
            self.m.addConstr(sum(self.lp_vars[r_idx]) <= load,
                             self.lub_constr_name(r))

        # load load bound constraints.
        if self.loads_lb is not None:
            for r_idx, r in enumerate(self.papers_by_reviewer.keys()):
                load = self.loads_lb[r]
                self.m.addConstr(sum(self.lp_vars[r_idx]) >= load,
                                 self.llb_constr_name(r))

        # coverage constraints.
        for p, cov in enumerate(self.coverages):
            reviewers = self.reviewers_by_paper[p]
            self.m.addConstr(sum([self.lp_vars[self.r_to_lp_idx[i]][self._paper_number_to_lp_idx(i, p)]
                                  for i in reviewers]) == cov,
                             self.cov_constr_name(p))

        self._log_and_profile('#info FairIR:Time to set loads and coverage %s' % (time.time() - start))

        # forced assignment constraints.
        for forced in forced_list:
            reviewer, paper = forced[0], forced[1]
            self.fix_assignment(self.r_to_lp_idx[reviewer], self._paper_number_to_lp_idx(reviewer, paper), 1)

        # attribute constraints.
        if self.attr_constraints is not None:
            self._log_and_profile(f"Attribute constraints detected")
            for constraint_dict in self.attr_constraints:
                constraint_start = time.time()
                name, bound, comparator, members = constraint_dict['name'], constraint_dict['bound'], constraint_dict['comparator'], constraint_dict['members']
                for p in range(self.n_pap):
                    reviewers = self.reviewers_by_paper[p]
                    overlap = set(reviewers).intersection(set(members))

                    # Check number of forced assignments and adjust bounds
                    num_forced = 0
                    for forced in forced_list:
                        if p == forced[1]:
                            num_forced += 1

                    remaining_demand = self.coverages[p] - num_forced

                    if comparator == '==':
                        adj_bound = bound if remaining_demand >= bound else remaining_demand
                        self.m.addConstr(sum([self.lp_vars[self.r_to_lp_idx[i]][self._paper_number_to_lp_idx(i, p)]
                                    for i in overlap]) == adj_bound,
                                    self.attr_constr_name(name, p))
                    elif comparator == '>=':
                        adj_bound = bound if remaining_demand >= bound else remaining_demand
                        self.m.addConstr(sum([self.lp_vars[self.r_to_lp_idx[i]][self._paper_number_to_lp_idx(i, p)]
                                    for i in overlap]) >= adj_bound,
                                    self.attr_constr_name(name, p))
                    elif comparator == '<=':
                        adj_bound = bound if num_forced <= bound else min(bound + num_forced, self.coverages[p])
                        self.m.addConstr(sum([self.lp_vars[self.r_to_lp_idx[i]][self._paper_number_to_lp_idx(i, p)]
                                    for i in overlap]) <= adj_bound,
                                    self.attr_constr_name(name, p))
                # self._log_and_profile(f"Time to add {len(members)} {name} constraints: {time.time() - constraint_start}")

                ## Don't call it for every consraint iteration
                ## self.m.update()

        # makespan constraints.
        self.makespan_constraints = {
            p: self.m.addConstr(
                quicksum(self._paper_var(i, p) * self.weights[i][p] for i in self.reviewers_by_paper[p]) >= self.makespan,
                self.ms_constr_name(p))
            for p in range(self.n_pap)
        }
        self.m.update()
        self._log_and_profile('#info FairIR:Time to add all constraints %s' % (time.time() - start))

        self.forced = set(forced_list)

    def _paper_var(self, reviewer, paper):
        return self.lp_vars[self.r_to_lp_idx[reviewer]][self._paper_number_to_lp_idx(reviewer, paper)]

    def _paper_number_to_lp_idx(self, rev_num, paper_num):
        papers = self.papers_by_reviewer[rev_num]
        try:
            return self.rp_to_lp_idx[rev_num][paper_num]
        except:
            raise SolverException(f"No score between paper {paper_num} and reviewer {rev_num}")

    def _log_and_profile(self, log_message=""):
        conv = 1e9
        vmem = psutil.virtual_memory()
        smem = psutil.swap_memory()
        self.logger.debug(f"{log_message} | Memory: {vmem.used/conv:.2f}/{vmem.available/conv:.2f}={vmem.percent}% | Swap Memory: {smem.used/conv:.2f}/{smem.total/conv:.2f}={smem.percent}%")

    def _validate_input_range(self):
        """Validate if demand is in the range of min supply and max supply"""
        self._log_and_profile("Checking if demand is in range")

        min_supply = sum(self.loads_lb)
        max_supply = sum(self.loads)
        demand = sum(self.coverages)

        self._log_and_profile(
            "Total demand is ({}), min review supply is ({}), and max review supply is ({})".format(
                demand, min_supply, max_supply
            )
        )

        if demand > max_supply or demand < min_supply:
            raise SolverException(
                "Review demand ({}) must be between the min review supply is ({}) and max review supply is ({}).".format(
                    demand, min_supply, max_supply
                ) + " Try (1) decreasing min papers (2) increasing max papers or (3) finding more reviewers"
            )

        self._log_and_profile("Finished checking graph inputs")

    def attr_constr_name(self, n, p):
        """Name of the makespan constraint for paper p."""
        return '%s%s' % (n, p)

    def ms_constr_name(self, p):
        """Name of the makespan constraint for paper p."""
        return '%s%s' % (self.ms_constr_prefix, p)

    def lub_constr_name(self, r):
        """Name of load upper bound constraint for reviewer r."""
        return '%s%s' % (self.load_ub_name, r)

    def llb_constr_name(self, r):
        """Name of load lower bound constraint for reviewer r."""
        return '%s%s' % (self.load_lb_name, r)

    def cov_constr_name(self, p):
        """Name of coverage constraint for paper p."""
        return '%s%s' % (self.cov_name, p)

    def change_makespan(self, new_makespan):
        """Change the makespan of the papers that still have a makespan constraint.

        Args:
            new_makespan - the new makespan. 0 drops all the constraints.
        """
        self._log_and_profile('#info FairIR:CHANGE_MAKESPAN call')
        self.makespan = new_makespan
        if new_makespan != 0.0:
            for constraint in self.makespan_constraints.values():
                constraint.RHS = new_makespan
        else:
            for constraint in self.makespan_constraints.values():
                self.m.remove(constraint)
            self.makespan_constraints = {}
        self.m.update()
        self._log_and_profile('#info RETURN FairIR:CHANGE_MAKESPAN call')

    def fix_assignment(self, i, j, val):
        """Round the variable x_ij to val."""
        self.lp_vars[i][j].ub = val
        self.lp_vars[i][j].lb = val
        
    def fix_assignment_to_one_with_constraints(self, i, j, integral_assignments):
        """Round the variable x_ij to 1 if the attribute constraints are obeyed : i - reviewer, j - paper"""
        # NOTE
        ## FIRST check integral assignments only - these should correspond to the true assignments
        ## SECOND check lb == 1 or ub == 0 to check for assignments
        if self.attr_constraints is not None:
            for constraint_dict in self.attr_constraints:
                bound, comparator, members =  constraint_dict['bound'], constraint_dict['comparator'], constraint_dict['members']
                s = sum([integral_assignments[k][j] for k in members]) + 1 ## s = current total + 1 more assignment

                # If leq constraint and adding 1 does not violate the bound, fix assignment
                if comparator == '<=' and s < bound:
                    self.fix_assignment(i, j, 1.0)
                    integral_assignments[i][j] = 1.0
        else:
            self.fix_assignment(i, j, 1.0)
            integral_assignments[i][j] = 1.0

    def fix_assignment_to_zero_with_constraints(self, i, j, integral_assignments):
        """Round the variable x_ij to 1 if the attribute constraints are obeyed : i - reviewer, j - paper"""
        # NOTE
        ## FIRST check integral assignments only - these should correspond to the true assignments
        ## SECOND check lb == 1 or ub == 0 to check for assignments
        if self.attr_constraints is not None:
            for constraint_dict in self.attr_constraints:
                bound, comparator, members =  constraint_dict['bound'], constraint_dict['comparator'], constraint_dict['members']
                s = sum([integral_assignments[k][j] for k in members]) + 1 ## s = current total + 1 more assignment

                # If geq or eq constraint and the bound is already satisfied, allow assignment to be 0
                if (comparator == '==' or comparator == '>=') and s >= bound:
                    self.fix_assignment(i, j, 0.0)
                    integral_assignments[i][j] = 0.0
        else:
            self.fix_assignment(i, j, 0.0)
            integral_assignments[i][j] = 0.0

    def find_ms(self):
        self._log_and_profile('#info FairIR:FIND_MS call')
        """Find an the highest possible makespan.

        Perform a binary search on the makespan value. Each time, solve the
        makespan LP without the integrality constraint. If we can find a
        fractional value to one of these LPs, then we can round it.

        Args:
            None

        Return:
            Highest feasible makespan value found.
        """
        mn = 0.0
        mx = np.max(self.weights) * np.max(self.coverages)
        ms = mx
        best = None
        self.change_makespan(ms)
        start = time.time()
        self.m.optimize()
        self._log_and_profile('#info FairIR:Time to solve %s' % (time.time() - start))
        for i in range(10):
            self._log_and_profile('#info FairIR:ITERATION %s ms %s' % (i, ms))
            if self.m.status == GRB.INFEASIBLE:
                mx = ms
                ms -= (ms - mn) / 2.0
            else:
                assert(best is None or ms >= best)
                assert(self.m.status == GRB.OPTIMAL)
                best = ms
                mn = ms
                ms += (mx - ms) / 2.0
            self.change_makespan(ms)
            start = time.time()
            self.m.optimize()
            self._log_and_profile('#info FairIR:Time to solve %s' % (time.time() - start))
        self._log_and_profile(f'#info RETURN FairIR:FIND_MS call ms={best}')

        if best is None:
            return 0.0
        else:
            return best

    def solve(self):
        self._log_and_profile('#info FairIR:SOLVE call')
        """Find a makespan and solve the ILP.

        Run a binary search to find an appropriate makespan and then solve the
        ILP. If solved optimally or suboptimally then save the solution.

        Args:
            mn - the minimum feasible makespan (optional).
            mx - the maximum possible makespan( optional).
            itr - the number of iterations of binary search for the makespan.
            log_file - the string path to the log file.

        Returns:
            The solution as a matrix.
        """
        self._validate_input_range()
        if self.makespan <= 0:
            self._log_and_profile('#info FairIR: searching for fairness threshold')
            ms = self.find_ms()
        else:
            self._log_and_profile('#info FairIR: config fairness threshold: %s' % self.makespan)
            ms = self.makespan
        self.change_makespan(ms)
        integral_assignments = self.round_fraction_iteration()
        self.solution = np.empty(integral_assignments.shape)
        np.equal(integral_assignments, 1, out=self.solution)
        self.solved = True

        self._log_and_profile('#info RETURN FairIR:SOLVE call')
        return self.solution.transpose()

    def lp_values(self):
        """Return the value of every LP variable, in the order of lp_vars."""
        return self.m.getAttr('X')

    def round_fractional(self, integral_assignments, count=0):
        """Solve the relaxed LP and lock the variables that are integral.

        Papers with 2 or 3 fractional assignments also lose their makespan
        constraint, because it can be what keeps them fractional.

        Args:
            integral_assignments - np.array of revs x paps (initially -1),
                updated with the solution.
            count - (int) to keep track of the number of calls to this function.

        Returns:
            The papers with fractional assignments and whether the next call
            can make progress, or None if the LP is infeasible.
        """
        self._log_and_profile('#info FairIR:ROUND_FRACTIONAL call: %s' % count)
        start = time.time()
        self.m.optimize()

        self._log_and_profile('#info FairIR:Time to solve %s' % (time.time() - start))

        if self.m.status != GRB.OPTIMAL and self.m.status != GRB.SUBOPTIMAL:
            return None

        values = iter(self.lp_values())
        fractional_by_paper = {}
        fixed = 0

        for rev_idx, i in enumerate(self.papers_by_reviewer.keys()):
            for paper_idx, j in enumerate(self.papers_by_reviewer[i]):
                value = snap(next(values))
                if value != 0 and value != 1:
                    fractional_by_paper.setdefault(j, []).append((i, value))
                    integral_assignments[i][j] = value
                elif integral_assignments[i][j] != value:
                    self.fix_assignment(rev_idx, paper_idx, value)
                    integral_assignments[i][j] = value
                    fixed += 1

        frac = sum(len(values) for values in fractional_by_paper.values())
        self._log_and_profile(f'#info FairIR:ROUND_FRACTIONAL END O(RP) loop\nfixed={fixed}, frac={frac}')

        relaxed = [
            paper for paper, values in fractional_by_paper.items()
            if len(values) in (2, 3) and paper in self.makespan_constraints
        ]
        self._log_and_profile(f'#info FairIR:ROUND_FRACTIONAL Relaxing local fairness n_papers={len(relaxed)}')
        for paper in relaxed:
            self.m.remove(self.makespan_constraints.pop(paper))
        self.m.update()

        self._log_and_profile('#info RETURN FairIR:ROUND_FRACTIONAL call')
        return fractional_by_paper, bool(fixed or relaxed)

    def round_fraction_iteration(self):
        """Round the LP solution until every assignment is integral.

        Returns:
            np.array of revs x paps where 1 is an assignment.
        """
        integral_assignments = np.full((self.n_rev, self.n_pap), -1, dtype=np.float16)
        demand = sum(self.coverages)
        fractional_by_paper = {}
        for count in range(MAX_ROUNDS):
            result = self.round_fractional(integral_assignments, count)
            if result is None:
                if self.makespan <= 0:
                    self._write_infeasible_constraints()
                    raise SolverException(NO_SOLUTION_MESSAGE)
                infeasible_makespan = self.makespan
                self.change_makespan(min(self.find_ms(), (1 - MAKESPAN_BACKOFF) * infeasible_makespan))
                self._log_and_profile(f"#info INFEASIBLE RELAXING FAIRNESS {infeasible_makespan} -> {self.makespan} on {len(self.makespan_constraints)} Papers")
                continue

            fractional_by_paper, can_progress = result
            num_assigned = np.count_nonzero(integral_assignments == 1)
            self._log_and_profile(f"#info PROGRESS {num_assigned}/{demand}={num_assigned/demand:.2f}")
            if not fractional_by_paper:
                return integral_assignments
            if not can_progress:
                if self._num_vars(fractional_by_paper) <= MAX_EXACT_VARIABLES or not self.makespan_constraints:
                    break
                ms = (1 - MAKESPAN_BACKOFF) * self.makespan
                self._log_and_profile(f"#info PROGRESS STALLED RELAXING FAIRNESS {self.makespan} -> {ms} on {len(self.makespan_constraints)} Papers")
                self.change_makespan(ms)

        self._log_and_profile(f"#info PROGRESS STALLED on {len(fractional_by_paper)} papers, (reviewer, value) by paper for the first 100: {dict(list(fractional_by_paper.items())[:100])}")
        self.solve_exactly(set(fractional_by_paper), integral_assignments)
        return integral_assignments

    def _write_infeasible_constraints(self):
        if self.m.NumVars > MAX_EXACT_VARIABLES:
            return
        try:
            self.m.computeIIS()
            self.m.write("model.ilp")
            self._log_and_profile('#info FairIR: The program is infeasible - check the model.ilp file for the problematic constraints.')
        except GurobiError as error:
            self._log_and_profile(f'#info FairIR: The program is infeasible, and its constraints could not be written: {error}')

    def _num_vars(self, papers):
        return sum(len(self.reviewers_by_paper[p]) for p in papers)

    def solve_exactly(self, papers, integral_assignments):
        """Solve some papers as an integer program, keeping the others locked.

        Overlapping attribute constraints can make a fractional solution
        optimal however much fairness is relaxed. If the papers have no
        integral solution, papers that share reviewers with them are added.

        Args:
            papers - set of papers to solve.
            integral_assignments - np.array of revs x paps, updated with the
                solution.
        """
        while papers:
            num_vars = self._num_vars(papers)
            self._log_and_profile(f'#info FairIR:SOLVE_EXACTLY papers={len(papers)} variables={num_vars} makespan={self.makespan}')
            if num_vars > MAX_EXACT_VARIABLES:
                raise RuntimeError("Solver stalled on too many papers to solve them exactly")
            model, exact_vars = self._exact_model(papers, integral_assignments)
            model.optimize()
            self._log_and_profile(f'#info RETURN FairIR:SOLVE_EXACTLY status={model.Status} solutions={model.SolCount}')
            if model.SolCount > 0:
                for (i, p), var in exact_vars.items():
                    integral_assignments[i][p] = round(var.X)
                return
            if model.Status == GRB.TIME_LIMIT:
                raise RuntimeError("Solver ran out of time solving the papers that stalled")
            del model, exact_vars
            papers = self._add_neighbors(papers, integral_assignments)
        raise SolverException(NO_SOLUTION_MESSAGE)

    def _add_neighbors(self, papers, integral_assignments):
        """Return up to twice as many papers, or an empty set if no other paper shares their reviewers.

        The papers assigned to the reviewers go first: they can free a
        reviewer. The others can only take one who needs a minimum load.
        """
        reviewers = sorted({i for p in papers for i in self.reviewers_by_paper[p]})
        neighbors = {
            p: None for i in reviewers
            for p in np.flatnonzero(integral_assignments[i] == 1).tolist()
        }
        for i in reviewers:
            neighbors.update(dict.fromkeys(self.papers_by_reviewer[i]))
        neighbors = [p for p in neighbors if p not in papers]
        if not neighbors:
            return set()

        num_vars = self._num_vars(papers)
        added = set()
        for p in neighbors:
            num_vars += len(self.reviewers_by_paper[p])
            if len(added) == len(papers) or (added and num_vars > MAX_EXACT_VARIABLES):
                break
            added.add(p)
        return papers | added

    def _exact_model(self, papers, integral_assignments):
        """Return an integer model of the papers and its variables by (reviewer, paper)."""
        model = Model()
        model.setParam('OutputFlag', 0)
        model.setParam('TimeLimit', EXACT_TIME_LIMIT)
        # The penalties make the objective large compared with the scores.
        model.setParam('MIPGap', 1e-6)
        model.ModelSense = GRB.MAXIMIZE
        exact_vars = {
            (i, p): model.addVar(vtype=GRB.BINARY, lb=float((i, p) in self.forced), obj=self.weights[i, p])
            for p in papers for i in self.reviewers_by_paper[p]
        }

        constraints, left_sides, bounds = {}, {}, {}
        for (i, p), var in exact_vars.items():
            for constraint, coefficient in self._constraints_of(i, p):
                index = constraint.index
                if index not in constraints:
                    constraints[index] = constraint
                    left_sides[index] = LinExpr()
                    bounds[index] = constraint.RHS
                left_sides[index].addTerms(coefficient, var)
        for p in papers:
            if p in self.makespan_constraints:
                del constraints[self.makespan_constraints[p].index]

        for i in {i for i, _ in exact_vars}:
            for p in np.flatnonzero(integral_assignments[i] == 1).tolist():
                if p not in papers:
                    for constraint, coefficient in self._constraints_of(i, p):
                        if constraint.index in constraints:
                            bounds[constraint.index] -= coefficient

        for index, constraint in constraints.items():
            model.addLConstr(left_sides[index], constraint.Sense, bounds[index])

        if self.makespan > 0:
            for p in papers:
                score = quicksum(self.weights[i, p] * exact_vars[i, p] for i in self.reviewers_by_paper[p])
                shortfall = model.addVar(obj=-SHORTFALL_PENALTY)
                model.addConstr(score + shortfall >= self.makespan)
        return model, exact_vars

    def _constraints_of(self, reviewer, paper):
        """Return the constraints of the LP that a pair is in, with its coefficients."""
        column = self.m.getCol(self._paper_var(reviewer, paper))
        return [(column.getConstr(k), column.getCoeff(k)) for k in range(column.size())]
