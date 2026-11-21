"""Coordinate-preserving PyMOL figure rendering. MIT license."""
import argparse
from contextlib import contextmanager
import hashlib
import json
import math
from pathlib import Path
import sys


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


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


def require(condition, message):
    if not condition:
        raise ValueError(message)


@contextmanager
def open_instance():
    import pymol2
    instance = pymol2.PyMOL()
    instance.start()
    try:
        yield instance
    finally:
        instance.stop()


def probe():
    import tempfile
    from PIL import Image
    with tempfile.TemporaryDirectory() as directory:
        root = Path(directory)
        with open_instance() as instance:
            cmd = instance.cmd
            version = cmd.get_version()[0]
            cmd.fragment('gly', 'sample')
            original = snapshot(cmd)
            cmd.show('surface', 'sample')
            cmd.set('transparency', .8, 'sample')
            cmd.set('ray_opaque_background', 0)
            cmd.orient('sample')
            cmd.scene('Probe', 'store')
            cmd.save(str(root / 'probe.pse'))
        with open_instance() as instance:
            cmd = instance.cmd
            cmd.load(str(root / 'probe.pse'))
            require(original == snapshot(cmd), 'Structure changed on reopen')
            require('Probe' in cmd.get_scene_list(), 'Missing saved scene')
            cmd.scene('Probe', 'recall', animate=0)
            cmd.png(str(root / 'probe.png'), 160, 120, ray=1)
        with Image.open(root / 'probe.png') as image:
            require(image.size == (160, 120) and image.mode == 'RGBA' and
                    image.getchannel('A').getextrema()[0] == 0 and image.getchannel('A').getbbox(),
                    'Transparent PNG export failed')
    return {'version': version, 'embedded_startup_scene_reopen_ray_export': 'passed'}


def resolve_input(config_path, cfg):
    source = (config_path.parent / cfg['input']).resolve()
    require(not cfg.get('incentive_license_check'), 'Legacy private license adapter is not included; use the normal licensed launch route and remove this option')
    require(source.is_file(), 'Input file not found')
    require(source.suffix.lower() in ('.pdb', '.cif', '.mmcif'),
            'Renderer accepts coordinate files only; see existing-session.md for PSE edits')
    require(bool(cfg.get('provenance', {}).get('source')), 'Provide provenance.source')
    require(cfg['provenance'].get('type') in
            ('experimental', 'predicted', 'docking', 'md', 'other'), 'Provide provenance.type')
    return source


def select(cmd, name, expression, single=False):
    cmd.select(name, f'structure_obj and ({expression})')
    count = cmd.count_atoms(name)
    require(count == 1 if single else count > 0,
            f'Selection {name} has {count} atoms: {expression}')
    return count


def inspect(source):
    require(source.suffix.lower() in ('.pdb', '.cif', '.mmcif'),
            'Inspect accepts only PDB/mmCIF coordinate files')
    with open_instance() as p:
        p.cmd.load(str(source), 'structure_obj')
        model = p.cmd.get_model('structure_obj')
        residues = sorted(set((a.chain, a.resi, a.resn) for a in model.atom))
        return {'atoms': len(model.atom), 'states': p.cmd.count_states('structure_obj'),
                'chains': p.cmd.get_chains('structure_obj'), 'residues': residues,
                'version': p.cmd.get_version()[0]}


