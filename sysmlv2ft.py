import sys
from adapters import sysmlv2_import
from kg2ft.Config import ENDPOINT, ONTOLOGY_PREFIX, OUT_DIR
from synthesis import synthesize_fault_tree
import pathlib

def run():

    if len(sys.argv) < 2:
        print(f"Usage: {sys.argv[0]} [sysml_path] [?pbfl_file_paths...]. Please specify a file path to the SysMLv2 model and, optionally, the PBFL files you wish to generate an FTA for. Without PBFL files, the model is only uploaded. Exiting.")
        exit()

    print(sys.argv)

    model_path = sys.argv[1]

    print("Using model path:", model_path)

    pbfl_paths = []
    tle_uids = []
    for i in range(2, len(sys.argv)):

        pbfl_path = sys.argv[i]
        pbfl_paths.append(pbfl_path)

        tle_uid = pathlib.Path(pbfl_path).name.split('.pbfl')[0]
        tle_uids.append(tle_uid)

    # upload the model
    sysmlv2_import.upload(model_path, ENDPOINT, ONTOLOGY_PREFIX, overwrite=True)

    for i in range(0, len(pbfl_paths)):

        pbfl_path = pbfl_paths[i]
        tle_uid = tle_uids[i]

        synthesize_fault_tree.synthesize(ENDPOINT, ONTOLOGY_PREFIX, f"{ONTOLOGY_PREFIX}{tle_uid}", model_path)

        # for each TLE, construct a BFL file from the generated Galileo file and the partial-BFL file
        galileo_file_path = OUT_DIR / f"{tle_uid}.galileo"

        galileo_file_contents = []
        pbfl_file_contents = []

        with open(galileo_file_path, "r") as f:
            galileo_file_contents = f.readlines()

        with open(pbfl_path, "r") as f:
            pbfl_file_contents = f.readlines()

        bfl_file_path = OUT_DIR / f"{tle_uid}.bfl"
        with open(bfl_file_path, "w") as f:
            f.writelines(galileo_file_contents)
            f.write("\r\n---\r\n")
            f.writelines(pbfl_file_contents)
            print(f"Wrote BFL file to {bfl_file_path}")

if __name__ == "__main__":
    run()
