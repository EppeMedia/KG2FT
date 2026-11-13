from kg2ft.DAG import DAG, Node
from kg2ft.FaultTree import FaultTree, BasicEventNode
from kg2ft import Fetch
from kg2ft.Utils import trim_label
import pandas as pd
import itertools

def _prob(value) -> float:
    return 0.0 if pd.isna(value) else float(value)


# Transforms the subject/object relationship "subject supplies resource to object" to "object is dependent on subject for resource".
def fdep_graph(row):
    subject_uri = row["f1"]
    resource_uri = row["r"]
    object_uri = row["f2"]
    # system_uri = row["system"]

    return {"subject": object_uri,
            "resource": resource_uri,
            "object": subject_uri}
            # "system": system_uri}


def new_fdep_graph(row, include_channels: bool = False):
    f = row["f"]
    fFail = row["fFail"]
    k = row["k"]
    h = row["h"]
    g = row["g"]
    gFail = row["gFail"]
    r = row["r"]

    result = {"subject": f,
              "subject_fail": fFail,
              "resource": r,
              "object": g,
              "object_fail": gFail}

    if include_channels:
        result.update({"channel": row["c"],
                       "channel_in": h, # channel input side
                       "channel_in_fail": _prob(row["hFail"]),
                       "channel_out": k, # channel output side
                       "channel_out_fail": _prob(row["kFail"])})

    return result

def parse_chain_dag(dag: DAG, row) -> None:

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

def new_parse_chain_dag(dag: DAG, row, include_channels: bool = False) -> None:

    subject_failure_probability = row["subject_fail"]
    subject = Node(row["subject"], {
        'label': trim_label(row["subject"]),
        'failure_probability': subject_failure_probability
    })

    object_failure_probability = row["object_fail"]
    object = Node(row["object"], {
        'label': trim_label(row["object"]),
        'failure_probability': object_failure_probability
    })

    resource_uri = row["resource"]

    if not include_channels: # when channels are not basic events

        if (subject, object) not in dag.edges:

            dag.add_edge(subject, object, {"label": trim_label(resource_uri), "resources": {resource_uri}})

        else:

            # we only extend the resource set
            resource_set = dag.edges[(subject, object)]["resources"]
            resource_set.add(resource_uri)
            label = ','.join(resource_set)
            dag.edges[(subject, object)]["label"] = label

        return

    channel = {
        "resource": resource_uri,
        "producer": row["object"],   
        "consumer": row["subject"],
        "input_capability": row["channel_in"],
        "input_failure_probability": row["channel_in_fail"],
        "output_capability": row["channel_out"],
        "output_failure_probability": row["channel_out_fail"],
    }

    if (subject, object) not in dag.edge_attributes:

        dag.add_edge(subject, object, {"label": trim_label(resource_uri),
                                       "resources": {resource_uri},
                                       "channels": {row["channel"]: channel}})

    else:

        edge_attributes = dag.edge_attributes[(subject, object)]
        edge_attributes["resources"].add(resource_uri)
        edge_attributes["label"] = ','.join(edge_attributes["resources"])
        edge_attributes.setdefault("channels", {})[row["channel"]] = channel

def redundancy_graph(row):

    source1 = row["f1"]
    source2 = row["f2"]
    sink = row["f3"]
    resource = row["r"]

    return {"source1": source1,
            "source2": source2,
            "sink": sink,
            "resource": resource}

def new_redundancy_graph(row):

    f = row["f"]
    k0 = row["k0"]
    h0 = row["h0"]
    k1 = row["k1"]
    h1 = row["h1"]
    g = row["g"]
    m = row["m"]
    r = row["r"]

    return {"source1": g,
            "source2": m,
            "sink": f,
            "resource": r}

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

# Takes the deliveries of capabilities marked as mandatory (no backup) out of the inferred redundancy.
def apply_mandatory(dag: DAG, row) -> None:

    edge = (Node(row["f"]), Node(row["g"]))

    if edge in dag.edge_attributes:
        dag.edge_attributes[edge]["resources"] = {group for group in dag.edge_attributes[edge]["resources"]
                                                   if (group[0] if isinstance(group, tuple) else group) != row["r"]}
        dag.edge_attributes[edge]["mandatory"] = True

