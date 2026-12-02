"""Generates SysMLv2 models for benchmarking KG2FT, in the subset that adapters/sysmlv2_import.py reads.

A model consists of:
- one part 'Top' that directly or indirectly depends on all other parts. Generate its fault tree with KG2FT;
- other parts that each produce exactly one item. Suppliers of the same item to the same consumer back each other up (AND gate), suppliers of different items are all needed (OR gate);
- shared suppliers, which have more than one consumer;
- backup suppliers, which produce the same item for the same consumers as the part they back up.

The seed and parameters are stored in the first line of the .sysml file.
"""

import argparse
import json
import random
from pathlib import Path

TOP = "Top"
OUTPUT_DIR = Path(__file__).resolve().parent


class Model:

    def __init__(self, item_of: dict, connections: list):
        self.item_of = item_of          # part -> the item it produces (Top produces nothing)
        self.connections = connections  # (supplier, consumer)

    @property
    def parts(self) -> list:
        return [TOP, *self.item_of]

    def suppliers_of(self, consumer: str) -> list:
        return [s for s, c in self.connections if c == consumer]

    def stats(self) -> dict:
        consumers = {part: [c for s, c in self.connections if s == part] for part in self.parts}
        paths = {}
        depth = {}

        def visit(part):
            # number of paths from Top to this part, and the longest of them (counted in parts)
            if part not in paths:
                paths[part] = 1 if part == TOP else sum(visit(c)[0] for c in consumers[part])
                depth[part] = 1 if part == TOP else 1 + max(depth[c] for c in consumers[part])
            return paths[part], depth[part]

        for part in self.parts:
            visit(part)

        groups = {}
        for supplier, consumer in self.connections:
            groups.setdefault((consumer, self.item_of[supplier]), []).append(supplier)

        return {
            "parts": len(self.parts),
            "connections": len(self.connections),
            "layers": max(depth.values()),
            "items": len(set(self.item_of.values())),
            # a supplier and its backup have the same item and consumers, and count as one
            "shared_suppliers": len({(self.item_of[part], frozenset(consumers[part])) for part in self.item_of if len(consumers[part]) > 1}),
            "redundant_inputs": sum(len(group) > 1 for group in groups.values()),
            # KG2FT unfolds every path, so this is the number of part nodes in the fault tree
            "fault_tree_parts": sum(paths.values()),
        }


def prototype() -> Model:
    """A small deterministic model with a shared supplier (S feeds A and B) and a backup supplier (M backup backs up M)."""
    item_of = {"A": "ItemA", "B": "ItemB", "S": "ItemS", "M": "ItemM", "M backup": "ItemM"}
    connections = [("A", TOP), ("B", TOP), ("S", "A"), ("S", "B"), ("M", "A"), ("M backup", "A")]
    return Model(item_of, connections)


def random_model(parts: int, layers: int, connections: int, backups: int = 0, shared: int = None, items: int = None, seed: int = 0) -> Model:
    """
    parts:       total number of parts, including Top
    layers:      number of layers; parts only supply parts in higher layers, so there are no cycles
    connections: total number of connections, at least parts - 1
    backups:     number of parts that are a backup of another part
    shared:      number of suppliers (a supplier and its backup count as one) with more than one consumer. Default: any number
    items:       number of different items. Default: every supplier (and its backup) has its own item
    """
    rng = random.Random(seed)

    if not 2 <= layers <= parts:
        raise ValueError("layers must be at least 2 and at most the number of parts")
    if connections < parts - 1:
        raise ValueError(f"{parts} parts need at least {parts - 1} connections")

    # spread the parts over the layers below Top
    names = [f"P{i + 1}" for i in range(parts - 1)]
    by_layer = [[TOP]] + [names[i::layers - 1] for i in range(layers - 1)]

    # turn parts into the backup of another part in the same layer
    pairs = []
    for members in by_layer[1:]:
        shuffled = rng.sample(members, len(members))
        pairs += list(zip(shuffled[::2], shuffled[1::2]))
    if backups > len(pairs):
        raise ValueError(f"At most {len(pairs)} backups fit in {parts} parts over {layers} layers")
    backup_of = {backup: primary for primary, backup in rng.sample(pairs, backups)}
    rename = {backup: f"{primary} backup" for backup, primary in backup_of.items()}
    by_layer = [[rename.get(part, part) for part in members] for members in by_layer]
    group_of = {rename.get(part, part): backup_of.get(part, part) for part in names}  # a part, or the part it backs up
    layer_of = {part: i for i, members in enumerate(by_layer) for part in members}
    members_of = {}
    for part, group in group_of.items():
        members_of.setdefault(group, []).append(part)
    groups = list(members_of)

    # every supplier gets one consumer in the layer above it, so every part is reachable from Top
    consumers = {group: {rng.choice(by_layer[layer_of[group] - 1])} for group in groups}

    # add connections, until there are as many as requested
    remaining = connections - (parts - 1)
    candidates = {group: [c for c in layer_of if layer_of[c] < layer_of[group] and c not in consumers[group]] for group in groups}
    pool = [group for group in groups if candidates[group]]
    if shared is not None:
        if shared > len(pool):
            raise ValueError(f"At most {len(pool)} suppliers can be shared")
        pool = rng.sample(pool, shared)
    for group in pool:
        rng.shuffle(candidates[group])
    # one extra consumer for every shared supplier first
    first = [(group, candidates[group][0]) for group in pool] if shared is not None else []
    rest = [(group, c) for group in pool for c in candidates[group] if (group, c) not in first]
    rng.shuffle(rest)
    for group, consumer in first + rest:
        cost = len(members_of[group])  # a backup is connected to the same consumers
        if cost <= remaining:
            consumers[group].add(consumer)
            remaining -= cost
    if remaining > 0:
        raise ValueError(f"These parameters allow at most {connections - remaining} connections")
    if shared is not None and sum(len(consumers[group]) > 1 for group in groups) != shared:
        raise ValueError(f"Not enough connections for {shared} shared suppliers")

    # Suppliers that share a consumer must produce different items, otherwise they would accidentally back each other up
    if items is not None and items > len(groups):
        raise ValueError(f"At most {len(groups)} different items are possible")
    item_pool = [f"Item{i + 1}" for i in range(len(groups) if items is None else items)]
    item_of_group = {}
    for group in rng.sample(groups, len(groups)):
        taken = {item_of_group[other] for other in item_of_group if consumers[other] & consumers[group]}
        free = [item for item in item_pool if item not in taken]
        if not free:
            raise ValueError(f"{len(item_pool)} items are too few for these connections")
        # use every item at least once
        item_of_group[group] = rng.choice([item for item in free if item not in item_of_group.values()] or free)

    return Model({part: item_of_group[group] for part, group in group_of.items()},
                 [(part, consumer) for part, group in group_of.items() for consumer in sorted(consumers[group])])


