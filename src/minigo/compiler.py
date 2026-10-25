"""
Orquestador del compilador Mini-GO.

Pipeline:
    fuente -> Lexer -> Parser -> (errores lex/sint) -> TypeChecker
           -> (errores semanticos) -> LLVMEmitter -> objeto .obj
           -> enlazado (link.exe MSVC) -> ejecutable .exe

Cada fase se detiene si la anterior produjo errores.
"""

import os
import sys

# Holgura para el parser/visitor recursivos ante expresiones anidadas legitimas
# (el caso patologico se captura como error limpio en front_end).
sys.setrecursionlimit(max(sys.getrecursionlimit(), 5000))

_PG = os.path.join(os.path.dirname(__file__), 'parser_gen')
if _PG not in sys.path:
    sys.path.insert(0, _PG)

from antlr4 import InputStream, CommonTokenStream
from MiniGoLexer import MiniGoLexer
from MiniGoParser import MiniGoParser

from .errors import ErrorCollector, SyntaxErrorListener
from .typechecker import TypeChecker


class CompileResult:
    def __init__(self):
        self.errors = ErrorCollector()
        self.tree = None
        self.ir = None
        self.obj_path = None
        self.exe_path = None
        self.ok = False

    def error_lines(self):
        return [str(e) for e in self.errors]


def _find_unterminated_block_comment(src):
    """Devuelve (linea, columna) del '/*' sin cerrar, o None.

    El lexer de ANTLR, ante un '/*' sin su '*/', no reconoce el comentario y
    parte el '/*' en tokens sueltos, lo que produce un error SINTACTICO confuso
    en lugar de uno LEXICO claro. Esta pasada previa detecta el caso y permite
    reportarlo como error lexico. Respeta cadenas, runas y comentarios de linea
    para no confundirse.
    """
    i, n = 0, len(src)
    line, col = 1, 1

    def adv(k=1):
        nonlocal i, line, col
        for _ in range(k):
            if i < n:
                if src[i] == '\n':
                    line, col = line + 1, 1
                else:
                    col += 1
                i += 1

    while i < n:
        c = src[i]
        two = src[i:i + 2]
        if two == '//':                      # comentario de linea
            while i < n and src[i] != '\n':
                adv()
            continue
        if two == '/*':                      # comentario de bloque
            start = (line, col)
            adv(2)
            closed = False
            while i < n:
                if src[i:i + 2] == '*/':
                    adv(2)
                    closed = True
                    break
                adv()
            if not closed:
                return start
            continue
        if c == '"':                         # cadena interpretada
            adv()
            while i < n and src[i] not in ('"', '\n'):
                adv(2) if src[i] == '\\' else adv()
            if i < n and src[i] == '"':
                adv()
            continue
        if c == '`':                         # raw string (puede cruzar lineas)
            adv()
            while i < n and src[i] != '`':
                adv()
            if i < n:
                adv()
            continue
        if c == "'":                         # rune
            adv()
            while i < n and src[i] not in ("'", '\n'):
                adv(2) if src[i] == '\\' else adv()
            if i < n and src[i] == "'":
                adv()
            continue
        adv()
    return None


def _find_malformed_numbers(token_list):
    """Detecta numeros mal formados que el lexer, por 'maximal munch', parte en
    un literal numerico seguido inmediatamente (sin separacion) por OTRO numero
    o por un identificador: p. ej. '5x', '0x', '0b', '1_' (numero+identificador)
    y '0b12', '0o19' (numero+numero, donde el digito fuera de la base es a su vez
    un digito decimal). Go los rechaza en el analisis lexico. Devuelve
    [(texto, linea, columna_1based), ...].

    Un numero valido nunca queda pegado a otro numero ni a un identificador sin
    un operador o separador de por medio, asi que la adyacencia exacta (sin
    espacio) es una senal segura de literal mal formado.
    """
    NUM = (MiniGoLexer.INTLITERAL, MiniGoLexer.FLOATLITERAL)
    FOLLOW = NUM + (MiniGoLexer.IDENTIFIER,)
    real = [t for t in token_list if t.type >= 0 and t.channel == 0]
    out = []
    for a, b in zip(real, real[1:]):
        if (a.type in NUM and b.type in FOLLOW
                and b.start == a.stop + 1):
            out.append((a.text + b.text, a.line, a.column + 1))
    return out


