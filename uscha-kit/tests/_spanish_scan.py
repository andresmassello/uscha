"""Deterministic scanner for Spanish user-visible strings in the kit's shipped scripts (2.21.0, AC-UX-10).

What it checks: every string literal of a Python file (docstrings excluded), the non-comment lines of a
shell / PowerShell / JavaScript / HTML file. A literal is flagged when it holds an accented Spanish
character (the inverted marks and the acute vowels / n-tilde) or a whole word from SPANISH_WORDS.

Limits, stated so nobody over-reads a green result:
- It is a WORD LIST, not language detection. A Spanish message made only of words that are not on the list
  (and without an accent) passes. The list holds words with no English homonym; it grows when a miss is found.
- Comments and docstrings are not messages and are not scanned. Identifiers are not scanned.
- ALLOW_INPUT lists literals that are INPUT vocabulary, Spanish on purpose (the engine reads ADR headings and
  spec prose written in Spanish): they match user documents, they are not printed.
- ALLOW_PINNED lists messages a human-approved golden still pins; each entry is valid only while the golden
  holds it, and pinned_is_stale() says when it does not (the exception removes itself).
"""
import ast
import io
import os
import re

ACCENTED = re.compile("[áéíóúñ¿¡ÁÉÍÓÚÑ]")
SPANISH_WORDS = frozenset("""
corrupto corrupta invalido invalida invalidos invalidas criterio criterios medido medida medidos medidas
verde verdes falta faltan faltante faltantes ningun ninguna ninguno debe deben archivo archivos esperado esperada
veredicto veredictos requiere requieren aprobado aprobada nuevo nueva fuente carpeta ruta nada todavia tambien
porque cuando entonces restauralo restaurar ejecuta ejecutar ejecutados cerrado cerrada cerrados abierto abierta
abiertos vacio vacia ausente ausentes resuelta resueltas resuelto instalada instaladas instalado declarado
declarada declarados sin los las del para por una que pero hay aun ahora antes despues siempre nunca puede
pueden tiene tienen estan esta fue sera encontrado encontrada existen existe registrado registrada registrados
escalacion escalacion(es) evidencia ciclo ciclos linea lineas clave privada rubrica reporte informe hallazgo
hallazgos rechazado omitido omitida omitidos tildado narrado produccion construccion seguridad dominio
simplicidad reuso integridad estructura trazabilidad testabilidad aplanar densidad crecimiento neto sobreviven
resultado resultados medir mutante mutantes enmascarados instalacion todavia sumar restar partir piezas legibles arranque
""".split())
_WORD = re.compile(r"[A-Za-zÀ-ÿ]+")

# Spanish on purpose: vocabulary the engine MATCHES in user documents (never printed).
ALLOW_INPUT = (
    "Revisar antes de", "Revision antes de", "Trigger de revision", "Senal de feedback",
    "cuando|si|mientras|dado", "fuera de alcance", "no[- ]?objetivos?", "criterios?\\s+de\\s+aceptaci",
    "arranque|start|boot", "rollback|reversi", "smoke|humo", "arquetipos", "hipotesis",
    "criterios_de_promocion", "criterio_de_promocion", "criterios_de_rollback", "criterio_de_rollback", "senal_de_feedback", "senal_feedback",
    "criterio_de_feedback", "criterio_feedback", "eficiente", "amigable", "comprensible", "escalable",
    "necesario", "exactamente", "sumo", "menos",
)
# Files that read the legacy Spanish suite lines on purpose (2.21.0): the parser names them, it does not print them.
ALLOW_FILE = {"release.py": ("SIN MEDIR", "RESULTADO")}
# A message a human-approved golden pins verbatim (INV-GOLDEN-01: the agent may not re-approve it).
ALLOW_PINNED = ("falta evidencia medida de tests",)


def flag(text, extra=()):
    """The reason a text is judged Spanish, or None. `extra` is a per-file allowance (ALLOW_FILE)."""
    if any(a in text for a in ALLOW_INPUT + ALLOW_PINNED + tuple(extra)):
        return None
    m = ACCENTED.search(text)
    if m:
        return "accented character %r" % m.group(0)
    for w in _WORD.findall(text):
        if w.lower() in SPANISH_WORDS:
            return "Spanish word %r" % w
    return None


def scan_python(path, extra=()):
    """[(line, reason, snippet)] for the string literals of a Python file, docstrings excluded."""
    with io.open(path, encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    docs = set()
    for n in ast.walk(tree):
        if (isinstance(n, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n.body
                and isinstance(n.body[0], ast.Expr) and isinstance(getattr(n.body[0], "value", None), ast.Constant)
                and isinstance(n.body[0].value.value, str)):
            docs.add(id(n.body[0].value))
    out = []
    for n in ast.walk(tree):
        if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs:
            why = flag(n.value, extra)
            if why:
                out.append((n.lineno, why, n.value[:60].replace("\n", " ")))
    return out


def scan_text(path, extra=()):
    """[(line, reason, snippet)] for the non-comment lines of a shell / PowerShell / JS / HTML file."""
    out = []
    with io.open(path, encoding="utf-8") as fh:
        for i, ln in enumerate(fh, 1):
            s = ln.strip()
            if not s or s.startswith(("#", "//", "/*", "*", "<!--")):
                continue
            why = flag(ln, extra)
            if why:
                out.append((i, why, s[:60]))
    return out


def scan(path):
    extra = ALLOW_FILE.get(os.path.basename(path), ())
    return scan_python(path, extra) if path.endswith(".py") else scan_text(path, extra)


def pinned_is_stale(golden_text):
    """Entries of ALLOW_PINNED the golden no longer holds: the exception is spent and must go."""
    return [p for p in ALLOW_PINNED if p not in golden_text]
