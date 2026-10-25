#!/usr/bin/env python
"""
Compilador Mini-GO  -  Interfaz de linea de comandos (CLI).

Uso:
    python minigoc.py archivo.mgo [opciones]

Opciones:
    -o, --out BASE     Ruta base de salida (por defecto: build/<nombre>)
    --emit-ir          Escribe el LLVM IR (.ll)
    --emit-asm         Escribe el ensamblador x86 (.s)
    --no-link          No enlaza el ejecutable (solo .obj)
    --run              Ejecuta el .exe generado y muestra su salida
    --tokens           Muestra la lista de tokens del scanner
    -h, --help         Muestra esta ayuda

Pipeline:
    fuente -> scanner -> parser -> chequeo de tipos -> LLVM IR
           -> objeto x86 (.obj) -> enlazado (link.exe MSVC) -> ejecutable (.exe)
"""

import argparse
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'src'))

from minigo import compiler
from minigo.codegen import LLVMEmitter, CodegenError


def show_tokens(source_text):
    import os as _os
    sys.path.insert(0, _os.path.join(HERE, 'src', 'minigo', 'parser_gen'))
    from antlr4 import InputStream, CommonTokenStream
    from MiniGoLexer import MiniGoLexer
    lexer = MiniGoLexer(InputStream(source_text))
    # Sin esto, el ConsoleErrorListener por defecto de ANTLR vuelca a stderr un
    # error en ingles (con columna base-0) ante un token ilegal, duplicando el
    # error [LEXICO] limpio que ya produce analyze().
    lexer.removeErrorListeners()
    stream = CommonTokenStream(lexer)
    stream.fill()
    names = lexer.symbolicNames
    print("=== TOKENS ===")
    for tok in stream.tokens:
        if tok.type < 0:
            continue
        tname = names[tok.type] if tok.type < len(names) else str(tok.type)
        text = tok.text.replace('\n', '\\n')
        print(f"  L{tok.line}:C{tok.column + 1:<3} {tname:<24} {text!r}")


def main(argv=None):
    # Evita que la impresion de un mensaje de error que contenga un caracter
    # fuera de la pagina de codigos de la consola (cp1252 en Windows) reviente
    # con UnicodeEncodeError: se sustituye el caracter en vez de fallar. No
    # altera la salida de programas que no contienen tales caracteres.
    for _stream in (sys.stdout, sys.stderr):
        try:
            _stream.reconfigure(errors='replace')
        except Exception:
            pass

    ap = argparse.ArgumentParser(prog='minigoc', add_help=True,
                                 description='Compilador Mini-GO (x86 via LLVM).')
    ap.add_argument('file', help='archivo fuente .mgo')
    ap.add_argument('-o', '--out', default=None, help='ruta base de salida')
    ap.add_argument('--emit-ir', action='store_true', help='escribe el LLVM IR (.ll)')
    ap.add_argument('--emit-asm', action='store_true', help='escribe el ensamblador x86 (.s)')
    ap.add_argument('--no-link', action='store_true', help='no enlaza el ejecutable')
    ap.add_argument('--run', action='store_true', help='ejecuta el .exe generado')
    ap.add_argument('--tokens', action='store_true', help='muestra los tokens')
    args = ap.parse_args(argv)

    if not os.path.exists(args.file):
        print(f"error: no existe el archivo '{args.file}'")
        return 2

    with open(args.file, encoding='utf-8') as f:
        source = f.read()

    if args.tokens:
        show_tokens(source)
        print()

    # Determinar base de salida
    if args.out:
        out_base = args.out
    else:
        build_dir = os.path.join(HERE, 'build')
        os.makedirs(build_dir, exist_ok=True)
        name = os.path.splitext(os.path.basename(args.file))[0]
        out_base = os.path.join(build_dir, name)

    # 1) Analisis (front-end)
    result = compiler.analyze(source)
    if not result.ok:
        print("Compilacion fallida. Errores encontrados:")
        for e in result.errors:
            print("  " + str(e))
        return 1

    print("Analisis exitoso (scanner + parser + chequeo de tipos sin errores).")

    # 2) Generacion de codigo
    try:
        emitter = LLVMEmitter()
        emitter.generate(result.tree)
    except CodegenError as e:
        print(f"Error de generacion de codigo: {e}")
        return 1

    if args.emit_ir:
        path = out_base + '.ll'
        open(path, 'w', encoding='utf-8').write(emitter.ir_text())
        print(f"  LLVM IR escrito en: {path}")

    if args.emit_asm:
        emitter.emit_assembly(out_base + '.s')
        print(f"  Ensamblador x86 escrito en: {out_base}.s")

    try:
        emitter.emit_object(out_base + '.obj')
        print(f"  Objeto x86-64 escrito en: {out_base}.obj")
    except Exception as e:
        print(f"Error al emitir el objeto: {e}")
        return 1

    if not args.no_link:
        try:
            exe = emitter.link_executable(out_base + '.obj', out_base + '.exe')
            print(f"  Ejecutable nativo: {exe}")
        except CodegenError as e:
            print(f"  Advertencia de enlazado: {e}")
            return 0

        if args.run:
            print("=== Ejecucion ===")
            out, rc = emitter.run_executable(exe)
            sys.stdout.write(out)
            print(f"=== fin (codigo de salida {rc}) ===")

    return 0


if __name__ == '__main__':
    sys.exit(main())
