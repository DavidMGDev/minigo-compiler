"""
Modelo de tipos de Mini-GO.

Tipos soportados:
  * Primitivos: int, float64, bool, string, rune, void
  * Compuestos: array [N]T, slice []T, struct { campos }, func(params) ret

Se proveen utilidades de igualdad estructural (`equals`) y de impresion
legible (`__str__`) usadas tanto por el chequeo de tipos como por los
mensajes de error.
"""


class Type:
    """Clase base de todos los tipos."""
    def equals(self, other):
        return self is other

    def is_primitive(self):
        return False

    def is_numeric(self):
        return False


class PrimitiveType(Type):
    INT = 'int'
    FLOAT = 'float64'
    BOOL = 'bool'
    STRING = 'string'
    RUNE = 'rune'
    VOID = 'void'

    def __init__(self, name):
        self.name = name

    def equals(self, other):
        return isinstance(other, PrimitiveType) and other.name == self.name

    def is_primitive(self):
        # 'void' no cuenta como tipo primitivo asignable/inferible.
        return self.name in (self.INT, self.FLOAT, self.BOOL,
                             self.STRING, self.RUNE)

    def is_numeric(self):
        return self.name in (self.INT, self.FLOAT, self.RUNE)

    def is_integer(self):
        return self.name in (self.INT, self.RUNE)

    def __str__(self):
        return self.name


class ArrayType(Type):
    def __init__(self, elem, size):
        self.elem = elem
        self.size = size  # entero >= 0

    def equals(self, other):
        return (isinstance(other, ArrayType)
                and other.size == self.size
                and self.elem.equals(other.elem))

    def __str__(self):
        return f"[{self.size}]{self.elem}"


class SliceType(Type):
    def __init__(self, elem):
        self.elem = elem

    def equals(self, other):
        return isinstance(other, SliceType) and self.elem.equals(other.elem)

    def __str__(self):
        return f"[]{self.elem}"


class StructType(Type):
    """
    Tipo registro. `fields` es una lista de tuplas (nombre, Type) que conserva
    el orden de declaracion. `name` es el nombre con que se declaro via
    `type X struct{...}` (cadena vacia si es anonimo).
    """
    def __init__(self, fields, name=''):
        self.fields = fields
        self.name = name

    def field_type(self, field_name):
        for n, t in self.fields:
            if n == field_name:
                return t
        return None

    def field_index(self, field_name):
        for i, (n, _) in enumerate(self.fields):
            if n == field_name:
                return i
        return -1

    def equals(self, other):
        if not isinstance(other, StructType):
            return False
        # Si ambos tienen nombre, se comparan por nombre (tipos con nombre son
        # distintos aunque tengan la misma estructura, como en Go).
        if self.name and other.name:
            return self.name == other.name
        if len(self.fields) != len(other.fields):
            return False
        for (n1, t1), (n2, t2) in zip(self.fields, other.fields):
            if n1 != n2 or not t1.equals(t2):
                return False
        return True

    def __str__(self):
        if self.name:
            return self.name
        inner = '; '.join(f"{n} {t}" for n, t in self.fields)
        return f"struct {{ {inner} }}"


class FuncType(Type):
    def __init__(self, params, ret):
        self.params = params  # lista de Type
        self.ret = ret        # Type (puede ser VOID)

    def equals(self, other):
        if not isinstance(other, FuncType):
            return False
        if len(self.params) != len(other.params):
            return False
        if not self.ret.equals(other.ret):
            return False
        return all(a.equals(b) for a, b in zip(self.params, other.params))

    def __str__(self):
        ps = ', '.join(str(p) for p in self.params)
        if isinstance(self.ret, PrimitiveType) and self.ret.name == PrimitiveType.VOID:
            return f"func({ps})"
        return f"func({ps}) {self.ret}"


class ErrorType(Type):
    """Tipo centinela: indica un error ya reportado. No se vuelve a reportar."""
    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def equals(self, other):
        return True  # absorbe comparaciones para no encadenar errores

    def __str__(self):
        return "<error>"


# --- Singletons de conveniencia ---
INT = PrimitiveType(PrimitiveType.INT)
FLOAT = PrimitiveType(PrimitiveType.FLOAT)
BOOL = PrimitiveType(PrimitiveType.BOOL)
STRING = PrimitiveType(PrimitiveType.STRING)
RUNE = PrimitiveType(PrimitiveType.RUNE)
VOID = PrimitiveType(PrimitiveType.VOID)
ERROR = ErrorType()

# Tipos primitivos reconocidos por nombre (para resolver declType IDENTIFIER).
PREDECLARED_TYPES = {
    'int': INT,
    'float64': FLOAT,
    'bool': BOOL,
    'string': STRING,
    'rune': RUNE,
}


def is_error(t):
    return isinstance(t, ErrorType)


def parse_int_literal(text):
    """
    Convierte un literal entero con formato GoLang a un entero de Python.
    Acepta decimal, hexadecimal (0x), octal moderno (0o), binario (0b) y la
    forma octal heredada con cero a la izquierda (p. ej. 0755), ademas de
    separadores '_'. Nunca lanza excepcion: ante un literal mal formado
    devuelve el valor de sus digitos decimales.
    """
    t = text.replace('_', '')
    low = t.lower()
    try:
        if low.startswith('0x'):
            return int(t, 16)
        if low.startswith('0o'):
            return int(t[2:], 8)
        if low.startswith('0b'):
            return int(t[2:], 2)
        if len(t) > 1 and t[0] == '0':
            return int(t, 8)          # octal heredado: 0755 -> 493
        return int(t, 10)
    except ValueError:
        digits = ''.join(c for c in t if c.isdigit())
        return int(digits or '0', 10)


def parse_float_literal(text):
    """
    Convierte un literal flotante con formato GoLang a un float de Python.
    Acepta la forma decimal (3.14, .5, 1., 1e10, 3.14e-2), la forma hexadecimal
    (0x1p4, 0x1.8p-3) y los separadores '_'. Devuelve None si no se puede
    plegar (se usa solo para deteccion de division por cero en compilacion, por
    lo que un fallo simplemente significa "no constante").
    """
    t = text.replace('_', '')
    try:
        if t[:2].lower() == '0x':
            return float.fromhex(t)
        return float(t)
    except (ValueError, OverflowError):
        return None