def parse_port_redundancy_dag(dag: DAG, deliveries: pd.DataFrame) -> None:

    # producers per (consumer, resource, input port)
    groups = dict()

    for _, row in deliveries.iterrows():
        port = (row["g"], None) if pd.isna(row["p"]) else row["p"]
        groups.setdefault((row["f"], row["r"], port), set()).add(row["g"])

    for (f, resource_uri, port), producers in groups.items():

        if len(producers) < 2:
            continue

        #print(f"Redundancy: {trim_label(f)} gets {trim_label(resource_uri)} on port {trim_label(port)} from {', '.join(sorted(trim_label(g) for g in producers))}")

        sink = Node(f, {'label': trim_label(f)})

        for g in producers:
            source = Node(g, {'label': trim_label(g)})

            if (sink, source) not in dag.edge_attributes:
                dag.add_edge(sink, source, {"label": trim_label(resource_uri), "resources": set(), "mandatory": False})

            dag.edge_attributes[(sink, source)]["resources"].add((resource_uri, port))

    for (f, resource_uri, port), producers in groups.items():

        if len(producers) == 1:
            edge = (Node(f), Node(next(iter(producers))))

            if edge in dag.edge_attributes:
                dag.edge_attributes[edge]["mandatory"] = True

# Adds "f depends on g" for a capability g that enables f. Nothing is transferred, so there is no resource and no channel.
def parse_enables_dag(dag: DAG, row) -> None:

    subject = Node(row["f"], {'label': trim_label(row["f"]), 'failure_probability': row["fFail"]})
    object = Node(row["g"], {'label': trim_label(row["g"]), 'failure_probability': row["gFail"]})

    # a capability that already supplies a resource is a dependency already
    if (subject, object) not in dag.edge_attributes:
        dag.add_edge(subject, object, {"label": "enables", "resources": set(), "enables": trim_label(row["f"])})

def to_galileo(ftree: FaultTree) -> str:

    lines = []

    def emit_node(node):

        if len(node.children) == 0 and isinstance(node, BasicEventNode):
            # line = f"{node.uid.replace(".", "_").replace("/", "_")} prob={node.failure_probability};"
            line = f"{node.uid.replace(".", "_").replace("/", "_")} lambda={node.failure_probability} dorm=1.0;"
            if line not in lines:
                lines.append(line)
            return

        child_names = " ".join(f"{child.uid.replace(".", "_").replace(" ", "_").replace("/", "_")}" for child in node.children)
        line = f"{node.uid.replace(".", "_").replace("/", "_")} {node.label} {child_names};"
        if line not in lines:
            lines.append(line)

        for child in node.children:
            emit_node(child)

    # Emit top-level definition
    lines.append(f"toplevel {ftree.root.uid.replace(".", "_").replace("/", "_").replace(" ", "_")};")
    emit_node(ftree.root)

    return "\n".join(lines)

# The mode configurations
def mode_configurations(modes: pd.DataFrame) -> list:

    regions = dict() # region -> its modes
    for _, row in modes.drop_duplicates(["mode", "region"]).iterrows():
        regions.setdefault(row["region"], []).append(row["mode"])

    names = sorted(regions)
    return [dict(zip(names, choice)) for choice in itertools.product(*(sorted(regions[name]) for name in names))]

# An element linked to modes of a region is only active if the chosen mode of that region is one of them.
def is_active(element, configuration: dict, element_modes: dict, region_of: dict) -> bool:

    linked = element_modes.get(element, set())

    for region, chosen in configuration.items():
        linked_in_region = {mode for mode in linked if region_of[mode] == region}
        if linked_in_region and chosen not in linked_in_region:
            return False

    return True

# Keeps the rows that their elements in the given columns are all active.
def only_active(frame: pd.DataFrame, columns: list, active) -> pd.DataFrame:

    if frame is None:
        return None

    keep = [all(active(row[column]) for column in columns) for _, row in frame.iterrows()]
    return frame[pd.Series(keep, index=frame.index, dtype=bool)]

