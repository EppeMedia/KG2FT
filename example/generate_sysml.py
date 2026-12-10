"""Generates layered SysMLv2 models for benchmarking KG2FT, in the subset that adapters/sysmlv2_import.py reads.

Top is layer 0. Below it are --depth layers, and --width sets how many components each layer has. Every component
produces its own item, so a component needs all of its suppliers (OR gate), unless they are a backup (AND gate).

- Minimum: every component supplies exactly one component in the layer directly above it, spread as evenly as
  possible. With equally wide layers every branch reaches the deepest layer. A layer that is narrower than the one
  above it leaves some components without a supplier: their branch ends there.
- --extra-connections: connections between two adjacent layers on top of the minimum, placed at random.
- --loops: connections from a component back down to a component in its own supply chain, which closes a cycle.
  Top is never part of a loop.
- --redundancies: components that get a backup: an extra component in the same layer that supplies the same item to
  the same consumer. Backups come on top of --width and have no suppliers, extra connections or loops of their own.

With the same seed, a larger --loops or --redundancies only adds to the model. A larger --extra-connections keeps
the minimum and the backups, but can change the loops, because they are chosen from the supply chains.

The parameters and statistics are stored in the first line of the .sysml file.

Example:
    python example/generate_sysml.py model.sysml --depth 3 --width 4 --extra-connections 2 --loops 1 --redundancies 1
"""

import argparse
import json
import random
from pathlib import Path

TOP = "Top"
OUTPUT_DIR = Path(__file__).resolve().parent
MAX_FAULT_TREE_PARTS = 1_000_000  # with loops the size of the fault tree is counted path by path, up to this limit


class Model:

    def __init__(self, layers: list, connections: list, backup_of: dict):
        self.layers = layers            # layers[0] is [Top], then the components of each layer, backups included
        self.connections = connections  # (supplier, consumer)
        self.backup_of = backup_of      # backup -> the component it backs up
        self.item_of = {part: f"Item{backup_of.get(part, part)[1:]}" for layer in layers[1:] for part in layer}

    @property
    def parts(self) -> list:
        return [part for layer in self.layers for part in layer]

    def suppliers_of(self, consumer: str) -> list:
        return [s for s, c in self.connections if c == consumer]

    def stats(self) -> dict:
        layer_of = {part: i for i, layer in enumerate(self.layers) for part in layer}
        upward = [(s, c) for s, c in self.connections if layer_of[s] == layer_of[c] + 1]
        components = [part for part in self.parts if part != TOP and part not in self.backup_of]
        groups = {}
        for supplier, consumer in self.connections:
            groups.setdefault((consumer, self.item_of[supplier]), []).append(supplier)

        return {
            "components": len(self.parts),
            "connections": len(self.connections),
            "top_connections": len(self.suppliers_of(TOP)),
            "extra_connections": sum(s in components for s, c in upward) - len(components),
            "loops": sum(layer_of[s] < layer_of[c] for s, c in self.connections),
            "redundancies": sum(len(group) > 1 for group in groups.values()),
            "shared_suppliers": sum(sum(s == part for s, c in self.connections) > 1 for part in components),
            # components above the deepest layer that get nothing from the layer below them
            "dead_ends": sum(layer_of[part] < len(self.layers) - 1 and not any(c == part for s, c in upward) for part in components),
            # KG2FT unfolds every path from Top, so this is the number of part nodes in the fault tree
            "fault_tree_parts": self.fault_tree_parts(),
        }

    def fault_tree_parts(self):
        suppliers = {part: self.suppliers_of(part) for part in self.parts}
        layer_of = {part: i for i, layer in enumerate(self.layers) for part in layer}

        if not any(layer_of[s] < layer_of[c] for s, c in self.connections):
            size = {}
            for layer in reversed(self.layers):
                for part in layer:
                    size[part] = 1 + sum(size[s] for s in suppliers[part])
            return size[TOP]

        # like KG2FT, stop at a part that is already on the path
        count = 0
        path = set()

        def visit(part):
            nonlocal count
            count += 1
            if count > MAX_FAULT_TREE_PARTS:
                raise OverflowError
            path.add(part)
            for supplier in suppliers[part]:
                if supplier not in path:
                    visit(supplier)
            path.remove(part)

        try:
            visit(TOP)
        except OverflowError:
            return f"more than {MAX_FAULT_TREE_PARTS}"
        return count


def per_layer(values, count: int, name: str) -> list:
    """One value for every layer (or pair of layers), or one per layer."""
    values = values if isinstance(values, list) else [values]
    if count == 0 and any(values):
        raise ValueError(f"{name} needs at least two layers")
    if len(values) == 1:
        return values * count
    if len(values) != count:
        raise ValueError(f"{name} needs 1 or {count} values")
    return values


