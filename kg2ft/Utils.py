from collections.abc import Callable
import regex

def flat_map(f: Callable[[any], set], xs: iter):
    ys = set()
    for x in xs:
        ys = ys.union(f(x))
    return ys

def trim_label(label: str):
    return regex.split(r'/', label)[-1]
