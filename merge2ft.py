import sys
import pathlib
import requests
from io import StringIO
import pandas as pd
from adapters import capella_import, sysmlv2_import
from synthesis import synthesize_fault_tree
from kg2ft.Utils import pop_flag, trim_label
from capella2ft import ENDPOINT, ONTOLOGY_PREFIX

# Merges several Capella (.aird) and SysML v2 (.sysml) models into one knowledge graph.
# Elements with the same name in different models are the same element.

def select(endpoint: str, prefix: str, where: str, variables: str) -> pd.DataFrame:

    query = f"""
        PREFIX rdf: <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
        PREFIX : <{prefix}>
        SELECT DISTINCT {variables} WHERE {{ {where} }}
    """
    return pd.read_csv(StringIO(requests.post(endpoint, {"query": query}).text))

# capability to failure probability, and capability to components that have it
def snapshot(endpoint: str, prefix: str):

    rows = select(endpoint, prefix, "?s :failureProbability ?fp. OPTIONAL { ?c :has ?s. }", "?s ?fp ?c")

    failure_probabilities = {row["s"]: float(row["fp"]) for _, row in rows.iterrows()}
    owners = dict()
    for _, row in rows.dropna(subset=["c"]).iterrows():
        owners.setdefault(row["s"], set()).add(row["c"])

    return failure_probabilities, owners

# checks of the merged knowledge graph for the ways merging can go wrong silently
def merge_checks(endpoint: str, prefix: str) -> list:

    issues = []

    # a capability that gets no input in any model
    leaves = select(endpoint, prefix, """
        ?c rdf:type :Component. ?c :has ?f.
        FILTER NOT EXISTS { ?i rdf:type :InputInterface. ?i :component_capabilities ?f. }
        FILTER NOT EXISTS { ?g :enables ?f. }""", "?f")
    if len(leaves):
        issues.append("capabilities without any input in the merged models (check that none is a placeholder for a missing model): "
                      + ", ".join(sorted(trim_label(f) for f in leaves["f"])))

    # names that only differ in case, spaces, '_' or '-' 
    names = select(endpoint, prefix, """
        { ?x rdf:type :Component. } UNION { ?c rdf:type :Component. ?c :has ?x. }
        UNION { ?x rdf:type :ResourceType. } UNION { ?x rdf:type :Mode. }""", "?x")
    similar = dict()
    for x in names["x"]:
        similar.setdefault(trim_label(x).lower().replace("-", "").replace("_", ""), set()).add(trim_label(x))
    for group in similar.values():
        if len(group) > 1:
            issues.append(f"similar names are different elements: {', '.join(sorted(group))}")

    # a mode with the same name in two regions becomes one mode, and the mode configurations are then wrong
    regions = select(endpoint, prefix, "?m rdf:type :Mode. ?m :inRegion ?r.", "?m ?r")
    for mode, rows in regions.groupby("m"):
        if len(rows) > 1:
            issues.append(f"mode {trim_label(mode)} is in more than one region: {', '.join(sorted(trim_label(r) for r in rows['r']))}")

    return issues

def run():

    include_channels = pop_flag(sys.argv, "--channels")
    ignore_ports = pop_flag(sys.argv, "--ignore-ports")
    compact = pop_flag(sys.argv, "--compact")

    model_paths = [a for a in sys.argv[1:] if a.endswith((".aird", ".sysml"))]
    pbfl_paths = [a for a in sys.argv[1:] if not a.endswith((".aird", ".sysml"))]

    if len(model_paths) < 1:
        print(f"Usage: {sys.argv[0]} [--channels] [--ignore-ports] [--compact] model_paths... [pbfl_file_paths...]. Give the .aird and/or root .sysml files of all models to merge; elements with the same name are the same element. The repository is emptied first. A capability name (e.g. ExtendStore) may be given instead of a .pbfl file to generate only that fault tree. Exiting.")
        exit()

    working_dir = pathlib.Path().resolve()
    (working_dir / "out").mkdir(exist_ok=True)

    # start from an empty repository, so only these models are merged
    requests.delete(f"{ENDPOINT}/statements").raise_for_status()

    issues = []

    for model_path in model_paths:

        before, _ = snapshot(ENDPOINT, ONTOLOGY_PREFIX)

        print("Uploading model:", model_path)
        adapter = capella_import if model_path.endswith(".aird") else sysmlv2_import
        adapter.upload(model_path, ENDPOINT, ONTOLOGY_PREFIX, overwrite=True)

        # the last model uploaded decides the failure probability
        after, _ = snapshot(ENDPOINT, ONTOLOGY_PREFIX)
        for capability in sorted(set(before) & set(after)):
            if before[capability] != after[capability]:
                issues.append(f"conflicting failure probability for {trim_label(capability)}: {before[capability]} is replaced by {after[capability]} from {pathlib.Path(model_path).name}")

    _, owners = snapshot(ENDPOINT, ONTOLOGY_PREFIX)
    for capability in sorted(owners):
        if len(owners[capability]) > 1:
            issues.append(f"{trim_label(capability)} belongs to more than one component: {', '.join(sorted(trim_label(c) for c in owners[capability]))}")

    issues += merge_checks(ENDPOINT, ONTOLOGY_PREFIX)
    print(f"\n--- Merge checks: {len(issues)} warning(s) ---")
    for issue in issues:
        print(f"WARNING: {issue}")
    print()

    if not pbfl_paths:
        synthesize_fault_tree.synthesize(ENDPOINT, ONTOLOGY_PREFIX, None, None, include_channels, ignore_ports=ignore_ports, compact=compact)
        print(f"Fault tree(s) written under {working_dir}/out/ as .galileo files. "
              f"No .pbfl files were given, so no .bfl query files were produced.")
        return

    for pbfl_path in pbfl_paths:

        tle_uid = pathlib.Path(pbfl_path).stem
        tree_names = synthesize_fault_tree.synthesize(ENDPOINT, ONTOLOGY_PREFIX, f"{ONTOLOGY_PREFIX}{tle_uid}", None, include_channels, ignore_ports=ignore_ports, compact=compact)

        # an argument that is not a .pbfl file is a capability name
        if not pbfl_path.endswith(".pbfl"):
            continue

        # one fault tree per operating-mode configuration
        for tree_name in tree_names:
            with open(f"out/{tree_name}.galileo", "r") as f:
                galileo_file_contents = f.readlines()
            with open(pbfl_path, "r") as f:
                pbfl_file_contents = f.readlines()
            with open(f"out/{tree_name}.bfl", "w") as f:
                f.writelines(galileo_file_contents)
                f.write("\r\n---\r\n")
                f.writelines(pbfl_file_contents)
            print(f"Wrote BFL file to {working_dir}/out/{tree_name}.bfl")

if __name__ == "__main__":
    run()
