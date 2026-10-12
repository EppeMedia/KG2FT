import graphviz
from kg2ft.Utils import flat_map, trim_label
from kg2ft.FaultTree import ORNode, ANDNode, Node as FTNode, BasicEventNode, ExternalTreeNode

class Node:

    def __init__(self, uri: str, node_attributes: dict = None):
        self.uri = uri
        self.node_attributes = node_attributes

    def __eq__(self, other: 'Node') -> bool:
        return self.uri == other.uri

    def __hash__(self) -> int:
        return hash(self.uri)

    def __str__(self) -> str:
        return self.uri

class DAG:

    def __init__(self, name: str = 'DAG'):
        self.name = name
        self.edges = dict()
        self.edge_attributes = dict() # Key is tuple (head, tail), value is dict of edge attributes. Arbitrary superset of Graphviz edge attributes. I.e. { (n1, n2) -> { "label" -> "my_edge_label", "my_attr" -> "red" } }

    def add_edge(self, from_node: Node, to_node: Node, edge_attributes: dict = None):

        if from_node in self.edges:
            self.edges[from_node].add(to_node)
        else:
            self.edges[from_node] = { to_node }

        if edge_attributes is not None:
            self.edge_attributes[(from_node, to_node)] = edge_attributes

    # Returns the set of nodes that do not have any incoming edges
    def findTops(self) -> { Node }:

        heads = set(self.edges.keys())
        tails = flat_map(lambda tails: set(tails), self.edges.values())

        return set(heads.difference(tails))

    def findNode(self, uri: str) -> [Node]:

        for head in self.edges:
            if head.uri == uri:
                return head
            for tail in self.edges[head]:
                if tail.uri == uri:
                    return tail

        if uri.startswith('http'):
            return self.findNode(uri.replace('http://', ''))

        return None

    # Returns the set of nodes that can be reached from the given node
    def findReachable(self, node: Node) -> { Node }:

        reachable = set()
        stack = [node]

        while stack:
            for tail in self.edges.get(stack.pop(), ()):
                if tail not in reachable:
                    reachable.add(tail)
                    stack.append(tail)

        return reachable

    # recursively build the FT
    # shared: pass {"gates": {}, "reachable": {}} to build every repeated subtree only once (compact mode)
    def buildFT(self, parent: FTNode, node: Node, redundancy_dag: "DAG", path: [Node], edge_attributes: dict = None, shared: dict = None):

        # check for cycles
        if node in path:
            # print(f'Cycle detected at {node}! Breaking...')
            be_uid = f'{parent.getUID()}-{node.uri}--cycle'
            # be_label = f'{parent.get_pretty_name()}-{node.uri}\nCycle'
            be_label = f'{trim_label(node.uri)}--cycle'
            ExternalTreeNode(be_uid, be_label, parent=parent)
            return

        # compact mode
        if shared is not None:
            if node not in shared["reachable"]:
                shared["reachable"][node] = self.findReachable(node)
            shared_key = (node, path[-1] if path else None, frozenset(shared["reachable"][node].intersection(path)))
            if shared_key in shared["gates"]:
                parent.addChild(shared["gates"][shared_key])
                return

        path.append(node)

        # if node in self.edges:

        # generate OR gate
        parent_uri = f"-{parent.getUID()}" if parent is not None else ""
        or_gate_label = f"{trim_label(node.uri)} fails to produce {edge_attributes["label"]}" if edge_attributes is not None else f"{trim_label(node.uri)} fails"
        if edge_attributes is not None and "enables" in edge_attributes:
            or_gate_label = f"{trim_label(node.uri)} fails to enable {edge_attributes['enables']}"
        or_gate_uid = f"{node.uri}{parent_uri}" if shared is None else f"{node.uri}-shared-{len(shared['gates'])}"
        or_gate = ORNode(or_gate_uid, or_gate_label, parent=parent)
        if shared is not None:
            shared["gates"][shared_key] = or_gate

        be_uid = f'{node.uri}-internal'
        be_label = f'{trim_label(node.uri)}-Internal' # todo: would be great to have access to the function's owning component for the label here
        be_failure_probability = 0.0
        if node.node_attributes['failure_probability'] is not None:
            be_failure_probability = node.node_attributes['failure_probability']
        BasicEventNode(be_uid, be_label, parent=or_gate, failure_probability=be_failure_probability)

        # channel failures on the supply path into this node
        if edge_attributes is not None:
            for channel in edge_attributes.get("channels", {}).values():
                for side in ("input", "output"):
                    cap_uri = channel[f"{side}_capability"]
                    # only to make it more readable
                    cap_label = (f'Channel {side} failure\\n'
                                 f'{trim_label(channel["resource"])}\\n'
                                 f'{trim_label(channel["producer"])} \u2192 {trim_label(channel["consumer"])}')
                    BasicEventNode(f'{cap_uri}-internal', cap_label,
                                   parent=or_gate, failure_probability=channel[f"{side}_failure_probability"])

        if node not in self.edges:
            path.remove(node)  # works, but shows a DAG structure in the tree. Not very readable.
            return

        tails = set(self.edges[node])

        # check for redundancy
        redundancies = dict() #todo: can simply be a set...

        for tail in tails:
            if (node, tail) in redundancy_dag.edge_attributes:
                for resource in redundancy_dag.edge_attributes[(node, tail)]["resources"]:
                    # print(f"redundancy over {resource} for ({node},{tail})!")
                    if resource in redundancies:
                        redundancies[resource].add((node, tail))
                    else:
                        redundancies[resource] = {(node, tail)}
                
                if redundancy_dag.edge_attributes[(node, tail)].get("mandatory", False):
                    self.buildFT(or_gate, tail, redundancy_dag, path, self.edge_attributes[(node, tail)], shared)
            else:
                self.buildFT(or_gate, tail, redundancy_dag, path, self.edge_attributes[(node, tail)], shared)

        # if len(redundancies) == 0:
        #     # no redundancy relations for this node
        #     for tail in tails:
        #         self.buildFT(or_gate, tail, redundancy_dag, path, self.edge_attributes[(node, tail)], shared)

        for resource in redundancies:
            # construct an AND gate for the resource redundancy relations the key is a resource, or a (resource, port) pair
            resource_uri, port = resource if isinstance(resource, tuple) else (resource, None)
            redundancy_uid = resource_uri if port is None else f"{resource_uri}-{trim_label(port)}"
            and_gate = ANDNode(f"{or_gate.uid}-redundancy-{redundancy_uid}", f"Failure to provide {trim_label(node.uri)} with {trim_label(resource_uri)}", parent=or_gate)

            for (_, tail) in redundancies[resource]:
                self.buildFT(and_gate, tail, redundancy_dag, path, self.edge_attributes[(node, tail)], shared)

        # else:
        #
        #     # generate BE for internal failure
        #     be_uid = f'{node.uri}-internal'
        #     be_label = f'{trim_label(node.uri)}-Internal'
        #     BasicEventNode(be_uid, be_label, parent=parent)

        path.remove(node) # works, but shows a DAG structure in the tree. Not very readable.

    def render(self, path: str, view=False):

        graph = graphviz.Digraph(comment=f'{self.name} [DAG]', strict=True)

        for head in self.edges:
            head_label = getattr(head.node_attributes, 'label', None)
            graph.node(head.uri, style='filled', label=head_label)

            for tail in self.edges[head]:

                tail_label = getattr(tail.node_attributes, 'label', None)
                graph.node(tail.uri, style='filled', label=tail_label)

                edge_attributes = dict(self.edge_attributes[(head, tail)]) if (head, tail) in self.edge_attributes else {}
                for key in edge_attributes:
                    edge_attributes[key] = str(edge_attributes[key]) # workaround for Graphviz expecting only string-like kwargs

                graph.edge(head.uri, tail.uri, **edge_attributes)

        graph.render(f"{path}/{self.name}.dot", view=view)
