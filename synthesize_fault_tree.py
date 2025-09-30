from kg2ft.DAG import DAG, Node
from kg2ft.FaultTree import FaultTree
import kg2ft.Fetch as Fetch
from kg2ft.Utils import trim_label


# Transforms the subject/object relationship "subject supplies resource to object" to "object is dependent on subject for resource".
def fdep_graph(row):
    subject_uri = row["component1"]
    resource_uri = row["resource"]
    object_uri = row["component2"]
    system_uri = row["system"]

    return {"subject": object_uri,
            "resource": resource_uri,
            "object": subject_uri,
            "system": system_uri}

def parse_chain_dag(dag: DAG, row) -> None:

    # todo: use the system URI to color the DAG/FT: systemURI = Node(row["system"])
    subject = Node(row["subject"], {'label': trim_label(row["subject"])})
    object = Node(row["object"], {'label': trim_label(row["object"])})
    resource_uri = row["resource"]

    if (subject, object) not in dag.edges:

        dag.add_edge(subject, object, {"label": trim_label(resource_uri), "resources": {resource_uri}})

    else:

        # we only extend the resource set
        resource_set = dag.edges[(subject, object)]["resources"]
        resource_set.add(resource_uri)
        label = ','.join(resource_set)
        dag.edges[(subject, object)]["label"] = label

def redundancy_graph(row):

    source1 = row["source1"]
    source2 = row["source2"]
    sink = row["sink"]
    resource = row["resource"]

    return {"source1": source1,
            "source2": source2,
            "sink": sink,
            "resource": resource}

def parse_redundancy_dag(dag: DAG, row) -> None:

    # todo: use the resource URI to color the DAG/FT?
    source1 = Node(row["source1"], {'label': trim_label(row["source1"])})
    source2 = Node(row["source2"], {'label': trim_label(row["source2"])})
    sink = Node(row["sink"], {'label': trim_label(row["sink"])})
    resource_uri = row["resource"]

    if (sink, source1) not in dag.edges:

        dag.add_edge(sink, source1, {"label": trim_label(resource_uri), "resources": { resource_uri }})

    else:

        # we extend the resource set
        resource_set = dag.edges[(sink, source1)]["resources"]
        resource_set.add(resource_uri)
        label = ','.join(resource_set)
        dag.edges[(sink, source1)]["label"] = label

    if (sink, source2) not in dag.edges:

        dag.add_edge(sink, source2, {'label': trim_label(resource_uri), "resources": { resource_uri }})

    else:

        # we extend the resource set
        resource_set = dag.edges[(sink, source2)]["resources"]
        resource_set.add(resource_uri)
        label = ','.join(resource_set)
        dag.edges[(sink, source2)]["label"] = label

def to_galileo(ftree: FaultTree) -> str:

    lines = []

    def emit_node(node):

        if len(node.children) == 0:
            # lines.append(f"{node.get_pretty_name()};")
            return

        child_names = " ".join(child.get_pretty_name() for child in node.children)
        lines.append(f"{node.get_pretty_name()} {node.label}  {child_names};")

        for child in node.children:
            emit_node(child)

    # Emit top-level definition
    lines.append(f"toplevel {ftree.root.get_pretty_name()};")
    emit_node(ftree.root)

    return "\n".join(lines)

def synthesize(component_uri: str):

    fdep_chains = Fetch.fetch_fdep_chains()
    redundancies = Fetch.fetch_redundancies()

    abstractedDataframe = fdep_chains.apply(fdep_graph, axis="columns", result_type='expand')

    fdep_dag = DAG("Functional Chains")
    def parse_chain_dag_partial(row):
        return parse_chain_dag(fdep_dag, row)

    # build the DAG
    abstractedDataframe.apply(parse_chain_dag_partial, axis="columns")

    fdep_dag.render('out/')

    ################
    ## REDUNDANCY ##
    ################

    redundancy_df = redundancies.apply(redundancy_graph, axis="columns", result_type='expand')

    redundancy_dag = DAG("Redundancy")
    def parse_redundancy_dag_partial(row):
        return parse_redundancy_dag(redundancy_dag, row)

    # build the DAG
    redundancy_df.apply(parse_redundancy_dag_partial, axis="columns")

    redundancy_dag.render('out/')

    #################
    ## FAULT TREES ##
    #################

    if component_uri is None:

        # generate an FT for each top
        tops = fdep_dag.findTops()

        if len(tops) == 0:
            # todo: we are dealing with only dependency loops. We will have to break these loops...
            top = next(iter(fdep_dag.edges.keys()))
            tops = {top}

    else:
        tops = { fdep_dag.findNode(component_uri) }

    # TODO: remove! Parameterize
    # tops.add(fdep_dag.findNode("www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/rams_ontology/Drive-System"))
    # tops.add(fdep_dag.findNode("www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/rams_ontology/Cylinder1"))

    for top in tops:

        ft = FaultTree(f'{top.uri}')
        fdep_dag.buildFT(ft.root, top, redundancy_dag, [])
        ft.render('out/')

        # generate Galileo file
        ft_galileo = to_galileo(ft)

        galileo_path = f"out/{ft.name}.galileo"

        with open(galileo_path, "w") as f:
            f.write(ft_galileo)

        print(f"Galileo file written to {galileo_path}")

        # todo: find accompanying pbfl file

        # todo: output collated BFL file
