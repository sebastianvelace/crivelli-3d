"""
Tablas del README generadas a partir de calibration.json.

Cada tabla vive entre dos marcas en README.md:

    <!-- BEGIN generated:<nombre> -->
    ...
    <!-- END generated:<nombre> -->

geometry.py las reescribe al regenerar la calibración, y tests/test_geometry.py
comprueba que el README coincida con lo que produce este módulo.
"""

import re

NUMBER_WORDS = {2: 'dos', 3: 'tres', 4: 'cuatro', 5: 'cinco', 6: 'seis'}
ZONE_NAMES = {
    'calle_izquierda': 'Calle izquierda',
    'fachada_maria': 'Fachada de María',
    'logia': 'Logia',
    'cuarto_maria': 'Cuarto de María',
    'piso': 'Piso',
}
FIGURE_NAMES = {'Fraile': 'fraile', 'Gabriel': 'gabriel'}
HALF_BRACCIO_M = 0.292


def num(value, decimals):
    """Número con coma decimal, como se escribe en el resto del README."""
    return f'{value:.{decimals}f}'.replace('.', ',')


def join_es(items):
    return items[0] if len(items) == 1 else f"{', '.join(items[:-1])} y {items[-1]}"


def results_table(calib):
    cx, cy = calib['vanishingPoint']
    samples = [f'{s:.0f}' for s in calib['focalPxSamples']]
    count = len(samples)
    heights = calib['eyeHeightByMethodM']
    rows = [
        ('Punto de fuga central', f'({num(cx, 1)}; {num(cy, 1)}) px'),
        ('Error de perspectiva',
         f"{num(calib['perspectiveErrorMeanDeg'], 2)}° de desviación angular media en {calib['linesUsed']} rectas "
         f"(RMS de {num(calib['perspectiveErrorRmsPx'], 1)} px medido sobre las rectas prolongadas hasta el punto de fuga)"),
        ('Distancia del ojo *f*',
         f"{calib['focalPx']:.0f} px ({NUMBER_WORDS.get(count, count)} diagonales: {join_es(samples)} px)"),
        ('Distancia de observación frente al panel real', f"≈ {calib['viewingDistanceCm']:.0f} cm"),
        ('Altura del ojo',
         f"≈ {num(calib['eyeHeightM'], 2)} m (fraile: {num(heights['fraile'], 2)} m; Gabriel: {num(heights['gabriel'], 2)} m)"),
        ('Campo visual', f"{calib['fovHorizontalDeg']:.0f}° horizontal × {calib['fovVerticalDeg']:.0f}° vertical"),
        ('Tamaño de la baldosa', f"≈ {calib['tileSizeM'] * 100:.0f} cm"),
        ('Homografía del piso',
         f"la DLT reproyecta con {num(calib['homographyDltReprojRmsPx'], 1)} px RMS y difiere de la analítica en "
         f"{num(calib['homographyAgreementRmsPx'], 1)} px"),
    ]
    return '\n'.join(['| Magnitud | Valor |', '| --- | --- |', *(f'| {a} | {b} |' for a, b in rows)])


def consistency_table(calib):
    lines = [
        '| Zona | Rectas | Punto de fuga (px) | Error angular medio | Error máximo (px) |',
        '| --- | ---: | --- | ---: | ---: |',
    ]
    rows = [('Global ampliado', calib['globalPerspective'])]
    rows += [(ZONE_NAMES[zone], stats) for zone, stats in calib['zones'].items()]
    for name, stats in rows:
        if 'vanishingPoint' not in stats:
            lines.append(f"| {name} | {stats['lines']} | Sin ajuste | — | — |")
            continue
        x, y = stats['vanishingPoint']
        lines.append(f"| {name} | {stats['lines']} | ({num(x, 2)}; {num(y, 2)}) | "
                     f"{num(stats['meanAngleDeg'], 3)}° | {num(stats['maxErrorPx'], 2)} |")
    return '\n'.join(lines)


def scale_table(calib, figures):
    heights = calib['eyeHeightByMethodM']
    rows = []
    for figure in figures:
        key = next(value for prefix, value in FIGURE_NAMES.items() if figure['name'].startswith(prefix))
        label = 'Fraile de pie' if key == 'fraile' else 'Gabriel arrodillado'
        rows.append((f"{label}, {num(figure['height_m'], 2)} m", heights[key]))
    rows.append((f'Baldosa de {num(HALF_BRACCIO_M * 100, 1)} cm, medio *braccio* florentino', heights['baldosa']))
    return '\n'.join(['| Referencia métrica | Altura del ojo |', '| --- | ---: |',
                      *(f'| {label} | {num(value, 3)} m |' for label, value in rows)])


def render(calib, data):
    return {
        'results': results_table(calib),
        'consistency': consistency_table(calib),
        'scale': scale_table(calib, data['figures']),
    }


def block(name):
    return re.compile(rf'(<!-- BEGIN generated:{name} -->\n)(.*?)(\n<!-- END generated:{name} -->)', re.S)


def read_blocks(readme):
    """Contenido actual de cada tabla generada en el README."""
    found = {}
    for match in re.finditer(r'<!-- BEGIN generated:(\w+) -->\n(.*?)\n<!-- END generated:\1 -->', readme, re.S):
        found[match.group(1)] = match.group(2)
    return found


def update(readme, calib, data):
    for name, table in render(calib, data).items():
        pattern = block(name)
        if not pattern.search(readme):
            raise ValueError(f'README.md no tiene la marca generated:{name}')
        readme = pattern.sub(lambda m: m.group(1) + table + m.group(3), readme)
    return readme
