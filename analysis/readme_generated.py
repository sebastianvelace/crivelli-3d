"""
Tablas y párrafos del README generados a partir de calibration.json y lines.json.

Cada fragmento vive entre dos marcas en README.md:

    <!-- BEGIN generated:<nombre> -->
    ...
    <!-- END generated:<nombre> -->

geometry.py las reescribe al regenerar la calibración, y tests/test_geometry.py
comprueba que el README coincida con lo que produce este módulo.
"""

import re

NUMBER_WORDS = {2: 'dos', 3: 'tres', 4: 'cuatro', 5: 'cinco', 6: 'seis', 7: 'siete', 8: 'ocho', 9: 'nueve', 10: 'diez'}
EXTRA_ZONE_PLACES = {'calle_izquierda': 'en la calle izquierda', 'fachada_maria': 'en la fachada', 'logia': 'en la logia', 'cuarto_maria': 'en el cuarto', 'piso': 'en el piso'}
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


def word(n):
    return NUMBER_WORDS.get(n, str(n))


def figure_heights(data):
    """Altura supuesta de cada figura de referencia, por clave (fraile, gabriel)."""
    return {
        next(value for prefix, value in FIGURE_NAMES.items() if figure['name'].startswith(prefix)): figure['height_m']
        for figure in data['figures']
    }


def scale_text(calib, data):
    heights = calib['eyeHeightByMethodM']
    gap_cm = abs(heights['fraile'] - heights['gabriel']) * 100
    drop = round((1 - heights['baldosa'] / calib['eyeHeightM']) * 100)
    return (f"Las dos referencias humanas difieren en {num(gap_cm, 1)} cm y su media de **{num(calib['eyeHeightM'], 3)} m** "
            f"fija la escala del visor. Con medio *braccio*, la altura baja alrededor de un **{drop} %**, por lo que la "
            "escala absoluta es sensible al tamaño supuesto de la baldosa. Las tres estimaciones comparten el horizonte. "
            "María (1,22 m de rodillas) es una predicción condicionada a la escala. El hombre del manto dorado (1,83 m) "
            "y el fraile son personas distintas. La evidencia de inconsistencia geométrica está en la dispersión de las "
            "líneas de fuga.")


def museum_text(calib, data):
    eye_cm = calib['eyeHeightM'] * 100
    below_horizon_cm = (calib['imageHeight'] - calib['horizonY']) * calib['panelWidthCm'] / calib['imageWidth']
    return ("El cuadro de la sala funciona como la ventana de Alberti calculada. El visor conserva un ancho de "
            f"calibración de {num(calib['panelWidthCm'], 1)} cm, una distancia de {calib['viewingDistanceCm']:.0f} cm al "
            f"ojo y un punto de fuga a {num(calib['eyeHeightM'], 2)} m de altura. Por eso el piso de la sala es el mismo "
            "plano que el piso de la calle pintada, y la base del cuadro queda a unos "
            f"{eye_cm - below_horizon_cm:.0f} cm del suelo. Al llegar al ojo se oculta la cédula y el cuadro se abre. La "
            "placa de latón y el anillo señalan el punto en el piso. La maqueta conserva la línea vertical auxiliar y la "
            "esfera para leer la altura del ojo respecto del suelo.")


def figures_text(calib, data):
    assumed = figure_heights(data)
    heights = calib['eyeHeightByMethodM']
    return (f"**Supuestos:** el fraile del fondo mide {num(assumed['fraile'], 2)} m con gorro y Gabriel arrodillado, "
            f"{num(assumed['gabriel'], 2)} m. Los dos dan casi lo mismo ({num(heights['fraile'], 2)} y "
            f"{num(heights['gabriel'], 2)} m).")


def plan_text(calib, data):
    return ("La [planta rectificada](docs/02_planta_rectificada.png) aplica H en una cuadrícula de 1 m. Muestrea "
            "únicamente el piso a altura cero visible desde el ojo, entre 1,5 m y el arco, con X entre −3 y 4 m. El gris "
            "claro marca las superficies sin dato de piso visible. Las huellas de los muros provienen de los planos de la "
            "escena, y los puntos de las figuras representan el centro en planta de sus regiones de interés. El cono "
            f"indica el campo horizontal del cuadro. La comprobación por DLT usa {len(data['tiles']['corners'])} esquinas "
            f"de baldosas y difiere de la homografía analítica en {calib['homographyAgreementRmsPx']:.0f} px RMS.")