def render(config_path, output):
    from PIL import Image
    cfg = json.loads(config_path.read_text(encoding='utf-8-sig'))
    source = resolve_input(config_path, cfg)
    require(not output.exists(), 'Output must be a new directory; previous results are preserved')
    width, height = cfg.get('size', [1800, 1400])
    require(all(isinstance(v, int) and 128 <= v <= 10000 for v in (width, height)), 'Invalid size')
    mode = cfg.get('style', 'surface-cartoon')
    require(mode in ('cartoon', 'surface', 'surface-cartoon'), 'Unknown style')
    transparency = cfg.get('surface_transparency', .9)
    require(0 <= transparency <= 1, 'Transparency must be 0..1')
    source_hash = sha(source)
    report = {'status': 'running', 'source_sha256': source_hash,
              'provenance': cfg['provenance'], 'checks': {}, 'distances': []}
    output.mkdir(parents=True)
    try:
        with open_instance() as p:
            c = p.cmd
            c.load(str(source), 'structure_obj')
            before = snapshot(c)
            state = cfg.get('state', 1)
            require(isinstance(state, int) and 1 <= state <= c.count_states('structure_obj'), 'Invalid state')
            c.frame(state)
            report.update(version=c.get_version()[0], state=state,
                          atoms=c.count_atoms('structure_obj'), states=c.count_states('structure_obj'))
            select(c, 'protein', cfg['protein'])
            select(c, 'ligand', cfg['ligand'])
            ligand_ids = {(atom.segi, atom.chain, atom.resi, atom.resn) for atom in c.get_model('ligand', state).atom}
            require(len(ligand_ids) == 1, 'Select one ligand residue by chain, segment and residue ID')
            require(c.count_atoms('protein and ligand') == 0, 'Protein and ligand overlap')
            # Exclude hidden non-protein atoms from protein surface construction.
            # Display flags change; atoms, bonds and coordinates remain intact.
            c.flag('ignore', 'structure_obj and not protein', 'set')
            c.hide('everything')
            c.color('gray70', 'protein')
            c.set('surface_color', 'gray70', 'protein')
            c.set('cartoon_color', 'gray70', 'protein')
            if mode in ('cartoon', 'surface-cartoon'):
                c.show('cartoon', 'protein')
            if mode in ('surface', 'surface-cartoon'):
                c.show('surface', 'protein')
            c.set('transparency', transparency, 'protein')
            for i, group in enumerate(cfg.get('colors', [])):
                require(len(group['rgb']) == 3 and all(0 <= v <= 1 for v in group['rgb']), 'RGB must contain three numbers in 0..1')
                select(c, f'color_{i}', group['selection'])
                require(c.count_atoms(f'color_{i} and not protein') == 0, 'Chain colors must be within protein')
                c.set_color(f'custom_{i}', group['rgb'])
                c.color(f'custom_{i}', f'color_{i}')
                c.set('surface_color', f'custom_{i}', f'color_{i}')
                c.set('cartoon_color', f'custom_{i}', f'color_{i}')
            c.show('sticks', 'ligand and not hydro')
            c.set_color('ligand_carbon', cfg.get('ligand_carbon', [.94, .43, .10]))
            c.color('ligand_carbon', 'ligand and elem C')
            for el, color in [('N', 'blue'), ('O', 'red'), ('S', 'yellow'), ('P', 'orange'),
                              ('F', 'palecyan'), ('Cl', 'green'), ('Br', 'brown')]:
                c.color(color, f'ligand and elem {el}')
            if cfg.get('residues'):
                select(c, 'key_residues', cfg['residues'])
                require(c.count_atoms('key_residues and not protein') == 0, 'Residues must be within protein')
                c.show('sticks', 'key_residues and not hydro')
            if cfg.get('waters'):
                select(c, 'bridge_waters', cfg['waters'])
                require(c.count_atoms('bridge_waters and not solvent') == 0, 'Water selection contains non-solvent')
                c.show('spheres', 'bridge_waters and elem O')
                c.set('sphere_scale', .18, 'bridge_waters')
                c.color('red', 'bridge_waters')
            for i, edge in enumerate(cfg.get('distances', [])):
                require(bool(edge.get('evidence')) and bool(edge.get('kind')), 'Distance needs kind and evidence')
                select(c, f'end_a_{i}', edge['a'], single=True)
                select(c, f'end_b_{i}', edge['b'], single=True)
                require(c.count_atoms(f'end_a_{i} and end_b_{i}') == 0, 'Identical distance endpoints')
                value = c.distance(f'contact_{i}', f'end_a_{i}', f'end_b_{i}', state=state)
                c.hide('labels', f'contact_{i}')
                report['distances'].append(dict(edge, angstrom=value))
            settings = {'orthoscopic': 1, 'ray_opaque_background': 0, 'ray_shadows': 0,
                        'depth_cue': 0, 'antialias': 2, 'ray_trace_mode': 0,
                        'transparency_mode': 1, 'ray_interior_color': 'gray70', 'ambient': .42, 'direct': .42,
                        'specular': .45, 'shininess': 40, 'cartoon_transparency': 0,
                        'stick_radius': cfg.get('stick_radius', .20), 'dash_color': 'gray50'}
            for key, value in settings.items():
                try:
                    c.set(key, value)
                except Exception:
                    if key not in ('shininess', 'specular', 'ray_interior_color'):
                        raise
                    report.setdefault('skipped_cosmetic_settings', []).append(key)
            c.bg_color('white')
            c.viewport(width, height)
            if cfg.get('view'):
                require(len(cfg['view']) == 18 and all(math.isfinite(v) for v in cfg['view']), 'view requires 18 finite numbers')
                c.set_view(cfg['view'])
            else:
                c.orient('protein or ligand', state=state)
                for axis, angle in cfg.get('rotate', []):
                    require(axis in ('x', 'y', 'z'), 'Rotation axis must be x/y/z')
                    c.turn(axis, angle)
                c.zoom('protein or ligand', buffer=4, state=state)
            c.deselect()
            c.scene('Overview', 'store')
            overview_view = c.get_view()
            c.png(str(output / 'overview.png'), width, height, dpi=300, ray=1)
            # Independent alpha mask: never infer ligand location from its color.
            c.hide('everything')
            c.show('sticks', 'ligand and not hydro')
            c.png(str(output / 'ligand-mask.png'), width, height, dpi=300, ray=1)
            c.scene('Overview', 'recall', animate=0)
            c.zoom('ligand', buffer=cfg.get('site_buffer', 7), state=state)
            c.scene('Site', 'store')
            c.png(str(output / 'site.png'), width, height, dpi=300, ray=1)
            c.scene('Overview', 'recall', animate=0)
            c.save(str(output / 'figure.pse'))
            report['checks']['in_memory_structure_unchanged'] = before == snapshot(c)
        # New instance: do not validate only the still-open source session.
        with open_instance() as p:
            c = p.cmd
            c.load(str(output / 'figure.pse'))
            report['checks']['reopened_structure_unchanged'] = before == snapshot(c)
            report['checks']['scenes_present'] = set(c.get_scene_list()) == {'Overview', 'Site'}
            report['checks']['distance_endpoints_preserved'] = all(
                abs(c.get_distance(f'end_a_{i}', f'end_b_{i}', state=state)-edge['angstrom']) < 1e-4
                for i, edge in enumerate(report['distances']))
            report['checks']['overview_camera_preserved'] = all(abs(a-b) < 1e-5 for a,b in zip(overview_view, c.get_view()))
            for scene in ('Overview', 'Site'):
                c.scene(scene, 'recall', animate=0)
                c.png(str(output / f'reopened-{scene.lower()}.png'), width, height, dpi=300, ray=1)
        report['images'] = {}
        for name in ('overview', 'site', 'ligand-mask', 'reopened-overview', 'reopened-site'):
            with Image.open(output / f'{name}.png') as im:
                im.load()
                require(im.mode == 'RGBA', f'{name}: no alpha channel')
                alpha = im.getchannel('A')
                box = alpha.getbbox()
                require(box is not None and alpha.getextrema()[0] == 0, f'{name}: blank or opaque image')
                report['images'][name] = {'size': list(im.size), 'alpha_bbox': box}
        report['checks']['source_hash_preserved'] = source_hash == sha(source)
        require(all(report['checks'].values()), 'Structural validation failed; inspect validation.json')
        # Copying coordinates is deliberate: package can rebuild without private absolute paths.
        (output / ('input' + source.suffix.lower())).write_bytes(source.read_bytes())
        resolved = dict(cfg, input='input' + source.suffix.lower(), view=list(overview_view))
        (output / 'config.json').write_text(json.dumps(resolved, indent=2), encoding='utf-8')
        report['status'] = 'passed'
        report['visual_review'] = 'pending: inspect images at intended size; no automatic visual PASS'
    except Exception as exc:
        report.update(status='failed', error=str(exc))
        raise
    finally:
        (output / 'validation.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='action', required=True)
    sub.add_parser('probe')
    ins = sub.add_parser('inspect')
    ins.add_argument('input', type=Path)
    run = sub.add_parser('render')
    run.add_argument('config', type=Path)
    run.add_argument('output', type=Path)
    args = parser.parse_args()
    try:
        if args.action == 'probe':
            result = probe()
        elif args.action == 'inspect':
            result = inspect(args.input.resolve())
        else:
            result = render(args.config.resolve(), args.output.resolve())
        print(json.dumps(result, indent=2))
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
