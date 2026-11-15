import pathlib
import re

import requests
from rdflib import Graph, RDF, Namespace, URIRef, Literal

from kg2ft.Utils import trim_label


# Regexes (regular expressions) for the supported textual subset

PACKAGE_RE = re.compile(r'\bpackage\s+([A-Za-z_][A-Za-z0-9_]*)\s*\{')
IMPORT_RE = re.compile(r'\b(?:private\s+|public\s+)?import\s+([A-Za-z_][A-Za-z0-9_]*)\s*::\s*\*\s*;')

ITEM_DEF_RE = re.compile(
    r'\bitem\s+def\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?::>\s*([A-Za-z_][A-Za-z0-9_]*))?\s*;'
)

ACTION_DEF_START_RE = re.compile(r'\baction\s+def\s+([A-Za-z_][A-Za-z0-9_]*)\s*')
PART_DEF_START_RE = re.compile(r'\bpart\s+def\s+([A-Za-z_][A-Za-z0-9_]*)\s*')

# `in item pwr : Power_24V;`, or `in en;` without an item (the input of an enable relation)
IN_PARAM_RE = re.compile(r'\bin\s+(?:item\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*(?::\s*([A-Za-z_][A-Za-z0-9_]*))?\s*;')
OUT_PARAM_RE = re.compile(r'\bout\s+(?:item\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*(?::\s*([A-Za-z_][A-Za-z0-9_]*))?\s*;')

# if a future model adds `attribute failureProbability : Real = 0.01;`
# inside an action def body
ACTION_FAILPROB_RE = re.compile(
    r'\battribute\s+failureProbability\s*(?::\s*[A-Za-z_][A-Za-z0-9_]*)?\s*=\s*([0-9.eE+\-]+)\s*;'
)

# `perform action extendRetract : ExtendRetract;` (named usage) or `perform action : ExtendRetract;`
PERFORM_ACTION_RE = re.compile(r'\bperform\s+action\s*(?:([A-Za-z_][A-Za-z0-9_]*)\s*)?:\s*([A-Za-z_][A-Za-z0-9_]*)\s*;')
SUBPART_RE = re.compile(r'\bpart\s+([A-Za-z_][A-Za-z0-9_]*)\s*:\s*([A-Za-z_][A-Za-z0-9_]*)\s*;')

# `flow of Item from a.b.c to d.e.f;`, or `[succession] flow Name from a.b.en to d.e.en;` (an enable relation);
# the flow ends with `;` or with a `{ ... }` body (e.g. for @AvailableIn)
FLOW_RE = re.compile(
    r'\b(?:succession\s+)?flow\s+(?:(?!of\b|from\b)([A-Za-z_][A-Za-z0-9_]*)\s+)?(?:of\s+([A-Za-z_][A-Za-z0-9_]*)\s+)?'
    r'from\s+([A-Za-z_][A-Za-z0-9_.]*)\s+to\s+([A-Za-z_][A-Za-z0-9_.]*)\s*([;{])'
)

# operating modes: `state def Name parallel { state Region { state Mode; ... } ... }`
STATE_DEF_RE = re.compile(r'\bstate\s+def\s+([A-Za-z_][A-Za-z0-9_]*)\s*(parallel\s*)?\{')
STATE_RE = re.compile(r'\bstate\s+(?!def\b)([A-Za-z_][A-Za-z0-9_]*)\s*([;{])')

# `@AvailableIn { modes = (Modes::Region::Mode meta SysML::StateUsage, ...); }`
AVAILABLE_IN_RE = re.compile(r'@AvailableIn\s*\{\s*modes\s*=\s*([^;]*);\s*\}')
META_RE = re.compile(r'\bmeta\s+[A-Za-z_][A-Za-z0-9_:]*')
QUALIFIED_NAME_RE = re.compile(r'[A-Za-z_][A-Za-z0-9_]*(?:::[A-Za-z_][A-Za-z0-9_]*)*')


