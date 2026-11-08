import sys
from adapters import capella_import
from synthesis import synthesize_fault_tree
from kg2ft.Utils import pop_flag
import pathlib

ENDPOINT = "http://localhost:7200/repositories/kg2ft"
ONTOLOGY_PREFIX = "http://www.semanticweb.org/erfan/ontologies/2026/0/kg2ft/"

def run():

    # channels as basic events
    include_channels = pop_flag(sys.argv, "--channels")
    ignore_mandatory = pop_flag(sys.argv, "--ignore-mandatory")
    ignore_ports = pop_flag(sys.argv, "--ignore-ports")
    compact = pop_flag(sys.argv, "--compact")

    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} [--channels] [--ignore-mandatory] [--ignore-ports] [--compact] [aird_path] [pbfl_file_paths...] (pbfl files are optional). Please specify a file path to the Capella model. Use --channels to add channel failures as basic events. Use --ignore-mandatory to ignore the Mandatory marks in the model. Use --ignore-ports to ignore the input ports and infer redundancy from the resource type. Use --compact to build each repeated subtree only once. A capability name (e.g. ExtendStore) may be given instead of a .pbfl file to generate only that fault tree. Exiting.")
        exit()

    print(sys.argv)

    working_dir = pathlib.Path().resolve()
    model_path = sys.argv[1]

    print("Using model path:", model_path)

    pbfl_paths = []
    tle_uids = []
    for i in range(2, len(sys.argv)):

        pbfl_path = sys.argv[i]
        pbfl_paths.append(pbfl_path)

        tle_uid = f"{pbfl_path.split('/')[-1].split('.pbfl')[0]}"
        tle_uids.append(tle_uid)

    # upload the model
    capella_import.upload(model_path, ENDPOINT, ONTOLOGY_PREFIX, overwrite=True)

    if not pbfl_paths:

        synthesize_fault_tree.synthesize(ENDPOINT, ONTOLOGY_PREFIX, None, model_path, include_channels, ignore_mandatory, ignore_ports=ignore_ports, compact=compact)
        print(f"Fault tree(s) written under {working_dir}/out/ as .galileo files. "
              f"No .pbfl files were given, so no .bfl query files were produced.")
        return

    for i in range(0, len(pbfl_paths)):

        pbfl_path = pbfl_paths[i]
        tle_uid = tle_uids[i]

        tree_names = synthesize_fault_tree.synthesize(ENDPOINT, ONTOLOGY_PREFIX, f"{ONTOLOGY_PREFIX}{tle_uid}", model_path, include_channels, ignore_mandatory, ignore_ports=ignore_ports, compact=compact)
        # an argument that is not a .pbfl file is a capability name
        if not pbfl_path.endswith(".pbfl"):
            print(f"'{pbfl_path}' is not a .pbfl file, so it is used as a capability name. No .bfl file is written for it.")
            continue

        # one fault tree per operating-mode configuration
        for tree_name in tree_names:
            galileo_file_path = f"out/{tree_name}.galileo"
            print(f"Wrote fault tree to {working_dir}/{galileo_file_path}")

            galileo_file_contents = []
            pbfl_file_contents = []

            with open(galileo_file_path, "r") as f:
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