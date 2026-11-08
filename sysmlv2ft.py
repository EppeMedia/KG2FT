import sys
from adapters import sysmlv2_import
from synthesis import synthesize_fault_tree
from kg2ft.Utils import pop_flag
import pathlib

# Point these at your own GraphDB repository, same as capella2ft.py.
ENDPOINT = "http://localhost:7200/repositories/kg2ft"
ONTOLOGY_PREFIX = "http://www.semanticweb.org/erfan/ontologies2/2026/0/kg2ft/"


def run():

    include_channels = pop_flag(sys.argv, "--channels")
    ignore_mandatory = pop_flag(sys.argv, "--ignore-mandatory")
    ignore_ports = pop_flag(sys.argv, "--ignore-ports")
    compact = pop_flag(sys.argv, "--compact")

    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} [--channels] [--ignore-mandatory] [--ignore-ports] [--compact] [root_sysml_path] [pbfl_file_paths...] "
              f"(pbfl files are optional). Please specify a file path to the "
              f"root .sysml file (the one that imports the other module "
              f"packages, e.g. 07_TrainingFactory.sysml). "
              f"A capability name (e.g. ExtendStore) may be given instead of a .pbfl file "
              f"to generate only that fault tree. Exiting.")
        exit()

    print(sys.argv)

    working_dir = pathlib.Path().resolve()
    out_dir = working_dir / "out"
    out_dir.mkdir(exist_ok=True)
    model_path = sys.argv[1]

    print("Using root SysML v2 file:", model_path)

    pbfl_paths = []
    tle_uids = []
    for i in range(2, len(sys.argv)):
        pbfl_path = sys.argv[i]
        pbfl_paths.append(pbfl_path)
        tle_uid = pathlib.Path(pbfl_path).stem
        tle_uids.append(tle_uid)


    sysmlv2_import.upload(model_path, ENDPOINT, ONTOLOGY_PREFIX, overwrite=True)

    if not pbfl_paths:
        synthesize_fault_tree.synthesize(ENDPOINT, ONTOLOGY_PREFIX, None, model_path, include_channels, ignore_mandatory, ignore_ports=ignore_ports, compact=compact)
        print(f"Fault tree(s) written under {out_dir} as .galileo files. "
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
            galileo_file_path = out_dir / f"{tree_name}.galileo"
            print(f"Wrote fault tree to {galileo_file_path}")

            galileo_file_contents = []
            pbfl_file_contents = []

            with open(galileo_file_path, "r") as f:
                galileo_file_contents = f.readlines()

            with open(pbfl_path, "r") as f:
                pbfl_file_contents = f.readlines()

            bfl_file_path = out_dir / f"{tree_name}.bfl"
            with open(bfl_file_path, "w") as f:
                f.writelines(galileo_file_contents)
                f.write("\r\n---\r\n")
                f.writelines(pbfl_file_contents)
                print(f"Wrote BFL file to {bfl_file_path}")


if __name__ == "__main__":
    run()
