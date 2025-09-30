import capellambse
from rdflib import Graph, RDF, Namespace, URIRef
import requests

def name_to_uri(name):
    # replace spaces
    clean_name = "-".join(name.split())
    # wrap in URI
    return URIRef(f"http://www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/rams_ontology/{clean_name}")

def upload(model_path: str):

    # Load the Capella project
    model = capellambse.MelodyModel(model_path)

    # Logical Architecture (LA)
    la = model.la


    funcs = set()

    consumes = set()
    produces = set()

    outs = set()
    ins = set()

    parthood = set()

    # Get all components
    components = la.all_components
    print("\n--- Components ---")
    for comp in components:
        print(f"Component: {comp.name}")

        alloc_funcs = comp.allocated_functions

        for child in comp.components:
            parthood.add((name_to_uri(child.name), name_to_uri(comp.name)))

        for ex in comp.exchanges:
            print(f"\tExchange: {ex.name}")
            source = ex.source
            target = ex.target
            if source.direction == "OUT":
                outs.add((name_to_uri(source.owner.name),
                          name_to_uri(target.owner.name)))
            else:
                ins.add((name_to_uri(target.owner.name),
                         name_to_uri(source.owner.name)))

            for fex in ex.allocated_functional_exchanges:
                print(f"\t\tFunctional Exchange: {fex.name}")

        for f in alloc_funcs:
            print(f"\tAllocated function: {f.name}")

            funcs.add((name_to_uri(comp.name), name_to_uri(f.name)))

            for i in f.inputs:
                print(f"\t\tinput: {i.name}")
                for exchange in i.exchanges:
                    for item in exchange.exchange_items:
                        print(f"\t\t\titem: {item.name}")
                        consumes.add((name_to_uri(comp.name),
                                      name_to_uri(f.name),
                                      name_to_uri(item.name)))
            for o in f.outputs:
                print(f"\t\toutput: {o.name}")
                for exchange in o.exchanges:
                    for item in exchange.exchange_items:
                        print(f"\t\t\titem: {item.name}")
                        produces.add((name_to_uri(comp.name),
                                      name_to_uri(f.name),
                                      name_to_uri(item.name)))


    g = Graph()
    EX = Namespace("http://www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/rams_ontology/")

    # add all the components w/ their type
    for c in consumes:
        g.add((c[0], RDF.type, EX.Component))
    for p in produces:
        g.add((p[0], RDF.type, EX.Component))
    for o in outs:
        g.add((o[0], RDF.type, EX.Component))
        g.add((o[1], RDF.type, EX.Component))
    for i in ins:
        g.add((i[0], RDF.type, EX.Component))
        g.add((i[1], RDF.type, EX.Component))

    # add all parthood relations
    for part in parthood:
        g.add((part[0], EX.partOf, part[1]))

    # add all the component functions
    for f in funcs:
        g.add((f[0], EX.has, f[1]))

    # add all the consumption/production functions w/ their type
    for c in consumes:
        g.add((c[1], RDF.type, EX.Function))
    for p in produces:
        g.add((p[1], RDF.type, EX.Function))

    # add all the resources w/ their type
    for c in consumes:
        g.add((c[2], RDF.type, EX.Resource))
    for p in produces:
        g.add((p[2], RDF.type, EX.Resource))

    # add all the IO relations between components
    for o in outs:
        g.add((o[0], EX.outputsTo, o[1]))
    for i in ins:
        g.add((i[0], EX.inputFrom, i[1]))

    # add all the consumptions
    for c in consumes:
        g.add((c[0], EX.has, c[1]))
        g.add((c[1], RDF.type, EX.Consumption))
        g.add((c[1], EX.consumes, c[2]))

    # add all the productions
    for p in produces:
        g.add((p[0], EX.has, p[1]))
        g.add((p[1], RDF.type, EX.Production))
        g.add((p[1], EX.produces, p[2]))

    # prepare upload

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

    # SPARQL endpoint (without /statements!)
    url = "http://localhost:7200/repositories/rams_ontology/statements"

    # Send the query as form-urlencoded
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/sparql-results+json"
    }

    response = requests.post(url, data={'update': sparql_query}, headers=headers)

    # Output response
    print("Response status:", response.status_code)
    response.raise_for_status()
