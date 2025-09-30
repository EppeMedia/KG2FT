import sys
import upload_model
import synthesize_fault_tree

def run():

    print(" ".join(sys.argv[0:]))

    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} [path_to_aird] [pbfl_file_paths]. Please specify a file path to the Capella model and the PBFL files you wish to generate an FTA for. Exiting.")
        exit()

    model_path = sys.argv[1]

    pbfl_paths = []
    tle_uids = []
    for i in range(2, len(sys.argv)):

        pbfl_path = sys.argv[i]
        pbfl_paths.append(pbfl_path)

        tle_uid = f"www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/rams_ontology/{pbfl_path.split('/')[-1].split('.pbfl')[0]}"
        tle_uids.append(tle_uid)

    # upload the model
    upload_model.upload(model_path)

    for i in range(0, len(pbfl_paths)):

        pbfl_path = pbfl_paths[i]
        tle_uid = tle_uids[i]

        synthesize_fault_tree.synthesize(tle_uid)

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

if __name__ == "__main__":
    run()
