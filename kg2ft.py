import sys
from synthesis import synthesize_fault_tree

def run():

    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} [endpoint] [UUID_prefix] [?UUID]. Please specify a knowledge graph SPARQL endpoint, and a prefix for the UUIDs. You may optionally specify the UUID of a capability to generate a single fault tree for. Exiting...")
        exit()

    endpoint = sys.argv[1]
    PREFIX = sys.argv[2]
    UUID = sys.argv[3] if len(sys.argv) > 3 else None

    synthesize_fault_tree.synthesize(endpoint, PREFIX, UUID)

if __name__ == "__main__":
    run()