def _strip_comments(text: str) -> str:
    text = re.sub(r'//[^\n]*', '', text)
    text = re.sub(r'/\*.*?\*/', '', text, flags=re.DOTALL)
    return text


def _find_matching_brace(text: str, open_index: int) -> int:
    """text[open_index] must be '{'. Returns the index of the matching '}'."""
    depth = 0
    i = open_index
    n = len(text)
    while i < n:
        if text[i] == '{':
            depth += 1
        elif text[i] == '}':
            depth -= 1
            if depth == 0:
                return i
        i += 1
    raise ValueError(f"Unmatched brace starting at index {open_index}")


def sparql_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


# the modes named in the @AvailableIn annotations of a body (last segment of each qualified name)
def _available_in(body: str) -> set:
    modes = set()
    for m in AVAILABLE_IN_RE.finditer(body):
        for name in QUALIFIED_NAME_RE.findall(META_RE.sub('', m.group(1))):
            modes.add(name.split("::")[-1])
    return modes


# the states directly inside a body, as (name, body or None); nested states are skipped
def _child_states(body: str) -> list:
    states = []
    position = 0
    while (m := STATE_RE.search(body, position)) is not None:
        if m.group(2) == '{':
            close = _find_matching_brace(body, m.end() - 1)
            states.append((m.group(1), body[m.end():close]))
            position = close + 1
        else:
            states.append((m.group(1), None))
            position = m.end()
    return states



# discover every .sysml file in the same directory as the root file, and map package name -> filepath

def _discover_packages(directory: pathlib.Path) -> dict:
    package_files = {}
    for filepath in sorted(directory.glob("*.sysml")):
        raw = filepath.read_text(encoding="utf-8")
        text = _strip_comments(raw)
        match = PACKAGE_RE.search(text)
        if match:
            package_files[match.group(1)] = filepath
        else:
            print(f"Warning: no `package Name {{` found in {filepath}, skipping.")
    return package_files



# parse one package's body text into item defs / action defs / part defs

def _parse_package_body(body: str, item_supertypes: dict, actions: dict, parts: dict, modes: dict):
    # operating modes: each region of a parallel state def is a group of modes, of which exactly one is active
    for m in STATE_DEF_RE.finditer(body):
        close = _find_matching_brace(body, m.end() - 1)
        state_body = body[m.end():close]

        if m.group(2): # parallel: the child states are the regions
            regions = [(region, region_body or "") for region, region_body in _child_states(state_body)]
        else: # a single region named after the state def
            regions = [(m.group(1), state_body)]

        for region, region_body in regions:
            for mode, _ in _child_states(region_body):
                modes[mode] = region

    for m in ITEM_DEF_RE.finditer(body):
        name, supertype = m.group(1), m.group(2)
        item_supertypes[name] = supertype

    for m in ACTION_DEF_START_RE.finditer(body):
        name = m.group(1)
        rest_start = m.end()
        j = rest_start
        while j < len(body) and body[j].isspace():
            j += 1
        if j < len(body) and body[j] == '{':
            close = _find_matching_brace(body, j)
            action_body = body[j + 1:close]
        else:
            action_body = ""

        # a parameter without an item has the type None
        inputs = [(pname, ptype or None) for pname, ptype in IN_PARAM_RE.findall(action_body)]
        outputs = [(pname, ptype or None) for pname, ptype in OUT_PARAM_RE.findall(action_body)]
        fp_match = ACTION_FAILPROB_RE.search(action_body)
        failure_probability = float(fp_match.group(1)) if fp_match else 0.0

        if name in actions:
            print(f"Warning: action def {name} defined more than once; keeping the first definition.")
            continue
        actions[name] = {
            "inputs": inputs,
            "outputs": outputs,
            "failure_probability": failure_probability,
            "modes": _available_in(action_body),
        }

    for m in PART_DEF_START_RE.finditer(body):
        name = m.group(1)
        rest_start = m.end()
        j = rest_start
        while j < len(body) and body[j].isspace():
            j += 1
        if j < len(body) and body[j] == '{':
            close = _find_matching_brace(body, j)
            part_body = body[j + 1:close]
        else:
            part_body = ""

        # performed action usage name -> action def (an unnamed usage is referred to by the action def name)
        performs = {usage or action: action for usage, action in PERFORM_ACTION_RE.findall(part_body)}
        subparts = {inst: type_name for inst, type_name in SUBPART_RE.findall(part_body)}

        flows = [] # (resource or None, source path, target path, modes)
        for f in FLOW_RE.finditer(part_body):
            flow_modes = set()
            if f.group(5) == '{':
                close = _find_matching_brace(part_body, f.end() - 1)
                flow_modes = _available_in(part_body[f.end():close])
            flows.append((f.group(2), f.group(3), f.group(4), flow_modes))

        if name in parts:
            print(f"Warning: part def {name} defined more than once; keeping the first definition.")
            continue
        parts[name] = {
            "performs": performs,
            "subparts": subparts,
            "flows": flows,
        }


