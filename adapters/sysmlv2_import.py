import re
from rdflib import Graph, RDF, Namespace, URIRef, Literal
import requests

from kg2ft.Config import ONTOLOGY_PREFIX
from kg2ft.Utils import trim_label

def name_to_uri(prefix: str, name: str) -> URIRef:
    # replace spaces
    clean_name = "-".join(name.split())
    # wrap in URI
    return URIRef(f"{prefix}{clean_name}")

def parse_sysml(text: str) -> list:
    """Parse SysMLv2 textual notation into nested statements: a list of (tokens, nested statements)."""

    text = re.sub(r"/\*.*?\*/|//[^\n]*", "", text, flags=re.DOTALL)
    tokens = re.findall(r"'[^']*'|\w+|:>>|::|[^\s\w]", text)

    root = []
    stack = [root]
    head = []
    for token in tokens:
        if token == "{":
            children = []
            stack[-1].append((head, children))
            stack.append(children)
            head = []
        elif token == "}":
            stack.pop()
            head = []
        elif token == ";":
            stack[-1].append((head, []))
            head = []
        else:
            head.append(token)

    return root

def read_model(model_path: str):
    """Returns the parts as {part: {port: (direction, item)}}, and the connections as [((part, port), (part, port))].

    Supports the subset of SysMLv2 that is used in ./example: part definitions with typed in/out ports, parts typed by those definitions, and binary connections between ports.
    """

    with open(model_path, "r", encoding="utf-8") as f:
        statements = parse_sysml(f.read())

    definitions = {} # part definition name -> ports
    usages = []      # (part name, definition name, own ports)
    connections = []

    def name(token: str) -> str:
        return token.strip("'")

    def ports_of(children) -> dict:
        ports = {}
        for head, _ in children:
            # e.g. in port 'Receive fuel' : Fuel. Redefinitions (in port :>> 'Receive fuel') are inherited from the definition.
            if len(head) == 5 and head[0] in ("in", "out") and head[1] == "port" and head[3] == ":":
                ports[name(head[2])] = (head[0], name(head[4]))
        return ports

    def visit(statements):
        for head, children in statements:
            if head[:2] == ["part", "def"]:
                definitions[name(head[2])] = ports_of(children)
            elif head[:1] == ["part"] and len(head) == 4 and head[2] == ":":
                usages.append((name(head[1]), name(head[3]), ports_of(children)))
            elif head[:1] == ["connection"] and "connect" in head:
                # e.g. connection 'Wire' connect PartA.'port out' to PartB.'port in'
                ends = head[head.index("connect") + 1:]
                if len(ends) != 7 or ends[1] != "." or ends[3] != "to" or ends[5] != ".":
                    raise ValueError(f"Unsupported connection: {' '.join(head)}")
                connections.append(((name(ends[0]), name(ends[2])), (name(ends[4]), name(ends[6]))))
            visit(children)

    visit(statements)

    parts = {part: {**definitions.get(definition, {}), **ports} for part, definition, ports in usages}

    return parts, connections

def upload(model_path: str, endpoint: str, prefix: str, overwrite=False):

    # Load the SysMLv2 model
    parts, connections = read_model(model_path)

    # convenience method
    def to_uri(name: str) -> URIRef:
        return name_to_uri(prefix, name)

    # Every part becomes a component with one capability, which consumes the items of its in ports and produces the items of its out ports.
    # The capability carries the name of the part, because capabilities are what the fault tree shows.
    def component_uri(part: str) -> URIRef:
        return to_uri(f"{part}-Component")

    consumes = set()
    produces = set()

    exchanges = set() # with the structure ( (component, capability, failure probability), item, (component, capability, failure probability) )

    print("\n--- Parts ---")
    for part, ports in parts.items():
        print(f"Part: {part}")
        for port, (direction, item) in ports.items():
            print(f"\t{direction} port: {port} ({item})")
            (consumes if direction == "in" else produces).add((component_uri(part), to_uri(part), to_uri(item)))

    for end1, end2 in connections:
        for part, port in (end1, end2):
            if port not in parts.get(part, {}):
                raise ValueError(f"Connection refers to unknown port '{part}'.'{port}'")

        directions = {parts[part][port][0] for part, port in (end1, end2)}
        if directions != {"in", "out"}:
            raise ValueError(f"Connection {end1} to {end2} must connect an out port to an in port")

        # the out port is the source, regardless of the order in which the ends are written
        source, target = (end1, end2) if parts[end1[0]][end1[1]][0] == "out" else (end2, end1)
        item = parts[source[0]][source[1]][1]
        if parts[target[0]][target[1]][1] != item:
            raise ValueError(f"Connection {source} to {target} connects ports of different item types")

        # the model has no failure probabilities
        exchanges.add(((component_uri(source[0]), to_uri(source[0]), 0.0),
                       to_uri(item),
                       (component_uri(target[0]), to_uri(target[0]), 0.0)))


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
