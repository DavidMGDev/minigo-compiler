# Mini-Go compiler

A compiler for Mini-Go, a subset of Go, written in Python with ANTLR4 and LLVM (llvmlite). It parses a program, checks scopes and types against a symbol table, emits LLVM IR and links a native x86-64 Windows executable. A small Tkinter IDE jumps to the line and column of each error. The test suite has 14 valid programs, checked against their expected output, and 27 invalid ones, checked against their expected error.

Final project for Compilers & Interpreters at Instituto Tecnológico de Costa Rica (San Carlos campus), taught by Prof. Oscar Víquez Acuña. Built by Kenneth Araya and David Molina, March to June 2026, and published here afterwards in a single commit. The rest of this README is in Spanish, as submitted.

```powershell
pip install -r requirements.txt
python ide.py                      # IDE
python minigoc.py tests/valid/05_metodos.mgo --emit-ir --run
python tests/run_tests.py          # full test suite
```

Linking needs MSVC Build Tools 2022 and the Windows 10 SDK. Regenerating the parser needs Java 17+.

---

## Compilador Mini-GO

Proyecto Final — **Compiladores e Intérpretes**
Instituto Tecnológico de Costa Rica, Sede Regional San Carlos
Prof. Oscar Víquez Acuña

**Autores:** Kenneth Araya · David Molina

Compilador para **Mini-GO** (un subconjunto de GoLang) que realiza análisis
léxico, sintáctico, chequeo de alcances y de tipos, y **genera código de máquina
real x86-64 vía LLVM**, enlazando un ejecutable nativo `.exe`. Incluye un
**editor/IDE** gráfico.

---

## Arquitectura

```
fuente .mgo
   │  ANTLR4 (scanner + parser)            -> src/grammar/MiniGo.g4
   ▼
árbol de análisis (parse tree)
   │  TypeChecker  (patrón Visitor ANTLR4) -> src/minigo/typechecker.py
   ▼  + Tabla de Símbolos con ámbitos      -> src/minigo/symbols.py
árbol decorado (tipos y símbolos)
   │  LLVMEmitter  (patrón Visitor ANTLR4) -> src/minigo/codegen.py
   ▼  llvmlite
LLVM IR  ->  objeto x86-64 (.obj)  ->  link.exe (MSVC)  ->  ejecutable (.exe)
```

| Componente | Archivo |
|---|---|
| Gramática ANTLR4 | `src/grammar/MiniGo.g4` |
| Parser generado | `src/minigo/parser_gen/` |
| Manejo de errores (fila/columna) | `src/minigo/errors.py` |
| Modelo de tipos | `src/minigo/types.py` |
| Tabla de símbolos (ámbitos) | `src/minigo/symbols.py` |
| Chequeo de alcances y tipos | `src/minigo/typechecker.py` |
| Generación de código LLVM + enlazado | `src/minigo/codegen.py` |
| Orquestador del pipeline | `src/minigo/compiler.py` |
| CLI | `minigoc.py` |
| IDE (Tkinter) | `ide.py`, `src/minigo/gui.py` |
| Pruebas + runner | `tests/` |

---

## Requisitos

- **Python 3.10+** (probado en 3.14)
- **Java 17+** (solo para *regenerar* el parser desde la gramática; el parser ya
  viene generado en `src/minigo/parser_gen/`)
- **MSVC Build Tools 2022** + **Windows 10 SDK** (proveen `link.exe` y las
  bibliotecas de C para enlazar el ejecutable nativo)
- Paquetes de Python: ver `requirements.txt`

Instalación de dependencias de Python:

```powershell
pip install -r requirements.txt
```

---

## Uso

### IDE gráfico (recomendado)

```powershell
python ide.py
```

- Editor con números de línea y resaltado de sintaxis.
- **Archivo**: Nuevo / Abrir / Guardar / Guardar como.
- **Compilar** (F5) y **Compilar y Ejecutar** (F6).
- Panel de **Errores**: al hacer clic en un error, el cursor salta a la
  **línea y columna** exactas.
- **Ver Tokens** y **Ver LLVM IR**.

### Línea de comandos

```powershell
# Analizar, generar IR, enlazar el .exe y ejecutarlo
python minigoc.py tests/valid/05_metodos.mgo --emit-ir --run

# Ver los tokens del scanner
python minigoc.py archivo.mgo --tokens

# Generar también el ensamblador x86
python minigoc.py archivo.mgo --emit-asm
```

Opciones: `-o/--out`, `--emit-ir`, `--emit-asm`, `--no-link`, `--run`, `--tokens`.

---

## Sintaxis: punto y coma explícito

A diferencia de Go, Mini-GO **no** realiza inserción automática de punto y coma
(*automatic semicolon insertion*). Cada **declaración, sentencia y bloque** debe
terminar de forma **explícita** con `;`:

```go
package main;

var saludo string = `hola`;

func suma(a int, b int) int {
	return a + b;
};

func main() {
	var x int = suma(2, 3);
	println(x);
};
```

Nótese el `;` tras `package main`, tras cada `var`/`return`/`println` y tras la
llave de cierre `}` de cada función. Un programa copiado tal cual desde Go suele
necesitar que se añadan estos `;` para compilar en Mini-GO.

---

## Pruebas

```powershell
python tests/run_tests.py        # compila, enlaza, ejecuta y verifica salida
python tests/run_tests.py -v     # modo verboso
python tests/run_tests.py --no-run   # solo análisis (sin generar binarios)
```

- `tests/valid/`   → programas correctos (se verifica la salida con el `.out`).
- `tests/invalid/` → programas con errores (se verifica el mensaje con el `.err`).

---

## Regenerar el parser (opcional)

```powershell
python build_parser.py
```

Requiere Java. Usa `tools/antlr-4.13.2-complete.jar`.
