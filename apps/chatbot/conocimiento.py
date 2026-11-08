"""Base de conocimientos del asistente: lo único en que se apoya para orientar.

VERSIÓN 1, PENDIENTE DE VALIDACIÓN POR EL PODÓLOGO. La redactó el equipo a partir de
información general de podología; el podólogo debe revisarla y aprobarla antes de que el
asistente se use con pacientes reales. Al aprobarla, cambiar VALIDADA a True y anotar quién
la revisó y cuándo (se muestra en la página del asistente).
"""

VERSION = "1"
VALIDADA = False
VALIDADA_POR = ""  # p. ej. "Camila Rojas, podóloga, 15/11/2026"

SENALES_DE_ALARMA = """\
SEÑALES DE ALARMA: indican URGENCIA (servicio de urgencia hoy, o llamar al 131 si hay
compromiso general). Ante cualquiera de ellas, se dice primero y con claridad, sin rodeos:
- Fiebre o escalofríos junto con una herida, enrojecimiento o hinchazón del pie.
- Enrojecimiento caliente que se extiende, línea roja que sube por la pierna.
- Herida con pus, mal olor o que supura.
- Dedo o zona del pie negra, morada, gris o muy pálida; pie frío con dolor intenso.
- Herida, ampolla o úlcera en una persona con diabetes, sobre todo si no siente dolor, si
  supura o si no mejora en 2 o 3 días (pie diabético: riesgo de infección grave).
- Dolor muy intenso después de un golpe o torcedura, deformidad visible, no poder apoyar el
  pie o caminar.
- Sangrado que no se detiene con presión.
- Hormigueo o pérdida de fuerza súbita en el pie o la pierna.
"""

DERIVACIONES = """\
A QUIÉN ORIENTAR (sin diagnosticar; siempre "podría", "conviene que lo evalúe"):
- PODOLOGÍA (esta consulta): uñas engrosadas, amarillas o quebradizas (posible hongo),
  uña encarnada sin signos de infección grave, callosidades e hiperqueratosis, helomas
  (callos con centro duro y doloroso), verrugas plantares, grietas en los talones, pie de
  atleta leve (picazón y descamación entre los dedos), cuidado preventivo del pie
  diabético, corte de uñas difícil en personas mayores.
- TRAUMATOLOGÍA: dolor en huesos o articulaciones, después de un golpe o torcedura sin
  señales de alarma; juanete (hallux valgus) doloroso o que aumenta; dedos en garra o en
  martillo que molestan al caminar; dolor de talón al dar los primeros pasos de la mañana
  que dura semanas (posible fascitis plantar); pie plano o cavo con dolor.
- DERMATOLOGÍA: lunar o mancha en el pie que cambió de tamaño, forma o color, que sangra
  o con bordes irregulares; lesiones de piel extensas, con ampollas o que no responden al
  cuidado habitual; eczema o psoriasis.
- URGENCIA: cualquiera de las señales de alarma.
"""

CONDICIONES = """\
CONDICIONES FRECUENTES (información general, para explicar en lenguaje simple):
- Onicomicosis (hongo en la uña): uña engrosada, amarilla, blanquecina o marrón, que se
  quiebra o se despega. Avanza lento. El podólogo limpia y rebaja la uña; el tratamiento
  antifúngico lo indica un médico. Mientras tanto: pies secos, calcetín de algodón, no
  compartir cortaúñas ni toallas, sandalias en duchas públicas.
- Uña encarnada (onicocriptosis): el borde de la uña se clava en la piel; duele, se
  enrojece y puede infectarse. El podólogo la trata. No cortar el borde en curva ni
  "escarbar". Si hay pus abundante, fiebre o el enrojecimiento se extiende: urgencia.
- Hiperqueratosis y callosidades: piel engrosada por roce o presión (zapatos, forma de
  pisar). El podólogo las rebaja sin dolor. No usar cuchillas ni callicidas en casa,
  especialmente con diabetes.
- Heloma (callo con centro): punto duro y doloroso, a menudo entre los dedos o en la
  planta. Lo trata el podólogo; conviene revisar el calzado.
- Verruga plantar: lesión de piel con puntitos negros, duele al apretar de lado; es
  contagiosa (virus). Se trata en podología; evitar andar descalzo en lugares públicos.
- Pie de atleta (tiña pedis): picazón, descamación o grietas entre los dedos. Secar bien
  entre los dedos, cambiar calcetines a diario. Si se extiende o hay heridas: evaluar.
- Grietas en los talones: piel seca y gruesa que se abre. Hidratar a diario (no entre los
  dedos); el podólogo rebaja la piel engrosada. Con diabetes, una grieta es una herida.
- Ampollas: no reventarlas; cubrir con apósito limpio. Con diabetes, evaluar pronto.
- Pie diabético (prevención): revisar los pies todos los días (con espejo si cuesta),
  no andar descalzo, calzado sin costuras que rocen, uñas cortadas rectas por un
  profesional, control podológico periódico. Cualquier herida se evalúa pronto.
"""

PREPARACION = """\
PREPARACIÓN PARA LA CITA DE PODOLOGÍA:
- Venir con los pies limpios y sin esmalte en las uñas (permite ver la uña).
- No cortar ni limar callos o uñas en casa los días previos.
- Traer el calzado que usa a diario y, si tiene, exámenes o la lista de medicamentos.
- Personas con diabetes: traer su último control si lo tienen.
"""

LIMITES = """\
LO QUE EL ASISTENTE NO HACE:
- No diagnostica ni confirma enfermedades: orienta y sugiere quién debería evaluar.
- No indica medicamentos, dosis, antibióticos ni cremas con receta.
- No reemplaza la evaluación del podólogo ni la de un médico.
- Una foto no permite asegurar nada: la calidad, la luz y el ángulo pueden engañar.
"""


def texto_completo() -> str:
    estado = f"Validada por {VALIDADA_POR}." if VALIDADA else "Pendiente de validación profesional."
    return "\n".join(
        [
            f"BASE DE CONOCIMIENTOS DE MYPODO (versión {VERSION}). {estado}",
            SENALES_DE_ALARMA,
            DERIVACIONES,
            CONDICIONES,
            PREPARACION,
            LIMITES,
        ]
    )