def generate(depth: int, width, extra_connections=0, loops: int = 0, redundancies: int = 0, seed: int = 0) -> Model:
    """
    depth:             number of layers below Top
    width:             components per layer: one number for every layer, or a list starting with layer 1
    extra_connections: connections on top of the minimum between two adjacent layers: one number for every pair of
                       layers, or a list starting with layers 1 and 2
    loops:             number of connections back down into a component's own supply chain
    redundancies:      number of components that get a backup
    """
    if depth < 1:
        raise ValueError("--depth must be at least 1")
    width = per_layer(width, depth, "--width")
    extra = per_layer(extra_connections, depth - 1, "--extra-connections")
    if min(width) < 1:
        raise ValueError("Every layer needs at least one component")
    if min(extra, default=0) < 0 or loops < 0 or redundancies < 0:
        raise ValueError("--extra-connections, --loops and --redundancies cannot be negative")

    layers = [[TOP]]
    for w in width:
        start = sum(len(layer) for layer in layers)
        layers.append([f"P{start + i}" for i in range(w)])
    order = {part: i for i, part in enumerate(p for layer in layers for p in layer)}

    # Minimum: every component supplies one component in the layer above, spread as evenly as possible
    rng = random.Random(f"{seed}/minimum")
    connections = []
    consumer_of = {}
    for k in range(1, depth + 1):
        upper = rng.sample(layers[k - 1], len(layers[k - 1]))
        for i, part in enumerate(rng.sample(layers[k], len(layers[k]))):
            consumer_of[part] = upper[i % len(upper)]
            connections.append((part, consumer_of[part]))

    # Extra connections between layers k - 1 and k. Every pair of layers has its own random choices, and a larger
    # number takes more of the same shuffled list, so it only adds connections
    for k in range(2, depth + 1):
        candidates = [(s, c) for s in layers[k] for c in layers[k - 1] if c != consumer_of[s]]
        if extra[k - 2] > len(candidates):
            raise ValueError(f"Between layers {k - 1} and {k} at most {len(candidates)} extra connections fit")
        random.Random(f"{seed}/extra/{k}").shuffle(candidates)
        connections += candidates[:extra[k - 2]]

    # Loops: a component supplies a component that it (indirectly) depends on
    suppliers = {part: [s for s, c in connections if c == part] for part in order}
    chain = {}
    for layer in reversed(layers):
        for part in layer:
            chain[part] = set(suppliers[part]).union(*(chain[s] for s in suppliers[part]))
    candidates = [(part, s) for layer in layers[1:] for part in layer for s in sorted(chain[part], key=order.get)]
    if loops > len(candidates):
        raise ValueError(f"These layers and connections allow at most {len(candidates)} loops")
    random.Random(f"{seed}/loops").shuffle(candidates)
    connections += candidates[:loops]

    # Redundancies: a backup in the same layer supplies the same item to the same consumer
    candidates = [part for layer in layers[1:] for part in layer]
    if redundancies > len(candidates):
        raise ValueError(f"At most {len(candidates)} redundancies fit: one for every component")
    random.Random(f"{seed}/redundancies").shuffle(candidates)
    backup_of = {}
    for part in sorted(candidates[:redundancies], key=order.get):
        backup = f"{part} backup"
        backup_of[backup] = part
        layer = next(layer for layer in layers if part in layer)
        layer.insert(layer.index(part) + 1, backup)
        connections.append((backup, consumer_of[part]))

    return Model(layers, connections, backup_of)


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
        *(f"\t\titem def {item};" for item in sorted(set(model.item_of.values()), key=lambda item: int(item[4:]))),
        *definitions,
        "\t\tpart def GeneratedSystem {",
        *usages,
        *connections,
        "\t\t}",
        "\t}",
        "}",
    ]) + "\n"


def run():

    parser = argparse.ArgumentParser(description="Generate a layered SysMLv2 model for benchmarking KG2FT.")
    parser.add_argument("output", help="name of the .sysml file to write; it is always placed in the folder of this script")
    parser.add_argument("--depth", type=int, required=True, help="number of layers below Top")
    parser.add_argument("--width", type=int, nargs="+", required=True,
                        help="components per layer: one number for every layer, or one per layer, starting with the layer directly below Top. "
                             "Top gets one connection from every component in layer 1 (and from their backups)")
    parser.add_argument("--extra-connections", type=int, nargs="+", default=[0],
                        help="connections between two adjacent layers on top of the minimum: one number for every pair of layers, "
                             "or one per pair, starting with layers 1 and 2 (default: 0)")
    parser.add_argument("--loops", type=int, default=0, help="number of connections back down into a component's own supply chain (default: 0)")
    parser.add_argument("--redundancies", type=int, default=0, help="number of components that get a backup (default: 0)")
    parser.add_argument("--seed", type=int, default=0, help="seed for the random choices (default: 0)")
    args = parser.parse_args()

    try:
        model = generate(args.depth, args.width, args.extra_connections, args.loops, args.redundancies, args.seed)
    except ValueError as e:
        parser.error(str(e))

    parameters = {
        "depth": args.depth,
        "width": per_layer(args.width, args.depth, "--width"),
        "extra_connections": per_layer(args.extra_connections, args.depth - 1, "--extra-connections"),
        "loops": args.loops,
        "redundancies": args.redundancies,
        "seed": args.seed,
    }
    stats = model.stats()
    output = OUTPUT_DIR / Path(args.output).name
    output.write_text(to_sysml(model, {**parameters, "stats": stats}), encoding="utf-8")
    print(f"Wrote {output}: {json.dumps(stats)}")


if __name__ == "__main__":
    run()
