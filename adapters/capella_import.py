from typing import LiteralString

import capellambse
from rdflib import Graph, RDF, Namespace, URIRef, Literal
import requests
from kg2ft.Utils import trim_label


def name_to_uri(prefix: str, name: str) -> URIRef:
    # replace spaces
    clean_name = "-".join(name.split())
    # wrap in URI
    return URIRef(f"{prefix}{clean_name}")

def upload(model_path: str, endpoint: str, prefix: str, overwrite=False):

    # Load the Capella project
    model = capellambse.MelodyModel(model_path)

    # convenience method
    def to_uri(name: str) -> URIRef:
        return name_to_uri(prefix, name)

    # Logical Architecture (LA)
    la = model.la

    comps = set()
    funcs = set()

    consumes = set()
    produces = set()

    exchanges = set() # with the structure ( (component, production), item, (component, consumption) )

    parthood = set()

    # Get all components
    components = la.all_components
    print("\n--- Components ---")
    for comp in components:
        print(f"Component: {comp.name}")

        comps.add(to_uri(comp.name))

        alloc_funcs = comp.allocated_functions

        for child in comp.components:
            parthood.add((to_uri(child.name), to_uri(comp.name)))

        # for ex in comp.exchanges:
        #     print(f"\tExchange: {ex.name}")
        #     source = ex.source
        #     target = ex.target
        #     def exchange_items_name(exchange_item):
        #         return to_uri(exchange_item.name)
        #     exchange_items = map(exchange_items_name, ex.exchange_items)
        #     if source.direction == "OUT":
        #         outs.add((to_uri(source.owner.name), exchange_items,
        #                   to_uri(target.owner.name)))
        #     else:
        #         ins.add((to_uri(target.owner.name), exchange_items,
        #                  to_uri(source.owner.name)))
        #
        #     for fex in ex.allocated_functional_exchanges:
        #         print(f"\t\tFunctional Exchange: {fex.name}")

        for f in alloc_funcs:
            print(f"\tAllocated function: {f.name}")

            funcs.add((to_uri(comp.name), to_uri(f.name)))

            for i in f.inputs:
                print(f"\t\tinput: {i.name}")
                for exchange in i.exchanges:
                    for item in exchange.exchange_items:
                        print(f"\t\t\titem: {item.name}")
                        consumes.add((to_uri(comp.name),
                                      to_uri(f.name),
                                      to_uri(item.name)))
                        source = (to_uri(exchange.source.parent.owner.name), to_uri(exchange.source.parent.name))
                        target = (to_uri(exchange.target.parent.owner.name), to_uri(exchange.target.parent.name))
                        exchanges.add((source, to_uri(item.name), target))
            for o in f.outputs:
                print(f"\t\toutput: {o.name}")
                for exchange in o.exchanges:
                    for item in exchange.exchange_items:
                        print(f"\t\t\titem: {item.name}")
                        produces.add((to_uri(comp.name),
                                      to_uri(f.name),
                                      to_uri(item.name)))
                        source = (to_uri(exchange.source.parent.owner.name), to_uri(exchange.source.parent.name))
                        target = (to_uri(exchange.target.parent.owner.name), to_uri(exchange.target.parent.name))
                        exchanges.add((source, to_uri(item.name), target))


    g = Graph()
    EX = Namespace(prefix)

    def meta_tags(uri: URIRef, discardable=False):
        g.add((uri, EX.fromSource, Literal(f'"{model_path}"')))
        if discardable:
            g.add((uri, EX.isDiscardable, Literal(True)))

    # add all the components w/ their type
    # for comp in components:
    #     g.add((comp, RDF.type, EX.Component))
    #     meta_tags(comp, True)
    # for c in consumes:
    #     g.add((c[0], RDF.type, EX.Component))
    #     meta_tags(c[0], True)
    # for p in produces:
    #     g.add((p[0], RDF.type, EX.Component))
    #     meta_tags(p[0], True)
    # for o in outs:
    #     g.add((o[0], RDF.type, EX.Component))
    #     g.add((o[2], RDF.type, EX.Component))
    #     meta_tags(o[0], True)
    #     meta_tags(o[2], True)
    # for i in ins:
    #     g.add((i[0], RDF.type, EX.Component))
    #     g.add((i[2], RDF.type, EX.Component))
    #     meta_tags(i[0], True)
    #     meta_tags(i[2], True)

    # add all parthood relations
    # for part in parthood:
    #     g.add((part[0], EX.partOf, part[1]))

    # add all the component functions
    # for f in funcs:
    #     g.add((f[0], EX.has, f[1]))
    #     meta_tags(f[1], True)

    # add all the consumption/production functions w/ their type
    # for c in consumes:
    #     g.add((c[1], RDF.type, EX.Function))
    # for p in produces:
    #     g.add((p[1], RDF.type, EX.Function))

    # add all the resources w/ their type
    # for c in consumes:
    #     g.add((c[2], RDF.type, EX.ResourceType))
    #     meta_tags(c[2], True)
    # for p in produces:
    #     g.add((p[2], RDF.type, EX.ResourceType))
    #     meta_tags(p[2], True)

    # add all the resource exchanges
    for e in exchanges:
        source = e[0]
        item = e[1]
        target = e[2]

        # create the resource exchange
        resource_exchange = to_uri(f"{trim_label(source[1])}_{trim_label(target[1])}_ResourceExchange")
        g.add((resource_exchange, RDF.type, EX.ResourceExchange))

        # add the resource exchange attributes
        g.add((source[1], EX.provides, resource_exchange))
        g.add((resource_exchange, EX.item, item))
        g.add((target[1], EX.receives, resource_exchange))

        # add the "has" relation between components and functions
        g.add((source[0], EX.has, source[1]))
        g.add((target[0], EX.has, target[1]))

        # add the component, function, ResourceType types
        g.add((source[0], RDF.type, EX.Component))
        g.add((source[1], RDF.type, EX.Production))
        g.add((item, RDF.type, EX.ResourceType))
        g.add((target[0], RDF.type, EX.Component))
        g.add((target[1], RDF.type, EX.Consumption))

        # add all the derived outputsTo relations between functions
        g.add((source[1], EX.outputsTo, target[1]))

    # add all the consumptions
    for c in consumes:
        g.add((c[0], RDF.type, EX.Component))
        g.add((c[1], RDF.type, EX.Consumption))
        g.add((c[2], RDF.type, EX.ResourceType))

        g.add((c[0], EX.has, c[1]))
        g.add((c[1], EX.consumes, c[2]))

    # add all the productions
    for p in produces:
        g.add((p[0], RDF.type, EX.Component))
        g.add((p[1], RDF.type, EX.Production))
        g.add((p[2], RDF.type, EX.ResourceType))

        g.add((p[0], EX.has, p[1]))
        g.add((p[1], EX.produces, p[2]))

    # prepare upload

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
        delete_query = f"""
            PREFIX : <http://{prefix}>
            DELETE WHERE {{
                ?o :fromSource "{model_path}".
                ?o :isDiscardable true.
                ?o ?p ?s.
                ?c ?q ?o.
            }}
        """
        response = requests.post(url, data={'update': delete_query}, headers=headers)
        print("Delete operation response status:", response.status_code)
        response.raise_for_status()

    # Serialize the graph to N-Triples (SPARQL-safe)
    triples = g.serialize(format="nt")
    if isinstance(triples, bytes):
        triples = triples.decode("utf-8")

    # Construct the SPARQL INSERT DATA query
    sparql_query = f"""
        INSERT DATA {{
        {triples}
        }}
    """

    response = requests.post(url, data={'update': sparql_query}, headers=headers)

    # Output response
    print("Response status:", response.status_code)
    response.raise_for_status()