def to_sysml(model: Model, parameters: dict) -> str:
    """Writes the model with the same structure as example/Lycoming OH 320.sysml."""

    definitions = []
    usages = []
    for part in model.parts:
        consumed = sorted({model.item_of[s] for s in model.suppliers_of(part)})
        ports = [("in", f"Receive {item}", item) for item in consumed]
        if part != TOP:
            ports.append(("out", f"Provide {model.item_of[part]}", model.item_of[part]))
        definitions += [f"\t\tpart def '{part} type' {{", *(f"\t\t\t{d} port '{port}' : {item};" for d, port, item in ports), "\t\t}"]
        usages += [f"\t\t\tpart '{part}' : '{part} type' {{", *(f"\t\t\t\t{d} port :>> '{port}';" for d, port, _ in ports), "\t\t\t}"]

    connections = [f"\t\t\tconnection 'Connection {i + 1}' connect '{s}'.'Provide {model.item_of[s]}' to '{c}'.'Receive {model.item_of[s]}';"
                   for i, (s, c) in enumerate(model.connections)]

    return "\n".join([
        f"// {json.dumps(parameters)}",
        "package GeneratedSystem {",
        "\tpackage GeneratedSystemDef {",
        *(f"\t\titem def {item};" for item in sorted(set(model.item_of.values()))),
        *definitions,
        "\t\tpart def GeneratedSystem {",
        *usages,
        *connections,
        "\t\t}",
        "\t}",
        "}",
    ]) + "\n"


def run():

    parser = argparse.ArgumentParser(description="Generate a SysMLv2 model for benchmarking KG2FT.")
    parser.add_argument("output", help="name of the .sysml file to write; it is always placed in the folder of this script")
    parser.add_argument("--prototype", action="store_true", help="write the small deterministic model instead of a random one")
    parser.add_argument("--parts", type=int, help="total number of parts, including Top")
    parser.add_argument("--layers", type=int, help="number of layers, including the one with Top")
    parser.add_argument("--connections", type=int, help="total number of connections (at least parts - 1)")
    parser.add_argument("--backups", type=int, default=0, help="number of parts that back up another part (default: 0)")
    parser.add_argument("--shared", type=int, help="number of suppliers with more than one consumer (default: any number)")
    parser.add_argument("--items", type=int, help="number of different items (default: one for every supplier)")
    parser.add_argument("--seed", type=int, default=0, help="seed for the random choices (default: 0)")
    args = parser.parse_args()

    parameters = {key: value for key, value in vars(args).items() if key not in ("output", "prototype")}
    if args.prototype:
        parameters = {"prototype": True}
        model = prototype()
    elif None in (args.parts, args.layers, args.connections):
        parser.error("--parts, --layers and --connections are required, unless you use --prototype")
    else:
        try:
            model = random_model(**parameters)
        except ValueError as e:
            parser.error(str(e))

    stats = model.stats()
    output = OUTPUT_DIR / Path(args.output).name
    output.write_text(to_sysml(model, {**parameters, "stats": stats}), encoding="utf-8")
    print(f"Wrote {output}: {json.dumps(stats)}")

if __name__ == "__main__":
    run()
