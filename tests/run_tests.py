#!/usr/bin/env python
"""
Suite de pruebas del compilador Mini-GO.

  * tests/valid/*.mgo    -> deben compilar, enlazar y ejecutar.
                            Si existe el .out se compara la salida exacta.
  * tests/invalid/*.mgo  -> deben producir errores.
                            Si existe el .err, cada linea debe aparecer como
                            subcadena en algun error reportado.

Uso:
    python tests/run_tests.py [--no-run] [-v]

    --no-run : solo analiza (no genera/ejecuta codigo) los validos.
    -v       : modo verboso (muestra salida/IR de cada caso).
"""

import os
import sys
import glob

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(ROOT, 'src'))

from minigo import compiler

GREEN = '\033[92m'
RED = '\033[91m'
YELLOW = '\033[93m'
CYAN = '\033[96m'
RESET = '\033[0m'
BOLD = '\033[1m'


def norm(s):
    return s.replace('\r\n', '\n').replace('\r', '\n')


class Runner:
    def __init__(self, run_code=True, verbose=False):
        self.run_code = run_code
        self.verbose = verbose
        self.passed = 0
        self.failed = 0
        self.build = os.path.join(ROOT, 'build', 'tests')
        os.makedirs(self.build, exist_ok=True)
        self._emitter_cls = None
        if run_code:
            from minigo.codegen import LLVMEmitter, CodegenError
            self._emitter_cls = LLVMEmitter
            self._codegen_error = CodegenError

    def _ok(self, name, extra=''):
        self.passed += 1
        print(f"  {GREEN}[PASS]{RESET} {name}{('  ' + extra) if extra else ''}")

    def _fail(self, name, why):
        self.failed += 1
        print(f"  {RED}[FAIL]{RESET} {name}")
        for line in str(why).splitlines():
            print(f"         {line}")

    # ---- validos ----
    def run_valid(self, path):
        name = os.path.basename(path)
        with open(path, encoding='utf-8') as f:
            source = f.read()
        result = compiler.analyze(source)
        if not result.ok:
            errs = "\n".join(str(e) for e in result.errors)
            return self._fail(name, "se esperaba compilacion exitosa pero hubo errores:\n" + errs)

        if not self.run_code:
            return self._ok(name, '(solo analisis)')

        base = os.path.join(self.build, os.path.splitext(name)[0])
        try:
            emitter = self._emitter_cls()
            emitter.generate(result.tree)
            emitter.emit_object(base + '.obj')
            exe = emitter.link_executable(base + '.obj', base + '.exe')
            out, rc = emitter.run_executable(exe)
        except Exception as e:
            return self._fail(name, "fallo en generacion/enlazado/ejecucion:\n" + str(e))

        out_file = os.path.splitext(path)[0] + '.out'
        if os.path.exists(out_file):
            with open(out_file, encoding='utf-8') as f:
                expected = f.read()
            if norm(out).rstrip('\n') != norm(expected).rstrip('\n'):
                return self._fail(name,
                    f"salida distinta de la esperada.\n"
                    f"--- esperado ---\n{expected}\n--- obtenido ---\n{out}")
            if self.verbose:
                print(f"{CYAN}--- salida {name} ---{RESET}\n{out}")
            return self._ok(name, f'(rc={rc}, salida verificada)')
        else:
            if rc != 0:
                return self._fail(name, f"el programa retorno codigo {rc}")
            return self._ok(name, f'(rc={rc}, sin .out)')

    # ---- invalidos ----
    def run_invalid(self, path):
        name = os.path.basename(path)
        with open(path, encoding='utf-8') as f:
            source = f.read()
        result = compiler.analyze(source)
        if result.ok:
            return self._fail(name, "se esperaban errores pero la compilacion fue exitosa")

        all_errors = "\n".join(str(e) for e in result.errors)
        err_file = os.path.splitext(path)[0] + '.err'
        if os.path.exists(err_file):
            with open(err_file, encoding='utf-8') as f:
                needles = [l.strip() for l in f if l.strip()]
            missing = [n for n in needles if n not in all_errors]
            if missing:
                return self._fail(name,
                    "no se encontraron las subcadenas esperadas: " + repr(missing) +
                    "\n--- errores obtenidos ---\n" + all_errors)
        if self.verbose:
            print(f"{YELLOW}--- errores {name} ---{RESET}\n{all_errors}")
        return self._ok(name, f'({len(result.errors)} error(es) detectado(s))')

    def run_all(self):
        print(f"{BOLD}========================================{RESET}")
        print(f"{BOLD}  Suite de pruebas Mini-GO{RESET}")
        print(f"{BOLD}========================================{RESET}")

        print(f"\n{BOLD}--- Programas VALIDOS (deben compilar y ejecutar) ---{RESET}")
        for path in sorted(glob.glob(os.path.join(HERE, 'valid', '*.mgo'))):
            self.run_valid(path)

        print(f"\n{BOLD}--- Programas INVALIDOS (deben reportar errores) ---{RESET}")
        for path in sorted(glob.glob(os.path.join(HERE, 'invalid', '*.mgo'))):
            self.run_invalid(path)

        total = self.passed + self.failed
        print(f"\n{BOLD}========================================{RESET}")
        color = GREEN if self.failed == 0 else RED
        print(f"{color}{BOLD}  Resultado: {self.passed}/{total} pruebas pasaron{RESET}")
        print(f"{BOLD}========================================{RESET}")
        return self.failed == 0


if __name__ == '__main__':
    run_code = '--no-run' not in sys.argv
    verbose = '-v' in sys.argv
    runner = Runner(run_code=run_code, verbose=verbose)
    ok = runner.run_all()
    sys.exit(0 if ok else 1)