def loggia_text(calib, data):
    from geometry import measure_loggia  # import diferido: geometry.py importa este módulo

    loggia = measure_loggia(data, calib)
    u, v = data['loggiaDepthMarks']['cornerFoot']
    x, y = loggia['vanishingPoint']
    depth = num(loggia['depth'], 2)
    return (f"La profundidad de la logia **medida sobre la pintura es de {depth} m**, condicionada a la escala del visor. "
            f"Con la homografía del piso, el pie de la columna en ({u}, {v}) px fija la arista de la fachada a "
            f"{num(loggia['frontDepth'], 3)} m del ojo. A partir de las marcas de la cornisa frontal, el techo se sitúa a "
            f"{num(loggia['ceilingY'], 3)} m sobre el piso. La homografía horizontal a esa altura rectifica los encuentros "
            f"de los casetones con el fondo y sitúa ese muro a {num(loggia['backDepth'], 3)} m del ojo.\n\n"
            "El [marcador](http://localhost:5173/analysis/marcador.html) permite enfocar la logia y revisar las cinco "
            f"ortogonales añadidas. El ajuste de las {word(loggia['lines'])} líneas de la zona da una fuga en "
            f"({num(x, 1)}; {num(y, 1)}) px, con un residuo RMS de {num(loggia['rmsPx'], 1)} px. Queda a "
            f"{num(loggia['distanceFromCalibrationPx'], 1)} px de la fuga global, por lo que los {depth} m son una "
            "estimación en el modelo de un punto. La medición se reproduce con `python analysis/geometry.py --logia`.")


def zones_text(calib, data):
    base = calib['linesUsed']
    total = len(data['orthogonals'])
    extra = data['orthogonalZones'][base:]
    places = [f"{word(extra.count(zone))} {place}" for zone, place in EXTRA_ZONE_PLACES.items() if zone in extra]
    return (f"Las {base} ortogonales originales calibran el visor. Hay {total - base} segmentos adicionales en la mitad "
            f"derecha, {join_es(places)}. El ajuste global ampliado usa las {total} marcas. Los errores se calculan "
            "respecto del punto ajustado de cada fila.")


def zones_detail_text(calib, data):
    zones = calib['zones']
    row = {zone: round(stats['vanishingPoint'][1]) for zone, stats in zones.items() if 'vanishingPoint' in stats}
    street = sorted((row['calle_izquierda'], row['fachada_maria']))
    return (f"La calle izquierda y la fachada convergen localmente entre {street[0]} y {street[1]} px de altura en la "
            f"imagen. La logia converge en {row['logia']} px, el cuarto en {row['cuarto_maria']} px y las "
            f"{word(zones['piso']['lines'])} juntas del piso en {row['piso']} px, con más dispersión. Cada elipse muestra "
            "la sensibilidad al retirar una recta del ajuste de su zona.")


def focal_text(calib, data):
    low, high = calib['viewingDistanceCmRange']
    return (f"Las {word(len(calib['focalPxSamples']))} diagonales dan una focal de **{num(calib['focalPx'], 2)} ± "
            f"{num(calib['focalPxStd'], 2)} px** (media y desviación estándar muestral). Ese margen da "
            f"**{num(low, 1)}–{num(high, 1)} cm** de distancia de observación. La altura de "
            f"**{num(calib['eyeHeightM'], 3)} m** calculada a partir de las figuras queda fija al variar solo la focal, "
            "porque esta se cancela en la razón de alturas.")


def render(calib, data):
    return {
        'results': results_table(calib),
        'consistency': consistency_table(calib),
        'scale': scale_table(calib, data['figures']),
        'scale-text': scale_text(calib, data),
        'museum-text': museum_text(calib, data),
        'figures-text': figures_text(calib, data),
        'plan-text': plan_text(calib, data),
        'loggia-text': loggia_text(calib, data),
        'zones-text': zones_text(calib, data),
        'zones-detail-text': zones_detail_text(calib, data),
        'focal-text': focal_text(calib, data),
    }


def block(name):
    return re.compile(rf'(<!-- BEGIN generated:{re.escape(name)} -->\n)(.*?)(\n<!-- END generated:{re.escape(name)} -->)', re.S)


def read_blocks(readme):
    """Contenido actual de cada tabla generada en el README."""
    found = {}
    for match in re.finditer(r'<!-- BEGIN generated:([\w-]+) -->\n(.*?)\n<!-- END generated:\1 -->', readme, re.S):
        found[match.group(1)] = match.group(2)
    return found


def update(readme, calib, data):
    for name, table in render(calib, data).items():
        pattern = block(name)
        if not pattern.search(readme):
            raise ValueError(f'README.md no tiene la marca generated:{name}')
        readme = pattern.sub(lambda m: m.group(1) + table + m.group(3), readme)
    return readme