def front_end(source_text, collector):
    """Ejecuta lexer, parser y chequeo semantico. Devuelve (tree, parser)."""
    # Descarta una marca BOM (U+FEFF) inicial, como hace Go. Un archivo valido
    # guardado con BOM (habitual en editores de Windows) compila igual y el BOM
    # no se convierte en un 'simbolo no reconocido'.
    if source_text and source_text[0] == '﻿':
        source_text = source_text[1:]
    # Pasada previa: detectar comentarios de bloque sin cerrar como error lexico
    # claro (de lo contrario el lexer los reportaria como error sintactico).
    pos = _find_unterminated_block_comment(source_text)
    if pos is not None:
        collector.add('LEXICO',
                      "comentario de bloque sin cerrar ('/*' sin su '*/')",
                      pos[0], pos[1])
        return None, None, False

    input_stream = InputStream(source_text)

    lexer = MiniGoLexer(input_stream)
    lexer.removeErrorListeners()
    lexer.addErrorListener(SyntaxErrorListener(collector, 'LEXICO'))

    tokens = CommonTokenStream(lexer)

    # Pasada lexica adicional: detectar numeros mal formados que el "maximal
    # munch" partiria en un numero pegado a otro numero o identificador
    # (p. ej. '5x', '0x', '1_', '0b12'). Se materializa el flujo (lo que dispara
    # los errores lexicos del listener) y luego se rebobina para el parser.
    tokens.fill()
    for txt, ln, colc in _find_malformed_numbers(tokens.tokens):
        collector.add('LEXICO', f"numero mal formado: '{txt}'", ln, colc)
    tokens.seek(0)

    # Si la fase lexica produjo errores, se detiene aqui igual que un compilador
    # real: se reportan los errores lexicos sin arrastrar errores sintacticos en
    # cascada, lo que da un reporte mas limpio e identificable.
    if collector.has_errors():
        return None, None, False

    parser = MiniGoParser(tokens)
    parser.removeErrorListeners()
    parser.addErrorListener(SyntaxErrorListener(collector, 'SINTACTICO'))

    # El parser y el visitor semantico son recursivos; una entrada
    # patologicamente anidada (cientos de parentesis) podria agotar la pila de
    # Python. Se captura para reportarlo como un error limpio en vez de un
    # traceback de RecursionError.
    try:
        tree = parser.root()

        # Si hubo errores lexicos/sintacticos, no se continua con la semantica.
        if collector.has_errors():
            return tree, parser, False

        checker = TypeChecker(collector)
        checker.check(tree)
    except RecursionError:
        # Ubicar el error donde el parser estaba al desbordarse (el sitio de
        # anidamiento) en lugar de un fijo [1:1].
        line, col = 1, 1
        try:
            tok = parser.getCurrentToken()
            if tok is not None:
                line, col = tok.line, tok.column + 1
        except Exception:
            pass
        collector.add('SINTACTICO',
                      "expresion demasiado anidada (se supero el limite de "
                      "recursion del compilador)", line, col)
        return None, parser, False

    return tree, parser, not collector.has_errors()


def analyze(source_text):
    """Solo analisis (front-end). Util para la GUI y los tests semanticos."""
    result = CompileResult()
    tree, parser, ok = front_end(source_text, result.errors)
    result.tree = tree
    result.ok = ok
    return result


def compile_source(source_text, out_base, emit_ir=True, link=True):
    """
    Analiza y, si no hay errores, genera codigo. Devuelve un CompileResult.

    out_base: ruta base de salida (sin extension). Se generan out_base.ll,
              out_base.obj y out_base.exe segun corresponda.
    """
    result = CompileResult()
    tree, parser, ok = front_end(source_text, result.errors)
    result.tree = tree
    if not ok:
        result.ok = False
        return result

    # Importacion diferida para no exigir llvmlite en analisis puro.
    from .codegen import LLVMEmitter

    emitter = LLVMEmitter()
    emitter.generate(tree)
    result.ir = emitter.ir_text()

    if emit_ir:
        with open(out_base + '.ll', 'w', encoding='utf-8') as f:
            f.write(result.ir)

    if link:
        emitter.emit_object(out_base + '.obj')
        result.obj_path = out_base + '.obj'
        exe = emitter.link_executable(out_base + '.obj', out_base + '.exe')
        result.exe_path = exe

    result.ok = True
    return result
