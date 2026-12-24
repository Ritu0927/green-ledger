from collections import defaultdict
from enum import StrEnum


class Edge(StrEnum):
    owns = "owns"
    version = "version"
    asset = "asset"
    produces = "produces"
    region = "region"
    decides = "decides"
    contributes = "contributes"
    supports = "supports"
    replaces = "replaces"
    duplicate = "duplicate"
    concerns = "concerns"
    run = "run"
    accepts = "accepts"


class Graph:
    def __init__(self):
        self.nodes = set()
        self.edges = set()

    def trace(self, node, upstream=True):
        if node not in self.nodes:
            raise ValueError("orphan")
        index = defaultdict(set)
        for a, t, b in self.edges:
            index[b if upstream else a].add(a if upstream else b)
        found = set()
        todo = [node]
        while todo:
            for child in index[todo.pop()] - found:
                found.add(child)
                todo.append(child)
        return sorted(found)

    def connect(self, a, t, b):
        if not isinstance(t, Edge) or b not in self.nodes or a not in self.nodes:
            raise ValueError("orphan")
        if a == b or a in self.trace(b, False):
            raise ValueError("cycle")
        self.edges.add((a, t, b))


def graph(s, result):
    g = Graph()

    def edge(a, t, b):
        g.nodes.update([a, b])
        g.connect(a, t, b)

    from .versions import documents

    for doc in documents(s, result):
        edge("eng:" + s.scope.id, Edge.owns, "doc:" + doc.id)
        for version in doc.versions:
            edge("doc:" + doc.id, Edge.version, "v:" + version.id)
            for asset in version.assets:
                if asset != version.id:
                    edge("doc:" + doc.id, Edge.asset, "v:" + asset)
                edge("v:" + asset, Edge.asset, "asset:" + asset)
    for old, new in result["parent"].items():
        edge(
            "v:" + old,
            Edge.replaces if result["state"][old] == "superseded" else Edge.duplicate,
            "v:" + new,
        )
    for oid, (run, key, o) in s.observations.items():
        edge("asset:" + key[0], Edge.run, "run:" + run)
        edge("run:" + run, Edge.produces, "obs:" + oid)
        if o.bounding_box:
            edge("region:" + oid, Edge.region, "obs:" + oid)
    for k, e in s.accepted.items():
        edge("obs:" + e.payload.observation, Edge.decides, "decision:" + e.id)
        edge("decision:" + e.id, Edge.accepts, "accepted:" + e.id)
    for line, total in result["lines"].items():
        for c in total.entries:
            if c.status != "included":
                continue
            oid = c.observation
            if oid not in s.observations or s.observations[oid][1] != (
                c.version,
                c.field,
            ):
                raise ValueError("orphan contribution")
            origin = "accepted:" + c.accepted_by if c.accepted_by else "obs:" + oid
            edge(origin, Edge.contributes, "sum:" + line)
            edge("sum:" + line, Edge.supports, "return:" + line)
    for task in result["issues"].values():
        for ref in task.evidence:
            for prefix in ("obs:", "v:", "decision:", "return:"):
                if prefix + ref in g.nodes:
                    edge(prefix + ref, Edge.concerns, "issue:" + task.key)
    return g
