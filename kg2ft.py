import sys

from synthesis import synthesize_fault_tree


# from ..synthesis import synthesize_fault_tree


def run():

    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} [endpoint] [UUID]. Please specify a knowledge graph SPARQL endpoint, and a UUID to generate a fault tree for. Exiting.")
        exit()

    endpoint = sys.argv[1]
    UUID = sys.argv[2]

    synthesize_fault_tree.synthesize(endpoint, UUID)

if __name__ == "__main__":
    run()