# Generates one fault tree per top event and per mode configuration, and returns the names of the trees written.
def synthesize(endpoint: str, prefix: str, component_uri: str = None,  source: str = None, include_channels: bool = False, ignore_mandatory: bool = False, ignore_ports: bool = False, compact: bool = False) -> list:

    # everything is fetched once, and filtered for every mode configuration
    fdep_chains = Fetch.fetch_fdep_chains(endpoint, prefix, source, include_channels)
    enables = Fetch.fetch_enables(endpoint, prefix, source)
    mandatory = None if ignore_mandatory else Fetch.fetch_mandatory(endpoint, prefix, source)

    port_deliveries = None if ignore_ports else Fetch.fetch_port_deliveries(endpoint, prefix, source)
    if port_deliveries is not None and not port_deliveries["p"].notna().any():
        print("No input ports found in the knowledge graph: redundancy is inferred from the resource type.")
        port_deliveries = None
    redundancies = Fetch.fetch_redundancies(endpoint, prefix, source) if port_deliveries is None else None

    modes = Fetch.fetch_modes(endpoint, prefix, source)
    region_of = dict(zip(modes["mode"], modes["region"]))
    element_modes = dict()
    for _, row in modes.dropna(subset=["element"]).iterrows():
        element_modes.setdefault(row["element"], set()).add(row["mode"])

    tree_names = []

    for configuration in mode_configurations(modes):

        def active(element):
            return is_active(element, configuration, element_modes, region_of)

        if configuration:
            print(f"Mode configuration: {', '.join(trim_label(configuration[region]) for region in sorted(configuration))}")

        tree_names += synthesize_configuration(only_active(fdep_chains, ["f", "g", "c"], active),
                                               only_active(enables, ["f", "g"], active),
                                               only_active(port_deliveries, ["f", "g", "c"], active),
                                               only_active(redundancies, ["f", "g", "m"], active),
                                               only_active(mandatory, ["f", "g"], active),
                                               component_uri, include_channels, compact,
                                               "".join(f"_{trim_label(configuration[region])}" for region in sorted(configuration)))

    return tree_names

# Generates the fault trees of one mode configuration from the rows that are active in it.
def synthesize_configuration(fdep_chains, enables, port_deliveries, redundancies, mandatory, component_uri, include_channels, compact, name_suffix) -> list:

    abstractedDataframe = fdep_chains.apply(lambda row: new_fdep_graph(row, include_channels), axis="columns", result_type='expand')

    fdep_dag = DAG("Functional Chains")
    def parse_chain_dag_partial(row):
        return new_parse_chain_dag(fdep_dag, row, include_channels)

    # build the DAG
    abstractedDataframe.apply(parse_chain_dag_partial, axis="columns")

    for _, row in enables.iterrows():
        parse_enables_dag(fdep_dag, row)

    #fdep_dag.render('out/')

    ################
    ## REDUNDANCY ##
    ################

    redundancy_dag = DAG("Redundancy")

    if port_deliveries is not None:
        # redundancy from the input ports
        enablers = enables[["f", "g", "p"]].assign(r="enables")
        parse_port_redundancy_dag(redundancy_dag, pd.concat([port_deliveries, enablers], ignore_index=True))

    else: # redundancy only from the resource type
        redundancy_df = redundancies.apply(new_redundancy_graph, axis="columns", result_type='expand')

        def parse_redundancy_dag_partial(row):
            return parse_redundancy_dag(redundancy_dag, row)

        # build the DAG
        redundancy_df.apply(parse_redundancy_dag_partial, axis="columns")

    if mandatory is not None:
        for _, row in mandatory.iterrows():
            apply_mandatory(redundancy_dag, row)

    #redundancy_dag.render('out/')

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
        component_node = fdep_dag.findNode(component_uri)
        if component_node is None:
            print(f"Could not find node {component_uri}")
            tops = {}
        else:
            tops = { fdep_dag.findNode(component_uri) }

    tree_names = []

    for top in tops:

        ft = FaultTree(trim_label(f'{top.uri}') + name_suffix)
        fdep_dag.buildFT(ft.root, top, redundancy_dag, [], shared={"gates": {}, "reachable": {}} if compact else None)
        #ft.render('out/')

        # generate Galileo file
        ft_galileo = to_galileo(ft)

        galileo_path = f"out/{ft.name}.galileo"

        with open(galileo_path, "w") as f:
            f.write(ft_galileo)

        print(f"Galileo file written to {galileo_path}")
        tree_names.append(ft.name)

    return tree_names