# follow imports from the root file, parsing each file exactly once

def parse_model(root_path: str):
    root_path = pathlib.Path(root_path).resolve()
    directory = root_path.parent

    package_files = _discover_packages(directory)

    item_supertypes = {}
    actions = {}
    parts = {}
    modes = {} # mode -> region

    visited_files = set()

    def parse_file(filepath: pathlib.Path):
        filepath = filepath.resolve()
        if filepath in visited_files:
            return
        visited_files.add(filepath)

        raw = filepath.read_text(encoding="utf-8")
        text = _strip_comments(raw)

        pkg_match = PACKAGE_RE.search(text)
        if not pkg_match:
            print(f"Warning: {filepath} has no package declaration, skipping.")
            return

        body_start = pkg_match.end() - 1
        body_end = _find_matching_brace(text, body_start)
        body = text[body_start + 1:body_end]

        _parse_package_body(body, item_supertypes, actions, parts, modes)

        for imp_match in IMPORT_RE.finditer(body):
            imported_pkg = imp_match.group(1)
            imported_file = package_files.get(imported_pkg)
            if imported_file is None:
                print(f"Warning: {filepath} imports package '{imported_pkg}', "
                      f"but no .sysml file in {directory} declares that package. Skipping this import.")
                continue
            parse_file(imported_file)

    parse_file(root_path)

    print(f"\n--- Parsed {len(visited_files)} .sysml file(s) ---")
    for f in sorted(visited_files):
        print(f"  {f.name}")

    return item_supertypes, actions, parts, modes


# resolve a flow endpoint path to (component_type, action_name, param_name)

# Path shape: <instance-hop>* . <ActionName> . <ParamName>
# We resolve leading segments as nested part-instance hops for as long as
# more than 2 segments remain; the final 2 segments are always the action
# name and the parameter name on that action.

def _resolve_flow_endpoint(owner_part_def: str, path: str, parts: dict):
    """Returns (component_type, action_name, param_name) or None (with a
    printed reason) if the path could not be resolved."""

    segments = path.split(".")

    if len(segments) < 2:
        print(f"Error: flow endpoint '{path}' in part def {owner_part_def} has no "
              f"Action.param suffix (expected at least 'Action.param'). Skipping.")
        return None

    current_def = owner_part_def
    i = 0
    # walk instance hops while more than 2 segments remain after this one
    while len(segments) - i > 2:
        seg = segments[i]
        subparts = parts.get(current_def, {}).get("subparts", {})
        if seg not in subparts:
            print(f"Error: in part def {owner_part_def}, flow endpoint '{path}' -- "
                  f"'{seg}' is not a known part instance of {current_def}. Skipping.")
            return None
        current_def = subparts[seg]
        i += 1

    action_name, param_name = segments[i], segments[i + 1]
    return current_def, action_name, param_name


