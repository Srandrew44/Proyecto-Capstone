"""Dibujo de los pies de la ficha podológica, con la simbología del podólogo.

Imita el papel: cuatro vistas en fila (planta derecha, dorso derecho, dorso izquierdo y planta
izquierda). Los dorsos van con los dedos hacia abajo y los ortejos mayores al centro, como en
la ficha del cliente. Cada marca se guarda con x e y de 0 a 1 dentro de su vista
(apps.clinica.models.MarcaPie); aquí se pasan a coordenadas del SVG.
"""

import json

from apps.clinica.models import MarcaPie

ANCHO_VISTA = 200
ALTO_VISTA = 260
# Separación mayor entre el pie derecho y el izquierdo, como en el papel.
VISTAS = [
    (MarcaPie.Vista.PLANTA_DERECHO, 0, False),
    (MarcaPie.Vista.DORSO_DERECHO, 210, False),
    (MarcaPie.Vista.DORSO_IZQUIERDO, 450, True),
    (MarcaPie.Vista.PLANTA_IZQUIERDO, 660, True),
]
ANCHO_TOTAL = 860
TAMANO_SIMBOLO = 22

# Planta con los dedos hacia arriba y el ortejo mayor a la derecha (pie derecho visto desde
# abajo). El izquierdo es el mismo dibujo reflejado.
PLANTA = {
    "contorno": (
        "M100 252 C70 252 60 228 62 196 C64 166 50 136 48 110 C46 86 62 72 84 70 "
        "L150 66 C172 66 180 84 178 106 C176 130 152 150 148 176 C144 206 142 252 100 252 Z"
    ),
    "dedos": [
        (158, 44, 17, 22),
        (127, 38, 11, 15),
        (105, 42, 10, 13),
        (86, 50, 9, 12),
        (69, 61, 8, 10),
    ],
}
# Dorso con los dedos hacia abajo y el ortejo mayor a la derecha (pie derecho visto desde
# arriba, girado como en el papel). Cada dedo: x, y, ancho, alto; la uña va en su extremo.
DORSO = {
    "contorno": "M72 8 L132 8 C138 58 160 100 172 146 L176 172 L54 176 C50 140 60 80 72 8 Z",
    "dedos": [
        {
            "x": x,
            "y": y,
            "ancho": ancho,
            "alto": alto,
            "radio": ancho / 2,
            # La uña, en el extremo del dedo.
            "ux": x + ancho * 0.15,
            "uy": y + alto - ancho * 0.85,
            "uancho": ancho * 0.7,
            "ualto": ancho * 0.6,
        }
        for x, y, ancho, alto in [
            (140, 158, 40, 92),
            (115, 164, 22, 76),
            (94, 167, 20, 68),
            (75, 170, 18, 60),
            (57, 172, 17, 50),
        ]
    ],
    "lineas": [
        (150, 70, 158, 150),
        (124, 66, 126, 156),
        (104, 64, 104, 158),
        (86, 66, 84, 160),
        (70, 72, 66, 160),
    ],
}

# Cada símbolo se dibuja en una caja de 24 x 24 centrada en 0,0 (ver web/ficha/pies.html).
SIMBOLOS = [
    {
        "codigo": MarcaPie.Simbolo.HELOMA_INTERDIGITAL,
        "trazo": "M3 -9 L-4 9",
        "puntos": [(6, 7, 1.8)],
    },
    {
        "codigo": MarcaPie.Simbolo.HALLUX_VALGUS_PRONUNCIADO,
        "trazo": "M-2 -9 H8 M3 -9 V5 Q3 9 -1 9 H-7",
    },
    {"codigo": MarcaPie.Simbolo.HALLUX_VALGUS_INCIPIENTE, "trazo": "M3 -10 V5 Q3 9 -1 9 H-7"},
    {"codigo": MarcaPie.Simbolo.MACERACION, "puntos": [(0, 0, 4.5)]},
    {"codigo": MarcaPie.Simbolo.PACIENTE_DIABETICO, "elipse": (11, 7), "texto": "XD"},
    {
        "codigo": MarcaPie.Simbolo.HELOMA_MILLAR,
        "circulo": 10,
        "guiones": [(-5, -4), (1, -6), (4, -1), (-2, 1), (-6, 3), (2, 5), (-1, -2), (5, 3)],
    },
    {"codigo": MarcaPie.Simbolo.DEDO_EN_GARRA, "trazo": "M-9 7 L-4 -3 H9"},
]
for simbolo in SIMBOLOS:
    simbolo["nombre"] = MarcaPie.Simbolo(simbolo["codigo"]).label
POR_CODIGO = {simbolo["codigo"]: simbolo for simbolo in SIMBOLOS}


def _posicion(marca):
    """Coordenadas en el SVG del centro de una marca (objeto o diccionario)."""
    leer = marca.get if isinstance(marca, dict) else lambda campo: getattr(marca, campo)
    desfase = next(x0 for vista, x0, _ in VISTAS if vista == leer("vista"))
    return desfase + float(leer("x")) * ANCHO_VISTA, float(leer("y")) * ALTO_VISTA, leer


def _valida(marca) -> bool:
    """Al volver a mostrar un formulario con errores, las marcas vienen del navegador."""
    leer = marca.get if isinstance(marca, dict) else lambda campo: getattr(marca, campo, None)
    try:
        return (
            leer("simbolo") in POR_CODIGO
            and leer("vista") in MarcaPie.Vista.values
            and 0 <= float(leer("x")) <= 1
            and 0 <= float(leer("y")) <= 1
        )
    except (TypeError, ValueError):
        return False


def dibujo(marcas=()) -> dict:
    """Contexto de la plantilla web/ficha/pies.html. Omite las marcas que no son válidas."""
    lista = []
    for marca in filter(_valida, marcas):
        cx, cy, leer = _posicion(marca)
        lista.append(
            {
                "simbolo": POR_CODIGO[leer("simbolo")],
                "nombre": MarcaPie.Simbolo(leer("simbolo")).label,
                "vista": MarcaPie.Vista(leer("vista")).label,
                "x": round(cx - TAMANO_SIMBOLO / 2, 1),
                "y": round(cy - TAMANO_SIMBOLO / 2, 1),
                "datos": {
                    "simbolo": leer("simbolo"),
                    "vista": leer("vista"),
                    "x": leer("x"),
                    "y": leer("y"),
                },
            }
        )
    return {
        "vistas": [
            {
                "codigo": vista.value,
                "nombre": vista.label,
                "x0": x0,
                "reflejar": reflejar,
                "es_planta": vista.value.startswith("planta"),
                "centro": x0 + ANCHO_VISTA / 2,
            }
            for vista, x0, reflejar in VISTAS
        ],
        "planta": PLANTA,
        "dorso": DORSO,
        "simbolos": SIMBOLOS,
        "marcas": lista,
        # Para el campo oculto del formulario: lo lee y lo actualiza static/web/js/pies.js.
        "marcas_json": json.dumps([marca["datos"] for marca in lista]),
        "ancho": ANCHO_TOTAL,
        "alto": ALTO_VISTA,
        "ancho_vista": ANCHO_VISTA,
        "tamano": TAMANO_SIMBOLO,
    }
