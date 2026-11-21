"""Native PyMOL scene lifecycle and structure snapshots."""
from contextlib import contextmanager


def snapshot(cmd):
    result = {}
    for name in cmd.get_names('objects'):
        if cmd.get_type(name) != 'object:molecule':
            continue
        states = []
        for state in range(1, cmd.count_states(name) + 1):
            model = cmd.get_model(name, state)
            atoms = [(a.segi, a.chain, a.resi, a.resn, a.name, a.alt,
                      a.symbol, a.formal_charge, a.q, a.b, tuple(a.coord))
                     for a in model.atom]
            bonds = sorted((tuple(b.index), b.order) for b in model.bond)
            states.append((atoms, bonds))
        result[name] = states
    return result


@contextmanager
def open_instance():
    import pymol2
    instance = pymol2.PyMOL()
    instance.start()
    try:
        yield instance
    finally:
        instance.stop()