def _lookup_param(component_type: str, action_usage: str, param_name: str, direction: str, actions: dict, parts: dict):
    """direction is 'in' or 'out'. Returns (action def, item type) of that parameter, with
    item type None for a parameter without an item, or None with a printed reason if it can't be found."""

    action_name = parts.get(component_type, {}).get("performs", {}).get(action_usage)
    if action_name is None:
        print(f"Error: action '{action_usage}' is not performed by part def {component_type}.")
        return None

    key = "inputs" if direction == "in" else "outputs"
    for (pname, ptype) in actions.get(action_name, {}).get(key, []):
        if pname == param_name:
            return action_name, ptype

    print(f"Error: action def {action_name} has no {direction} parameter named '{param_name}'.")
    return None


def _is_subtype_or_equal(candidate_type: str, target_type: str, item_supertypes: dict) -> bool:
    t = candidate_type
    seen = set()
    while t is not None and t not in seen:
        if t == target_type:
            return True
        seen.add(t)
        t = item_supertypes.get(t)
    return False



# build (component, capability, resource) triples for every flow

def _build_exchanges(item_supertypes: dict, actions: dict, parts: dict, modes: dict):
    """Returns (consumes, produces, exchanges, ports, channel_modes, enables, enable_ports):
    consumes/produces: {(component, capability, resource)}
    exchanges: {((src_comp, src_cap, src_fp), resource, (tgt_comp, tgt_cap, tgt_fp))}
    ports: (src_cap, resource, tgt_cap) -> the input ports of the consumer
    channel_modes: (src_cap, resource, tgt_cap) -> the modes of the flows
    enables: {((src_comp, src_cap, src_fp), (tgt_comp, tgt_cap, tgt_fp))}, flows between parameters without an item
    enable_ports: (src_cap, tgt_cap) -> the input ports of the enabled capability
    Every flow maps to exactly ONE exchange or enable relation (the model states the exact
    action/parameter on each side, so there is nothing left to disambiguate).
    An input port is an `in` parameter of an action def: flows into the same parameter share a port."""

    consumes = set()
    produces = set()
    exchanges = set()
    ports = dict()
    channel_modes = dict()
    enables = set()
    enable_ports = dict()

    for owner_part_def, info in parts.items():
        for (resource, src_path, tgt_path, flow_modes) in info["flows"]:

            src = _resolve_flow_endpoint(owner_part_def, src_path, parts)
            tgt = _resolve_flow_endpoint(owner_part_def, tgt_path, parts)

            if src is None or tgt is None:
                continue  # reason already printed by _resolve_flow_endpoint

            src_component, src_usage, src_param = src
            tgt_component, tgt_usage, tgt_param = tgt

            src_lookup = _lookup_param(src_component, src_usage, src_param, "out", actions, parts)
            tgt_lookup = _lookup_param(tgt_component, tgt_usage, tgt_param, "in", actions, parts)

            if src_lookup is None or tgt_lookup is None:
                print(f"  (from flow from {src_path} to {tgt_path} in {owner_part_def}) -- skipping.")
                continue

            src_action, out_type = src_lookup
            tgt_action, in_type = tgt_lookup

            src_fp = actions.get(src_action, {}).get("failure_probability", 0.0)
            tgt_fp = actions.get(tgt_action, {}).get("failure_probability", 0.0)

            port = f"{tgt_action}_{tgt_param}_InputPort"

            for mode in flow_modes - modes.keys():
                print(f"Warning: flow from {src_path} to {tgt_path} is available in unknown mode '{mode}'; ignoring it.")
            flow_modes = flow_modes & modes.keys()

            # a flow between parameters without an item: its source enables its target
            if resource is None and out_type is None and in_type is None:
                enables.add(((src_component, src_action, src_fp), (tgt_component, tgt_action, tgt_fp)))
                enable_ports.setdefault((src_action, tgt_action), set()).add(port)

                if flow_modes:
                    print(f"Warning: the flow from {src_path} to {tgt_path} has no item, so it is an enable relation; "
                          f"its modes are not applied to it.")
                continue

            if resource is None:
                resource = out_type or in_type
                if resource is None or out_type is None or in_type is None:
                    print(f"Error: flow from {src_path} to {tgt_path} in {owner_part_def} connects a parameter with an item "
                          f"to one without -- skipping.")
                    continue

            # sanity check

            if out_type != resource and not _is_subtype_or_equal(resource, out_type, item_supertypes):
                print(f"Warning: flow states '{resource}' but {src_component}.{src_action}.{src_param} "
                      f"is declared as out item : {out_type}. Using the flow's stated type ({resource}).")
            if in_type != resource and not _is_subtype_or_equal(resource, in_type, item_supertypes):
                print(f"Warning: flow states '{resource}' but {tgt_component}.{tgt_action}.{tgt_param} "
                      f"is declared as in item : {in_type}. Using the flow's stated type ({resource}).")

            produces.add((src_component, src_action, resource))
            consumes.add((tgt_component, tgt_action, resource))
            exchanges.add((
                (src_component, src_action, src_fp),
                resource,
                (tgt_component, tgt_action, tgt_fp),
            ))

            ports.setdefault((src_action, resource, tgt_action), set()).add(port)
            channel_modes.setdefault((src_action, resource, tgt_action), set()).update(flow_modes)

    return consumes, produces, exchanges, ports, channel_modes, enables, enable_ports



