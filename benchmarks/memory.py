"""
Measures the memory a matching job takes to load and encode its scores, with a
fake API that returns generated edges:

    python benchmarks/memory.py --papers 3000 --reviewers 3500 --coverage 0.1

Memory grows with papers x reviewers, and the solvers add their own on top.
"""

import argparse
import random
import resource
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tests")]

from matcher.encoder import Encoder  # noqa: E402
from matcher.service.openreview_interface import (  # noqa: E402
    ConfigNoteInterfaceV1,
)
from test_interface_matrices import (  # noqa: E402
    AFFINITY,
    CONFLICT,
    FakeClient,
)

RECOMMENDATION = "Venue/Reviewers/-/Recommendation"
MAXRSS_UNIT = 1 if sys.platform == "darwin" else 1024


def peak_gib():
    peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss
    return peak * MAXRSS_UNIT / 2**30


def parse_args():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--papers", type=int, default=3000)
    parser.add_argument("--reviewers", type=int, default=3500)
    parser.add_argument(
        "--coverage",
        type=float,
        default=0.1,
        help="fraction of the reviewers with an affinity score for a paper",
    )
    parser.add_argument(
        "--with-costs",
        action="store_true",
        help="also build the costs, which the Fair* solvers do not use",
    )
    return parser.parse_args()


def main():
    args = parse_args()
    coverage = {
        AFFINITY: args.coverage,
        RECOMMENDATION: args.coverage / 10,
        CONFLICT: 0.01,
    }

    def edges(invitation, paper):
        rng = random.Random(invitation + paper)
        count = int(coverage[invitation] * args.reviewers)
        return [
            {
                "head": str(paper),
                "tail": "~Reviewer{}".format(reviewer),
                "weight": -1 if invitation == CONFLICT else rng.random(),
            }
            for reviewer in rng.sample(range(args.reviewers), count)
        ]

    client = FakeClient(
        ["paper{}".format(i) for i in range(args.papers)],
        ["~Reviewer{}".format(i) for i in range(args.reviewers)],
        edges,
        {AFFINITY: {"weight": 1}, RECOMMENDATION: {"weight": 1}},
    )
    interface = ConfigNoteInterfaceV1(client, "config")
    interface._papers = client.papers

    start = peak_gib()
    encoder = Encoder(
        interface.reviewers,
        interface.papers,
        interface.constraints,
        interface.scores_by_type,
        interface.weight_by_type,
        probability_limits=interface.probability_limits,
    )
    if args.with_costs:
        encoder.cost_matrix

    pairs = args.papers * args.reviewers
    used = peak_gib() - start
    print(
        "{} x {}, coverage {}: peak {:.2f} GiB over a {:.2f} GiB start, "
        "{:.1f} bytes per pair".format(
            args.papers,
            args.reviewers,
            args.coverage,
            used,
            start,
            used * 2**30 / pairs,
        )
    )


if __name__ == "__main__":
    main()
