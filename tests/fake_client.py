"""
An OpenReview API 2 client with generated data, for the interface tests and
benchmarks/memory.py.
"""

from types import SimpleNamespace

from matcher.service.openreview_interface import ConfigNoteInterfaceV2

PAPERS_INVITATION = "Venue/-/Submission"
AFFINITY = "Venue/Reviewers/-/Affinity_Score"
BID = "Venue/Reviewers/-/Bid"
RECOMMENDATION = "Venue/Reviewers/-/Recommendation"
CONFLICT = "Venue/Reviewers/-/Conflict"


class FakeClient:
    def __init__(self, papers, reviewers, edges, scores_specification):
        self.papers = papers
        self.reviewers = reviewers
        self.edges = edges
        self.requested_invitations = []
        self.config_note = SimpleNamespace(
            id="config",
            domain="Venue",
            signatures=["Venue"],
            content={
                field: {"value": value}
                for field, value in {
                    "title": "test",
                    "match_group": "Venue/Reviewers",
                    "paper_invitation": PAPERS_INVITATION,
                    "assignment_invitation": "assignment",
                    "aggregate_score_invitation": "aggregate",
                    "conflicts_invitation": CONFLICT,
                    "alternates": 1,
                    "scores_specification": scores_specification,
                }.items()
            },
        )

    def get_note(self, id):
        return self.config_note

    def get_invitation(self, id):
        return SimpleNamespace(id=id)

    def get_group(self, id):
        return SimpleNamespace(id=id, members=self.reviewers)

    def get_all_notes(self, invitation, domain):
        return [
            SimpleNamespace(id=paper, number=number, content={})
            for number, paper in enumerate(self.papers)
        ]

    def get_grouped_edges(
        self, invitation, head, groupby, domain, select="tail"
    ):
        self.requested_invitations.append(invitation)
        edges = self.edges(invitation, head)
        if edges is None:
            return []
        group = {"id": {"head": head}}
        if edges:
            fields = select.split(",")
            group["values"] = [
                {field: edge[field] for field in fields if field in edge}
                for edge in edges
            ]
        return [group]


def make_interface(edges, scores_specification=None, papers=2, reviewers=3):
    """
    Return an interface whose papers are paper0, paper1... and reviewers are
    ~Reviewer0, ~Reviewer1... `edges` is a function of an invitation and a
    paper, or a dict keyed by both. Without edges for a paper the API returns
    no group, and an empty list stands for a group without values.
    """
    client = FakeClient(
        ["paper{}".format(i) for i in range(papers)],
        ["~Reviewer{}".format(i) for i in range(reviewers)],
        edges if callable(edges) else lambda *key: edges.get(key),
        scores_specification or {AFFINITY: {"weight": 1}},
    )
    return ConfigNoteInterfaceV2(client, "config")


def edge(head, reviewer, **values):
    return {"head": head, "tail": reviewer, **values}