# build the RDF graph 

def _build_graph(prefix: str, model_path: str, consumes: set, produces: set, exchanges: set,
                  parts: dict, ports: dict, channel_modes: dict, enables: set, enable_ports: dict,
                  actions: dict, modes: dict):

    def to_uri(name: str) -> URIRef:
        clean_name = "-".join(name.split())
        return URIRef(f"{prefix}{clean_name}")

    g = Graph()
    EX = Namespace(prefix)

    def meta_tags(uri: URIRef, discardable=False):
        if isinstance(uri, URIRef):
            g.add((uri, EX.fromSource, Literal(f'"{model_path}"')))
            if discardable:
                g.add((uri, EX.isDiscardable, Literal(True)))

    for component_name, info in parts.items():
        comp_uri = to_uri(component_name)
        g.add((comp_uri, RDF.type, EX.Component))
        for action_name in info["performs"].values():
            g.add((comp_uri, EX.has, to_uri(action_name)))
            g.add((to_uri(action_name), RDF.type, EX.Capability))

    for e in exchanges:
        source = e[0]
        item = e[1]
        target = e[2]

        source_uri = (to_uri(source[0]), to_uri(source[1]), source[2])
        target_uri = (to_uri(target[0]), to_uri(target[1]), target[2])
        item_uri = to_uri(item)

        comp_cap_name = f"{trim_label(source_uri[0])}_{trim_label(source_uri[1])}"

        channel = to_uri(f"{comp_cap_name}_{trim_label(item_uri)}_{trim_label(target_uri[1])}_Channel")
        g.add((channel, RDF.type, EX.Channel))
        g.add((channel, EX.accommodates, item_uri))
        for mode in channel_modes[(source[1], item, target[1])]:
            g.add((channel, EX.availableIn, to_uri(mode)))

        cons = to_uri(f"{trim_label(channel)}_{trim_label(item_uri)}_Cons")
        g.add((cons, RDF.type, EX.Capability))
        g.add((channel, EX.has, cons))
        g.add((cons, EX.consumes, item_uri))

        prod = to_uri(f"{trim_label(channel)}_{trim_label(item_uri)}_Prod")
        g.add((prod, RDF.type, EX.Capability))
        g.add((channel, EX.has, prod))
        g.add((prod, EX.produces, item_uri))

        output_interface = to_uri(f"{comp_cap_name}_{trim_label(item_uri)}_{trim_label(channel)}_OutputInterface")
        g.add((output_interface, RDF.type, EX.OutputInterface))
        g.add((output_interface, EX.component, source_uri[0]))
        g.add((output_interface, EX.component_capabilities, source_uri[1]))
        g.add((output_interface, EX.mediates, item_uri))
        g.add((output_interface, EX.channel, channel))
        g.add((output_interface, EX.channel_capabilities, cons))

        input_interface = to_uri(f"{trim_label(channel)}_{trim_label(item_uri)}_{trim_label(target_uri[1])}_InputInterface")
        g.add((input_interface, RDF.type, EX.InputInterface))
        g.add((input_interface, EX.component, target_uri[0]))
        g.add((input_interface, EX.component_capabilities, target_uri[1]))
        g.add((input_interface, EX.mediates, item_uri))
        g.add((input_interface, EX.channel, channel))
        g.add((input_interface, EX.channel_capabilities, prod))
        for port in ports[(source[1], item, target[1])]:
            g.add((to_uri(port), RDF.type, EX.Port))
            g.add((input_interface, EX.port, to_uri(port)))

        g.add((source_uri[0], EX.has, source_uri[1]))
        g.add((target_uri[0], EX.has, target_uri[1]))

        g.add((source_uri[0], RDF.type, EX.Component))
        g.add((source_uri[1], RDF.type, EX.Capability))
        g.add((item_uri, RDF.type, EX.ResourceType))
        g.add((target_uri[0], RDF.type, EX.Component))
        g.add((target_uri[1], RDF.type, EX.Capability))

        g.add((source_uri[1], EX.provides, cons))
        g.add((target_uri[1], EX.providedBy, prod))

        g.add((source_uri[1], EX.failureProbability, Literal(source[2])))
        g.add((target_uri[1], EX.failureProbability, Literal(target[2])))

    # add all the enable relations
    for source, target in enables:
        g.add((to_uri(source[1]), EX.enables, to_uri(target[1])))

        # the input port of the enabled capability that the enable relation arrives at
        for port in enable_ports[(source[1], target[1])]:
            g.add((to_uri(port), RDF.type, EX.Port))
            g.add((to_uri(port), EX.portOf, to_uri(target[1])))
            g.add((to_uri(source[1]), EX.enablesAt, to_uri(port)))

        for c in (source, target):
            g.add((to_uri(c[0]), RDF.type, EX.Component))
            g.add((to_uri(c[1]), RDF.type, EX.Capability))
            g.add((to_uri(c[0]), EX.has, to_uri(c[1])))
            g.add((to_uri(c[1]), EX.failureProbability, Literal(c[2])))

    # add the operating modes and the modes in which a capability is available
    for mode, region in modes.items():
        g.add((to_uri(mode), RDF.type, EX.Mode))
        g.add((to_uri(mode), EX.inRegion, to_uri(region)))

    used_capabilities = {e[0][1] for e in exchanges} | {e[2][1] for e in exchanges} \
                        | {e[0][1] for e in enables} | {e[1][1] for e in enables}
    for capability in used_capabilities:
        for mode in actions.get(capability, {}).get("modes", set()):
            if mode in modes:
                g.add((to_uri(capability), EX.availableIn, to_uri(mode)))
            else:
                print(f"Warning: action def {capability} is available in unknown mode '{mode}'; ignoring it.")

    for c in consumes:
        c_comp, c_cap, c_res = to_uri(c[0]), to_uri(c[1]), to_uri(c[2])
        g.add((c_comp, RDF.type, EX.Component))
        g.add((c_cap, RDF.type, EX.Capability))
        g.add((c_res, RDF.type, EX.ResourceType))
        g.add((c_comp, EX.has, c_cap))
        g.add((c_cap, EX.consumes, c_res))

    for p in produces:
        p_comp, p_cap, p_res = to_uri(p[0]), to_uri(p[1]), to_uri(p[2])
        g.add((p_comp, RDF.type, EX.Component))
        g.add((p_cap, RDF.type, EX.Capability))
        g.add((p_res, RDF.type, EX.ResourceType))
        g.add((p_comp, EX.has, p_cap))
        g.add((p_cap, EX.produces, p_res))

    return g, meta_tags


