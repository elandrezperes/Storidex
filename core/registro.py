"""Registro lingüístico derivado de la ubicación que eligió el usuario.

No se adivina nada: el registro es una CONSECUENCIA de país, provincia y ciudad,
que el usuario declaró. El tono decide cuánto de ese registro se usa.

- neutro    → español neutro, sin localismos
- moderado  → registro local en dosis: léxico y tratamiento sí, caricatura no
- marcado   → registro local pleno, con las voces propias de la variedad
"""
from __future__ import annotations

import json
import os
import re
import unicodedata

_DATOS = None


def _cargar() -> dict:
    global _DATOS
    if _DATOS is None:
        ruta = os.path.join(os.path.dirname(__file__), "data", "registros.json")
        with open(ruta, encoding="utf-8") as f:
            _DATOS = json.load(f)
    return _DATOS


def _sin_tildes(texto: str) -> str:
    t = unicodedata.normalize("NFKD", texto.lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def obtener(pais: str, provincia: str = "", ciudad: str = "") -> dict:
    """Registro para una ubicación declarada. Nunca falla: cae a neutro."""
    datos = _cargar()
    base = {"registro": "español neutro", "tratamiento": "tuteo",
            "marcadores": [], "evitar": [], "ejemplo": "", "pais": pais,
            "ciudad": ciudad, "especifico": False}

    aliases = {"EC": "Ecuador", "AR": "Argentina", "CO": "Colombia", "MX": "México",
               "ES": "España", "CL": "Chile", "PE": "Perú"}
    country = aliases.get(pais.strip().upper(), pais.strip())
    rama = datos.get(country) or datos["Neutro"]
    entrada = None
    for clave, valor in rama.items():
        if clave.startswith("_"):
            continue
        if _sin_tildes(clave) == _sin_tildes(provincia or "").strip():
            entrada = valor
            break
    especifico = entrada is not None
    if entrada is None:
        entrada = rama.get("_default") or datos["Neutro"]["_default"]

    salida = dict(base)
    salida.update({k: v for k, v in entrada.items() if not k.startswith("_")})
    salida["pais"] = pais
    salida["provincia"] = provincia
    salida["ciudad"] = ciudad
    salida["especifico"] = especifico
    salida["catalogo_local_disponible"] = country in datos and country != "Neutro"
    if not salida["catalogo_local_disponible"]:
        salida["marcadores"] = []
    return salida


def nombre(reg: dict) -> str:
    """Etiqueta corta para mostrar en la interfaz."""
    return reg.get("registro", "español neutro")


def bloque_prompt(reg: dict, tono: str) -> str:
    """Texto que se inyecta en la instrucción del modelo."""
    if tono == "neutro":
        return (
            "REGISTRO LINGÜÍSTICO: español neutro. El usuario eligió tono neutro, "
            "así que NO uses localismos, ni voseo, ni modismos regionales. "
            "Tratamiento: tú / usted. Vocabulario estándar.\n"
            "PROHIBIDO usar estas voces de variedades regionales: "
            + ", ".join(_cargar()["Neutro"]["_default"]["evitar"]) + "\n"
        )

    intensidad = (
        "usa el registro de forma natural y sostenida: el léxico local debe estar "
        "presente en la mayor parte del diálogo, como habla la gente en la calle"
        if tono == "marcado" else
        "usa el registro con moderación: tratamiento y algunas voces locales, "
        "sin que suene a imitación forzada"
    )

    lineas = [
        f"REGISTRO LINGÜÍSTICO OBLIGATORIO: {reg['registro']}.",
        f"Ubicación declarada por el usuario: {reg.get('ciudad','')}, "
        f"{reg.get('provincia','')}, {reg.get('pais','')}.",
        f"Tratamiento: {reg['tratamiento']}.",
        f"Intensidad pedida por el tono «{tono}»: {intensidad}.",
        "Voces y giros propios de esta variedad (úsalos, no los imites): "
        + ", ".join(reg["marcadores"][:12]) + ".",
        "PROHIBIDO usar estas voces, que son de OTRA variedad y delatan que el "
        "guion no es local: " + ", ".join(reg["evitar"]) + ".",
    ]
    ej = reg.get("ejemplo")
    if ej:
        lineas.append(f"Referencia de registro (no la copies, es solo el tono): «{ej}»")
    return "\n".join(lineas) + "\n"


def _palabras(texto: str) -> set[str]:
    return {_sin_tildes(p) for p in re.findall(r"[A-Za-zÁÉÍÓÚÜÑáéíóúüñ]+", texto)}


def verificar(texto: str, reg: dict, tono: str) -> dict:
    """Comprueba que el texto respete la variedad y el tono pedidos."""
    def presentes(values):
        normalized = _sin_tildes(texto)
        return sorted({value for value in values if re.search(
            r"(?<!\w)" + r"\W+".join(map(re.escape, _sin_tildes(value).split())) + r"(?!\w)",
            normalized)})

    forbidden = list(reg["evitar"])
    if tono == "neutro":
        forbidden += _cargar()["Neutro"]["_default"]["evitar"]
    ajenismos = presentes(forbidden)
    neutral = set(_cargar()["Neutro"]["_default"]["marcadores"])
    marcadores = presentes([marker for marker in reg["marcadores"] if marker not in neutral])

    problemas = []
    if ajenismos:
        problemas.append(
            "Usa voces de otra variedad del español: " + ", ".join(ajenismos)
            + f". El registro pedido es {reg['registro']}.")

    if tono == "neutro" and marcadores:
        problemas.append(
            "El tono es neutro pero aparecen localismos: " + ", ".join(marcadores) + ".")
    elif tono == "marcado" and reg["marcadores"] and not marcadores:
        problemas.append(
            f"El tono es marcado y no hay ninguna voz del registro "
            f"({reg['registro']}). El diálogo suena neutro.")

    return {
        "registro": reg["registro"],
        "tono": tono,
        "tratamiento": reg["tratamiento"],
        "marcadores_encontrados": marcadores,
        "ajenismos": ajenismos,
        "ok": not problemas,
        "problemas": problemas,
    }


def verificar_guion(brief: dict, guion: dict) -> dict:
    """Control lexical del catálogo; la frase obligatoria no acredita estilo propio."""
    location = brief.get("ubicacion", {})
    reg = obtener(location.get("pais", ""), location.get("provincia", ""),
                  location.get("ciudad", ""))
    tone = brief["forma"]["tono"]
    phrase = (brief["forma"].get("especificaciones") or "").strip('«»" ')
    free = " ".join(p["texto"] for p in guion["parrafos"] if p["tipo"] == "dialogue")
    if phrase:
        free = re.sub(re.escape(phrase), "", free, flags=re.I)
    result = verificar(free, reg, tone)
    available = bool(reg.get("catalogo_local_disponible")) or tone == "neutro"
    result.update({"metodo": "catalogo_lexico", "dialogo_libre_evaluable": bool(_palabras(free)),
                   "catalogo_disponible": available, "frase_obligatoria_excluida": bool(phrase),
                   "detectado": ("marcado" if result["marcadores_encontrados"] else "neutro")
                   if available and _palabras(free) else None})
    return result

