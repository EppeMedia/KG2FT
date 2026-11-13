import capellambse
from rdflib import Graph, RDF, Namespace, URIRef, Literal
import requests

from capella2ft import ONTOLOGY_PREFIX
from kg2ft.Utils import trim_label

failure_group_name = 'FailureProbabilityGroup'
mandatory_property_name = 'Mandatory'

def name_to_uri(prefix: str, name: str) -> URIRef:
    # replace spaces
    clean_name = "-".join(name.split())
    # wrap in URI
    return URIRef(f"{prefix}{clean_name}")

def sparql_escape(text: str) -> str:

    return text.replace("\\", "\\\\").replace('"', '\\"')

def get_failure_probability(function):
    failure_probability = 0.0
    for property_value in function.applied_property_values:
        if getattr(property_value.parent, "name", None) == failure_group_name:
            failure_probability = property_value.value
    return failure_probability

# True if a Boolean property value named 'Mandatory' (set to true) is applied to or owned by the element
def is_mandatory(element) -> bool:
    for property_value in list(element.applied_property_values) + list(element.property_values):
        if property_value.name == mandatory_property_name and property_value.value is True:
            return True
    return False

def upload(model_path: str, endpoint: str, prefix: str, overwrite=False):

    # Load the Capella project
    model = capellambse.MelodyModel(model_path)

    # convenience method
    def to_uri(name: str) -> URIRef:
        return name_to_uri(prefix, name)

    # Logical Architecture (LA)
    la = model.la

    # operating modes
    modes = {to_uri(mode.name): to_uri(mode.parent.name) for mode in model.search("Mode") if mode.layer == la} 

    def mode_uris(element) -> set:
        return {to_uri(state.name) for state in element.available_in_states if to_uri(state.name) in modes}

    # an exchange takes the modes of the functional chains it is part of
    exchange_modes = dict() #modes
    for chain in model.search("FunctionalChain"):
        for exchange in chain.involved_links:
            exchange_modes.setdefault(exchange.uuid, set()).update(mode_uris(chain))

    function_modes = dict() # capability modes
    channel_modes = dict() # production, item, and consumption modes

    comps = set()
    funcs = set() # component_uri, function_uri, failure_probability(literal)

    consumes = set()
    produces = set()

    exchanges = set() # with the structure ( (component, production), item, (component, consumption) )

    mandatory = set() # capabilities that must happen: what they produce has no backup

    ports = dict() # (production, item, consumption) the input ports of the consumer

    enables = set() # with the structure ( (component, enabling capability), (component, enabled capability) )
    enable_ports = dict() # the input ports of the enabled capability

    parthood = set()


    all_exchanges = model.search("FunctionalExchange")
    print(f"\n--- Found {len(all_exchanges)} functional exchanges in model ---")

    # Get all components
    components = la.all_components
    #print("\n--- Components ---")
    for comp in components:
        #print(f"Component: {comp.name}")

        comps.add(to_uri(comp.name))

        alloc_funcs = comp.allocated_functions

        for child in comp.components:
            parthood.add((to_uri(child.name), to_uri(comp.name)))

        for f in alloc_funcs:
            #print(f"\tAllocated function: {f.name}")

            for i in f.inputs:
                #print(f"\t\tinput: {i.name}")
                for exchange in i.exchanges:

                    # an exchange without an item: its source enables its target
                    if not exchange.exchange_items:
                        source_function = exchange.source.parent
                        target_function = exchange.target.parent

                        source = (to_uri(source_function.owner.name), to_uri(source_function.name), get_failure_probability(source_function))
                        target = (to_uri(target_function.owner.name), to_uri(target_function.name), get_failure_probability(target_function))
                        enables.add((source, target))

                        port = to_uri(f"{target_function.name}_{exchange.target.name}_{exchange.target.uuid}_InputPort")
                        enable_ports.setdefault((source[1], target[1]), set()).add(port)

                        if exchange_modes.get(exchange.uuid):
                            print(f"Warning: '{exchange.name}' ({source_function.name} -> {target_function.name}) has no exchange item, "
                                  f"so it is an enable relation; the modes of its functional chain are not applied to it.")

                    for item in exchange.exchange_items:
                        #print(f"\t\t\titem: {item.name}")
                        consumes.add((to_uri(comp.name),
                                      to_uri(f.name),
                                      to_uri(item.name)))

                        source_function = exchange.source.parent
                        target_function = exchange.target.parent

                        source = (to_uri(source_function.owner.name), to_uri(source_function.name), get_failure_probability(source_function))
                        target = (to_uri(target_function.owner.name), to_uri(target_function.name), get_failure_probability(target_function))
                        exchanges.add((source, to_uri(item.name), target))

                        if is_mandatory(source_function):
                            mandatory.add(source[1])

                        port = to_uri(f"{target_function.name}_{exchange.target.name}_{exchange.target.uuid}_InputPort")
                        ports.setdefault((source[1], to_uri(item.name), target[1]), set()).add(port)

                        function_modes[source[1]] = mode_uris(source_function)
                        function_modes[target[1]] = mode_uris(target_function)
                        channel_modes.setdefault((source[1], to_uri(item.name), target[1]), set()).update(exchange_modes.get(exchange.uuid, ()))

            for o in f.outputs:
                #print(f"\t\toutput: {o.name}")
                for exchange in o.exchanges:
                    for item in exchange.exchange_items:
                        #print(f"\t\t\titem: {item.name}")
                        produces.add((to_uri(comp.name),
                                      to_uri(f.name),
                                      to_uri(item.name)))

                        source_function = exchange.source.parent
                        target_function = exchange.target.parent

                        source = (to_uri(source_function.owner.name), to_uri(source_function.name), get_failure_probability(source_function))
                        target = (to_uri(target_function.owner.name), to_uri(target_function.name), get_failure_probability(target_function))
                        exchanges.add((source, to_uri(item.name), target))

                        if is_mandatory(source_function):
                            mandatory.add(source[1])

                        port = to_uri(f"{target_function.name}_{exchange.target.name}_{exchange.target.uuid}_InputPort")
                        ports.setdefault((source[1], to_uri(item.name), target[1]), set()).add(port)

                        function_modes[source[1]] = mode_uris(source_function)
                        function_modes[target[1]] = mode_uris(target_function)
                        channel_modes.setdefault((source[1], to_uri(item.name), target[1]), set()).update(exchange_modes.get(exchange.uuid, ()))




    print(f"--- Found {len(enables)} enable relations in model: {', '.join(sorted(f'{trim_label(s[1])} -> {trim_label(t[1])}' for s, t in enables))} ---")
    print(f"--- Found {len(mandatory)} mandatory capabilities in model: {', '.join(sorted(trim_label(m) for m in mandatory))} ---")

    g = Graph()
    EX = Namespace(prefix)

    def meta_tags(uri: URIRef, discardable=False):
        if isinstance(uri, URIRef):
            g.add((uri, EX.fromSource, Literal(f'"{model_path}"')))
            if discardable:
                g.add((uri, EX.isDiscardable, Literal(True)))

    # add all the resource exchanges
    for e in exchanges:
        source = e[0]
        item = e[1]
        target = e[2]

        comp_cap_name = f"{trim_label(source[0])}_{trim_label(source[1])}"

        # create a channel
        channel = to_uri(f"{comp_cap_name}_{trim_label(item)}_{trim_label(target[1])}_Channel")
        g.add((channel, RDF.type, EX.Channel))
        g.add((channel, EX.accommodates, item))
        for mode in channel_modes[(source[1], item, target[1])]:
            g.add((channel, EX.availableIn, mode))
        # channel cons
        cons = to_uri(f"{trim_label(channel)}_{trim_label(item)}_Cons")
        g.add((cons, RDF.type, EX.Capability))
        g.add((channel, EX.has, cons))
        g.add((cons, EX.consumes, item))
        #channel prod
        prod = to_uri(f"{trim_label(channel)}_{trim_label(item)}_Prod")
        g.add((prod, RDF.type, EX.Capability))
        g.add((channel, EX.has, prod))
        g.add((prod, EX.produces, item))



        # create output interface
        output_interface = to_uri(f"{comp_cap_name}_{trim_label(item)}_{trim_label(channel)}_OutputInterface")
        g.add((output_interface, RDF.type, EX.OutputInterface))
        g.add((output_interface, EX.component, source[0]))
        g.add((output_interface, EX.component_capabilities, source[1]))
        g.add((output_interface, EX.mediates, item))
        g.add((output_interface, EX.channel, channel))
        g.add((output_interface, EX.channel_capabilities, cons))



        # create input interface
        input_interface = to_uri(f"{trim_label(channel)}_{trim_label(item)}_{trim_label(target[1])}_InputInterface")
        g.add((input_interface, RDF.type, EX.InputInterface))
        g.add((input_interface, EX.component, target[0]))
        g.add((input_interface, EX.component_capabilities, target[1]))
        g.add((input_interface, EX.mediates, item))
        g.add((input_interface, EX.channel, channel))
        g.add((input_interface, EX.channel_capabilities, prod))
        for port in ports[(source[1], item, target[1])]:
            g.add((port, RDF.type, EX.Port))
            g.add((input_interface, EX.port, port))



        # add the "has" relation between components and functions
        g.add((source[0], EX.has, source[1]))
        g.add((target[0], EX.has, target[1]))

        # add the component, capability, ResourceType types
        g.add((source[0], RDF.type, EX.Component))
        g.add((source[1], RDF.type, EX.Capability))
        g.add((item, RDF.type, EX.ResourceType))
        g.add((target[0], RDF.type, EX.Component))
        g.add((target[1], RDF.type, EX.Capability))

        # add all the inferred provides and providedBy relations between components capabilities and channel capabilities
        g.add((source[1], EX.provides, cons))
        g.add((target[1], EX.providedBy, prod))

        # add the failure probabilities
        g.add((source[1], EX.failureProbability, Literal(source[2])))
        g.add((target[1], EX.failureProbability, Literal(target[2])))

        # add the mandatory mark
        if source[1] in mandatory:
            g.add((source[1], EX.mandatory, Literal(True)))

    # add all the enable relations
    for source, target in enables:
        g.add((source[1], EX.enables, target[1]))

        # the input port of the enabled capability that the enable relation arrives at
        for port in enable_ports[(source[1], target[1])]:
            g.add((port, RDF.type, EX.Port))
            g.add((port, EX.portOf, target[1]))
            g.add((source[1], EX.enablesAt, port))

        for c in (source, target):
            g.add((c[0], RDF.type, EX.Component))
            g.add((c[1], RDF.type, EX.Capability))
            g.add((c[0], EX.has, c[1]))
            g.add((c[1], EX.failureProbability, Literal(c[2])))

    # add the operating modes and the modes in which a capability is available
    for mode, region in modes.items():
        g.add((mode, RDF.type, EX.Mode))
        g.add((mode, EX.inRegion, region))

    for capability, capability_modes in function_modes.items():
        for mode in capability_modes:
            g.add((capability, EX.availableIn, mode))

    # add all the consumptions
    for c in consumes:
        g.add((c[0], RDF.type, EX.Component)) # probably redundant (/ duplicate)
        g.add((c[1], RDF.type, EX.Capability))
        g.add((c[2], RDF.type, EX.ResourceType))

        g.add((c[0], EX.has, c[1]))
        g.add((c[1], EX.consumes, c[2]))

    # add all the productions
    for p in produces:
        g.add((p[0], RDF.type, EX.Component))
        g.add((p[1], RDF.type, EX.Capability))
        g.add((p[2], RDF.type, EX.ResourceType))

        g.add((p[0], EX.has, p[1]))
        g.add((p[1], EX.produces, p[2]))

    deleteFP = []
    # prepare upload
    for s, p, o in g:
        # add meta tags
        meta_tags(s, discardable=True)
        meta_tags(o, discardable=True)

        # delete old failure probabilities for replacement
        if p == EX.failureProbability:
            deleteFP.append(f":{trim_label(str(s))}")

    # SPARQL endpoint
    url = f"{endpoint}/statements"

    # Send the query as form-urlencoded
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/sparql-results+json"
    }

    if overwrite:
        # delete old facts from this source
        print(f"Overwriting all facts from source {model_path}...")

        safe_source_literal = sparql_escape(f'"{model_path}"')
        delete_query = f"""
            PREFIX : <http://{prefix}>
            DELETE WHERE {{
                ?o :fromSource "{safe_source_literal}".
                ?o :isDiscardable true.
                ?o ?p ?s.
                ?c ?q ?o.
            }}
        """
        response = requests.post(url, data={'update': delete_query}, headers=headers)
        print("Delete operation response status:", response.status_code)
        response.raise_for_status()

        # delete old mandatory marks from this source
        mandatory_delete = f"""
            PREFIX : <{prefix}>
            DELETE WHERE {{
                ?i :fromSource "{safe_source_literal}".
                ?i :mandatory ?m.
            }}
        """
        response = requests.post(url, data={'update': mandatory_delete}, headers=headers)
        print("Delete mandatory marks operation response status:", response.status_code)
        response.raise_for_status()

        # delete old input ports from this source
        port_delete = f"""
            PREFIX : <{prefix}>
            DELETE WHERE {{
                ?i :fromSource "{safe_source_literal}".
                ?i :port ?p.
            }}
        """
        response = requests.post(url, data={'update': port_delete}, headers=headers)
        print("Delete input ports operation response status:", response.status_code)
        response.raise_for_status()

        # delete old enable relations from this source
        enables_delete = f"""
            PREFIX : <{prefix}>
            DELETE WHERE {{
                ?g :fromSource "{safe_source_literal}".
                ?g :enables ?f.
            }}
        """
        response = requests.post(url, data={'update': enables_delete}, headers=headers)
        print("Delete enable relations operation response status:", response.status_code)
        response.raise_for_status()

        # delete old ports of enable relations from this source
        for predicate in ("enablesAt", "portOf"):
            enable_ports_delete = f"""
                PREFIX : <{prefix}>
                DELETE WHERE {{
                    ?s :fromSource "{safe_source_literal}".
                    ?s :{predicate} ?o.
                }}
            """
            response = requests.post(url, data={'update': enable_ports_delete}, headers=headers)
            print(f"Delete {predicate} operation response status:", response.status_code)
            response.raise_for_status()

        # delete old operating modes from this source
        for predicate in ("availableIn", "inRegion"):
            modes_delete = f"""
                PREFIX : <{prefix}>
                DELETE WHERE {{
                    ?s :fromSource "{safe_source_literal}".
                    ?s :{predicate} ?o.
                }}
            """
            response = requests.post(url, data={'update': modes_delete}, headers=headers)
            print(f"Delete {predicate} operation response status:", response.status_code)
            response.raise_for_status()

        failprobsdelete = f"""
        PREFIX : <{ONTOLOGY_PREFIX}>
        DELETE {{
          ?s :failureProbability ?o.
        }}
        WHERE {{
          VALUES ?s {{
            {"\n".join(deleteFP)}
          }}
          OPTIONAL {{ ?s :failureProbability ?o }}
        }}
        """
        print(failprobsdelete)
        response = requests.post(url, data={'update': failprobsdelete}, headers=headers)
        print("Delete failure probabilities operation response status:", response.status_code)
        print(response.text)
        response.raise_for_status()

    # Serialize the graph to N-Triples (SPARQL-safe), then upload in batches
    # so a single POST never grows large enough to hit the server's
    # maxPostSize connector limit 

    all_triples = list(g)
    BATCH_SIZE = 500  # triples per INSERT DATA request

    print(f"\nUploading {len(all_triples)} triples in batches of {BATCH_SIZE}...")

    for batch_start in range(0, len(all_triples), BATCH_SIZE):
        batch = all_triples[batch_start:batch_start + BATCH_SIZE]

        batch_graph = Graph()
        for triple in batch:
            batch_graph.add(triple)

        batch_triples_text = batch_graph.serialize(format="nt")
        if isinstance(batch_triples_text, bytes):
            batch_triples_text = batch_triples_text.decode("utf-8")

        sparql_query = f"""
            INSERT DATA {{
            {batch_triples_text}
            }}
        """
        response = requests.post(url, data={'update': sparql_query}, headers=headers)

        batch_num = batch_start // BATCH_SIZE + 1
        total_batches = (len(all_triples) + BATCH_SIZE - 1) // BATCH_SIZE
        print(f"Batch {batch_num}/{total_batches} response status:", response.status_code)
        response.raise_for_status()

    print("Upload complete.")