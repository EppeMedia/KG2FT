import sys
from adapters import capella_import
from synthesis import synthesize_fault_tree
import pathlib

ENDPOINT = "http://localhost:7200/repositories/rams_ontology"
ONTOLOGY_PREFIX = "http://www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/rams_ontology/"

def run():

    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} [aird_path] [pbfl_file_paths...]. Please specify a file path to the Capella model and the PBFL files you wish to generate an FTA for. Exiting.")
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

    for i in range(0, len(pbfl_paths)):

        pbfl_path = pbfl_paths[i]
        tle_uid = tle_uids[i]

        synthesize_fault_tree.synthesize(ENDPOINT, ONTOLOGY_PREFIX, f"{ONTOLOGY_PREFIX}{tle_uid}", model_path)

        # for each TLE, construct a BFL file from the generated Galileo file and the partial-BFL file
        galileo_file_path = f"out/{tle_uid}.galileo"

        galileo_file_contents = []
        pbfl_file_contents = []

        with open(galileo_file_path, "r") as f:
            galileo_file_contents = f.readlines()

        with open(pbfl_path, "r") as f:
            pbfl_file_contents = f.readlines()

        # TODO: concatenate and write
        with open(f"out/{tle_uid}.bfl", "w") as f:
            f.writelines(galileo_file_contents)
            f.write("\r\n---\r\n")
            f.writelines(pbfl_file_contents)
            print(f"Wrote BFL file to {working_dir}/out/{tle_uid}.bfl")

if __name__ == "__main__":
    run()
