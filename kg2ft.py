import sys
from synthesis import synthesize_fault_tree
from kg2ft.Utils import pop_flag

def run():

    include_channels = pop_flag(sys.argv, "--channels")
    ignore_mandatory = pop_flag(sys.argv, "--ignore-mandatory")
    ignore_ports = pop_flag(sys.argv, "--ignore-ports")
    compact = pop_flag(sys.argv, "--compact")

    if len(sys.argv) < 3:
        print(f"Usage: {sys.argv[0]} [--channels] [--ignore-mandatory] [--ignore-ports] [--compact] [endpoint] [UUID_prefix] [?UUID]. Please specify a knowledge graph SPARQL endpoint, and a prefix for the UUIDs. You may optionally specify the UUID of a capability to generate a single fault tree for. Use --ignore-mandatory to ignore the Mandatory marks in the model. Use --ignore-ports to ignore the input ports and infer redundancy from the resource type. Use --compact to build each repeated subtree only once. Exiting...")
        exit()

    endpoint = sys.argv[1]
    PREFIX = sys.argv[2]
    UUID = sys.argv[3]

    synthesize_fault_tree.synthesize(endpoint, PREFIX, UUID, None, include_channels, ignore_mandatory, ignore_ports=ignore_ports, compact=compact)

if __name__ == "__main__":
    run()
