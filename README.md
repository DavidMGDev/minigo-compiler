# Mini-Go compiler

A compiler for a subset of Go that turns a source file into a real Windows program. It checks the code, reports each error with its line and column, and produces native x86-64 machine code through LLVM. It comes with a small editor that jumps to the error you click.

Built by Kenneth Araya and David Molina as the final project of Compilers and Interpreters at Instituto Tecnológico de Costa Rica (San Carlos campus, Prof. Oscar Víquez Acuña), March to June 2026. It was published here afterwards in a single commit.

*[Versión en español](README.es.md)*

![The stages of the compiler, from source file to executable](docs/compiler-stages.svg)

## What it compiles

```go
package main;

func suma(a int, b int) int {
	return a + b;
};

func main() {
	var x int = suma(2, 3);
	println(x);
};
```

- Variables, functions, recursion, structs, arrays and slices, with `len`, `cap` and `append`.
- `if`, the forms of `for`, `switch`, `break` and `continue`.
- `int`, `float64`, `bool`, `string` and `rune`, with type inference for these basic types.

It is a subset: there are no pointers, maps, interfaces, goroutines or composite literals, and a function returns one value. Unlike Go, every declaration, statement and block needs its own `;`.

## How it works

| Stage | Code |
|---|---|
| Grammar, and the lexer and parser ANTLR4 generates from it | `src/grammar/MiniGo.g4`, `src/minigo/parser_gen/` |
| Scopes and types | `src/minigo/symbols.py`, `src/minigo/typechecker.py` |
| LLVM IR, object file and linking | `src/minigo/codegen.py` |
| Putting the stages together | `src/minigo/compiler.py` |
| Command line and editor | `minigoc.py`, `ide.py` |

Each stage only runs if the one before it found no errors.

## Run it

You need Windows, Python 3.10 or later, and the MSVC Build Tools 2022 with the Windows 10 SDK, which provide the linker.

```powershell
pip install -r requirements.txt
python ide.py                                                  # the editor
python minigoc.py tests/valid/05_metodos.mgo --emit-ir --run   # the command line
```

`--tokens`, `--emit-ir` and `--emit-asm` show what each stage produced.

## Tests

```powershell
python tests/run_tests.py            # everything
python tests/run_tests.py --no-run   # only the analysis, no linker needed
```

There are 41 test programs. The 14 valid ones are compiled, linked and run, and their output is compared with the expected one. The 27 invalid ones must be rejected with the expected error. CI runs all of them on Windows. The editor has no automated tests.
