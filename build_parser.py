#!/usr/bin/env python
"""
Regenera el parser/lexer/visitor de Python a partir de la gramatica ANTLR4.
Requiere Java en el PATH y el jar en tools/.

    python build_parser.py
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
JAR = os.path.join(HERE, 'tools', 'antlr-4.13.2-complete.jar')
GRAMMAR = os.path.join(HERE, 'src', 'grammar', 'MiniGo.g4')
OUT = os.path.join(HERE, 'src', 'minigo', 'parser_gen')


def main():
    if not os.path.exists(JAR):
        print(f"No se encontro el jar de ANTLR en {JAR}")
        return 1
    os.makedirs(OUT, exist_ok=True)
    cmd = ['java', '-jar', JAR, '-Dlanguage=Python3', '-visitor',
           '-no-listener', '-o', OUT, GRAMMAR]
    print('Ejecutando:', ' '.join(cmd))
    proc = subprocess.run(cmd)
    if proc.returncode == 0:
        # asegurar que parser_gen sea un paquete
        init = os.path.join(OUT, '__init__.py')
        if not os.path.exists(init):
            open(init, 'w').close()
        print('Parser regenerado en', OUT)
    else:
        print('Fallo la generacion del parser')
    return proc.returncode


if __name__ == '__main__':
    sys.exit(main())
