from typing import Optional
import graphviz

from kg2ft.Utils import trim_label


class Node:

    def __init__(self, uid: str, label: str, children: set = None, parent: 'Node' = None):
        self.uid = uid
        self.label = label
        self.children = set() if (children is None) else {*children}
        self.color = None
        for child in self.children:
            child.addParent(self)
        self.parents = set() if (parent is None) else {parent}
        if parent is not None:
            parent.addChild(self)

    def __eq__(self, other: 'Node') -> bool:
        return self.getUID() == other.getUID()

    def __hash__(self) -> int:
        return hash(self.getUID())

    def __str__(self):
        return f"{self.getUID()}({self.label}) {{{", ".join(map(lambda x: x.__str__(), self.children))}}}"

    def addParent(self, parent: 'Node') -> None:
        self.parents.add(parent)
        if (parent is not None):
            parent.children.add(self)

    def addChild(self, child: 'Node') -> None:
        self.children.add(child)
        child.parents.add(self)

    def getUID(self) -> str:
        return self.uid

    def find(self, id: str) -> Optional['Node']:

        if (self.getUID() == id):
            return self

        for child in self.children:
            r = child.find(id)
            if r is not None:
                return r

        return None

    def render(self, graph) -> None:

        graph.node(self.getUID(), self.label, style='filled', fillcolor=self.color if self.color is not None else 'lightblue')

        for parent in self.parents:
            graph.edge(self.getUID(), parent.getUID())

        for child in self.children:
            child.render(graph)

    def get_pretty_name(self) -> str:
        return self.label

class GateNode(Node):

    def __init__(self, uid: str, label: str, iconPath: str, children = None, parent = None, intermediateLabel: str = "Intermediate Event"):
        super().__init__(uid, label, children, parent)
        self.intermediateLabel = intermediateLabel
        self.iconPath = iconPath

    def __str__(self):
        return (f"{self.getUID()}({self.intermediateLabel}) {self.label}"
                f"\t({", ".join(map(lambda x: f"\n\t\t{x.__str__()}", self.children))}\n\t)")

    def get_pretty_name(self) -> str:
        return self.intermediateLabel

    def setIntermediateLabel(self, intermediateLabel: str):
        self.intermediateLabel = intermediateLabel

    def render(self, graph) -> None:

        intermediateNodeId = f"{self.getUID()}#{self.intermediateLabel}"

        graph.node(intermediateNodeId, self.intermediateLabel, shape='box', style='filled', fillcolor=self.color if self.color is not None else 'white')

        graph.node(self.getUID(), self.label, image=self.iconPath, shape='none', margin='0', fillcolor='white', imagescale='height', width='1.0', height='0.7')
        graph.edge(self.getUID(), intermediateNodeId)

        for parent in self.parents:
            graph.edge(intermediateNodeId, parent.getUID(), tailport='n', headport='s')

        for child in self.children:
            child.render(graph)

class ORNode(GateNode):

    def __init__(self, uid: str, label: str, children = None, parent = None):
        super().__init__(uid, "OR", '/Users/m.a.ntagengerwa/repos/zorro-knowledge-graph-to-fault-trees/img/or_gate.svg', children, parent, label)

class ANDNode(GateNode):

    def __init__(self, uid, label, children = None, parent = None):
        super().__init__(uid, "AND", '/Users/m.a.ntagengerwa/repos/zorro-knowledge-graph-to-fault-trees/img/and_gate.svg', children, parent, label)

class BasicEventNode(Node):

    def __init__(self, uid, label, children: set = None, parent: Node = None):
        super().__init__(uid, label, None, parent)

    def __str__(self):
        return super().__str__()

    def addChild(self, child: 'Node') -> None:
        raise Exception("Cannot add children to a basic event node!")

class ExternalTreeNode(Node):

    def __init__(self, uid, label, children: set = None, parent: Node = None):
        super().__init__(uid, label, None, parent)

    def __str__(self):
        return super().__str__()

    def addChild(self, child: 'Node') -> None:
        raise Exception("Cannot add children to an external tree node!")

    def render(self, graph) -> None:

        graph.node(self.getUID(), self.label, shape='rectangle', style='filled', fillcolor=self.color if self.color is not None else 'lightcoral')

        for parent in self.parents:
            graph.edge(self.getUID(), parent.getUID())

        for child in self.children:
            child.render(graph)

# there is an implied disjunction between the failure of the disjunct trees
class TopLevelNode(ORNode):

    TLE_UID = "top_level_event"

    def __init__(self, label: str = "Top-Level Event"):
        super().__init__(TopLevelNode.TLE_UID, trim_label(label))
        self.color = 'red'


class InsertContext:

    def __init__(self):
        self.insertedNodes = set()

    def hasInserted(self):
        return len(self.insertedNodes) > 0

class FaultTree:

    def __init__(self, name: str):
        self.name = name
        self.root = TopLevelNode(name)
        # self.disjunctTrees = set()

    def __str__(self):
        return self.root.__str__()

    def find(self, id: str) -> Node:
        return self.root.find(id)

    def insert_aux(self, subTreeRoot: Node, node: Node, insertContext: InsertContext) -> None:

        for child in node.children:
            self.insert_aux(node, child, insertContext)

        foundNode = self.find(node.getUID())

        if foundNode is not None:

            # one of the two should have no children..
            childless = node if len(node.children) == 0 else foundNode
            other = foundNode if childless is node else foundNode

            if len(childless.children) != 0:
                raise Exception("Cannot merge such complex structures...")

            # merge sub-tree at the found node
            for parent in childless.parents:
                parent.children.remove(childless)
                parent.addChild(other) # todo: or subtreeRoot?
            childless.parents = set()

            insertContext.insertedNodes.add(node)

            # for foundChild in foundNode.children:
            #     node.children.add(foundChild)
            # for parent in childless.parents:
            #     parent.addChild(other)


    def insert(self, node: Node) -> None:

        insertContext = InsertContext()

        for child in node.children:
            self.insert_aux(node, child, insertContext)

        foundNode = self.find(node.getUID())

        if foundNode is not None:

            for parent in foundNode.parents:
                parent.children.remove(foundNode)
                parent.addChild(node)
            foundNode.parents = set()

        elif not insertContext.hasInserted():
            raise Exception("Cannot insert: trees disjunct!")

    def render(self, path: str) -> None:

        graph = graphviz.Digraph(comment=f'{self.name} [Fault Tree]', strict=True, graph_attr={'rankdir': 'BT', 'splines': 'ortho', 'concentrate': 'true'})

        self.root.render(graph)

        graph.render(f"{path}/{self.name}.dot", view=True)