# upload 


def upload(model_path: str, endpoint: str, prefix: str, overwrite: bool = False):

    item_supertypes, actions, parts, modes = parse_model(model_path)

    print("\n--- Components ---")
    for component_name, info in parts.items():
        print(f"Component: {component_name}")
        for action_name in info["performs"].values():
            print(f"\tAllocated function: {action_name}")

    consumes, produces, exchanges, ports, channel_modes, enables, enable_ports = _build_exchanges(item_supertypes, actions, parts, modes)
    print(f"\n--- Found {len(exchanges)} resource exchange(s) from {len(parts)} part def(s) ---")
    print(f"--- Found {len(enables)} enable relations in model: {', '.join(sorted(f'{s[1]} -> {t[1]}' for s, t in enables))} ---")
    print(f"--- Found {len(modes)} operating modes in model: {', '.join(sorted(modes))} ---")

    g, meta_tags = _build_graph(prefix, model_path, consumes, produces, exchanges, parts,
                                ports, channel_modes, enables, enable_ports, actions, modes)

    deleteFP = []
    for s, p, o in g:
        meta_tags(s, discardable=True)
        meta_tags(o, discardable=True)
        if p == URIRef(f"{prefix}failureProbability"):
            deleteFP.append(f":{trim_label(str(s))}")

    url = f"{endpoint}/statements"
    headers = {
        "Content-Type": "application/x-www-form-urlencoded",
        "Accept": "application/sparql-results+json",
    }

    if overwrite:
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

        # delete old input ports, enable relations and operating modes from this source
        for predicate in ("port", "enables", "enablesAt", "portOf", "availableIn", "inRegion"):
            stale_delete = f"""
                PREFIX : <{prefix}>
                DELETE WHERE {{
                    ?s :fromSource "{safe_source_literal}".
                    ?s :{predicate} ?o.
                }}
            """
            response = requests.post(url, data={'update': stale_delete}, headers=headers)
            print(f"Delete {predicate} operation response status:", response.status_code)
            response.raise_for_status()

        failprobsdelete = f"""
        PREFIX : <{prefix}>
        DELETE {{
          ?s :failureProbability ?o.
        }}
        WHERE {{
          VALUES ?s {{
            {chr(10).join(deleteFP)}
          }}
          OPTIONAL {{ ?s :failureProbability ?o }}
        }}
        """
        response = requests.post(url, data={'update': failprobsdelete}, headers=headers)
        print("Delete failure probabilities operation response status:", response.status_code)
        response.raise_for_status()

    all_triples = list(g)
    BATCH_SIZE = 500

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


# Standalone parse-only check (no GraphDB needed) 


if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("Usage: python sysmlv2_import.py <root.sysml> [--dry-run]")
        sys.exit(1)

    item_supertypes, actions, parts, modes = parse_model(sys.argv[1])

    print(f"\n{len(item_supertypes)} item def(s), {len(actions)} action def(s), {len(parts)} part def(s), "
          f"{len(modes)} mode(s) in {len(set(modes.values()))} region(s)")

    consumes, produces, exchanges, ports, channel_modes, enables, enable_ports = _build_exchanges(item_supertypes, actions, parts, modes)
    print(f"{len(consumes)} consumes triple(s), {len(produces)} produces triple(s), "
          f"{len(exchanges)} resource exchange(s), {len(enables)} enable relation(s)")

    # the producers of every input port; a port with several producers is where redundancy can be found
    port_producers = dict()
    for (producer, _, _), producer_ports in ports.items():
        for port in producer_ports:
            port_producers.setdefault(port, set()).add(producer)

    shared = sorted(port for port, producers in port_producers.items() if len(producers) > 1)
    print(f"{len(port_producers)} input port(s), {len(shared)} with more than one producer:")
    for port in shared:
        print(f"  {port}: {', '.join(sorted(port_producers[port]))}")