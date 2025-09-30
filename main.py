import sys
import upload_model
import synthesize_fault_tree

def run():
    if len(sys.argv) != 2:
        print(f"Usage: {sys.argv[0]} [path_to_aird]. Please specify a file path to the Capella model. Exiting.")
        exit()

    model_path = sys.argv[1]

    # upload the model
    upload_model.upload(model_path)
    synthesize_fault_tree.synthesize("www.semanticweb.org/m.a.ntagengerwa/ontologies/2025/0/rams_ontology/Drive-System")

if __name__ == "__main__":
    run()
