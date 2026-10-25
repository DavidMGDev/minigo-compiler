"""
Tabla de simbolos con manejo de ambitos (scopes) para Mini-GO.

Se implementa como una pila de ambitos (lista de diccionarios). El ambito 0
es el global; cada funcion, y cada bloque anidado (if/for/switch), abre un
ambito nuevo. Esto permite:

  * Que identificadores en distintos ambitos tengan el mismo nombre.
  * Detectar la redeclaracion de un identificador dentro del MISMO ambito.
  * Buscar un identificador desde el ambito mas interno hacia el global.
"""


class Symbol:
    # Clases de simbolo
    VAR = 'var'
    PARAM = 'param'
    FUNC = 'func'
    TYPE = 'type'
    CONST = 'const'

    def __init__(self, name, sym_type, kind, decl_ctx=None, token=None):
        self.name = name
        self.type = sym_type      # objeto types.Type
        self.kind = kind
        self.decl_ctx = decl_ctx  # nodo del arbol donde se declaro
        self.token = token        # Token ANTLR (para fila/columna)
        self.level = 0            # nivel del ambito donde vive
        # Campo reservado para la fase de generacion de codigo:
        #   - variables/params: puntero alloca o global LLVM
        #   - funciones: referencia a la funcion LLVM
        self.llvm = None
        self.llvm_type = None

    def is_global(self):
        return self.level == 0

    def __repr__(self):
        return f"<Symbol {self.kind} {self.name}:{self.type} lvl={self.level}>"


class SymbolTable:
    def __init__(self):
        self.scopes = [{}]   # el indice 0 es el ambito global

    # --- Manejo de ambitos ---
    def open_scope(self):
        self.scopes.append({})

    def close_scope(self):
        if len(self.scopes) > 1:
            self.scopes.pop()

    @property
    def level(self):
        return len(self.scopes) - 1

    # --- Insercion ---
    def insert(self, symbol: Symbol):
        symbol.level = self.level
        self.scopes[-1][symbol.name] = symbol
        return symbol

    # --- Busqueda ---
    def lookup(self, name):
        """Busca en todos los ambitos activos, del mas interno al global."""
        for scope in reversed(self.scopes):
            if name in scope:
                return scope[name]
        return None

    def lookup_current(self, name):
        """Busca solo en el ambito actual (para detectar redeclaraciones)."""
        return self.scopes[-1].get(name)

    def lookup_global(self, name):
        return self.scopes[0].get(name)

    # --- Depuracion ---
    def dump(self):
        lines = []
        for lvl, scope in enumerate(self.scopes):
            for name, sym in scope.items():
                lines.append(f"  [{lvl}] {sym.kind:6} {name} : {sym.type}")
        return "=== Tabla de Simbolos ===\n" + "\n".join(lines)
