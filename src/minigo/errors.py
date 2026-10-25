"""
Manejo de errores del compilador Mini-GO.

Todos los errores (lexicos, sintacticos y semanticos) comparten el mismo
formato, indicando SIEMPRE la fila y la columna del problema, tal y como lo
exige la rubrica de evaluacion:

    [FASE] ERROR: <mensaje> [linea:F - columna:C]
"""

from antlr4.error.ErrorListener import ErrorListener


class CompileError:
    """Representa un unico error con su fase, mensaje, linea y columna."""

    def __init__(self, phase, message, line, column):
        self.phase = phase        # 'LEXICO' | 'SINTACTICO' | 'SEMANTICO'
        self.message = message
        self.line = line          # 1-based
        self.column = column      # 1-based

    def __str__(self):
        return (f"[{self.phase}] ERROR: {self.message} "
                f"[linea:{self.line} - columna:{self.column}]")

    def short(self):
        """Version corta usada por la GUI en el panel lateral."""
        return f"L{self.line}:C{self.column}  {self.message}"


class ErrorCollector:
    """Acumula errores de todas las fases preservando el orden de aparicion."""

    def __init__(self):
        self._errors = []

    def add(self, phase, message, line, column):
        self._errors.append(CompileError(phase, message, line, column))

    def add_error(self, err: CompileError):
        self._errors.append(err)

    def extend(self, errors):
        self._errors.extend(errors)

    def has_errors(self):
        return len(self._errors) > 0

    def errors(self):
        # Ordenados por (linea, columna) para una lectura natural.
        return sorted(self._errors, key=lambda e: (e.line, e.column))

    def __iter__(self):
        return iter(self.errors())

    def __len__(self):
        return len(self._errors)


class SyntaxErrorListener(ErrorListener):
    """
    ErrorListener de ANTLR para el lexer y el parser.

    Convierte cada error reportado por ANTLR en un CompileError con fila y
    columna (ANTLR entrega columnas 0-based; se normaliza a 1-based).
    """

    def __init__(self, collector: ErrorCollector, phase: str):
        super().__init__()
        self.collector = collector
        self.phase = phase  # 'LEXICO' o 'SINTACTICO'

    def syntaxError(self, recognizer, offendingSymbol, line, column, msg, e):
        self.collector.add(self.phase,
                           _translate_antlr(msg, offendingSymbol),
                           line, column + 1)


import re as _re


def _offending_text(sym):
    """Texto fuente real del token problematico (sin la concatenacion sin
    espacios que ANTLR arma para 'no viable alternative'). None si no aplica."""
    if sym is None:
        return None
    txt = getattr(sym, 'text', None)
    if not txt or txt == '<EOF>':
        return None
    return txt


def _translate_antlr(msg, offending=None):
    """Traduce al espanol los mensajes en ingles que genera ANTLR para el lexer
    y el parser, conservando el texto del token problematico. Mejora la claridad
    del reporte de errores lexicos/sintacticos."""
    m = _re.match(r"token recognition error at: (.*)", msg)
    if m:
        return f"simbolo no reconocido: {m.group(1)}"
    m = _re.match(r"missing (.*?) at (.*)", msg)
    if m:
        return f"falta {m.group(1)} antes de {m.group(2)}"
    m = _re.match(r"extraneous input (.*?) expecting (.*)", msg)
    if m:
        return f"entrada inesperada {m.group(1)}; se esperaba {m.group(2)}"
    m = _re.match(r"mismatched input (.*?) expecting (.*)", msg)
    if m:
        return f"entrada no coincidente {m.group(1)}; se esperaba {m.group(2)}"
    m = _re.match(r"no viable alternative at input (.*)", msg)
    if m:
        # ANTLR concatena aqui el texto de varios tokens SIN espacios
        # ('fori:=0i', 'varlen'). Se prefiere senalar el token ofensor real.
        tok = _offending_text(offending)
        if tok:
            return f"construccion no valida cerca de '{tok}'"
        return "construccion sintactica no valida"
    return msg
