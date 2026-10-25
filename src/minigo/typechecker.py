"""
Chequeo semantico: alcances y tipos. Es un visitor de ANTLR que recorre el
arbol, va llenando la tabla de simbolos y revisando los tipos. Cada error que
encuentra lo reporta con su fila y columna. De paso deja anotado en los nodos
el tipo y el simbolo que resolvio, para que el generador de codigo no tenga que
volver a buscarlos.
"""

import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), 'parser_gen'))

from MiniGoParser import MiniGoParser
from MiniGoVisitor import MiniGoVisitor

from . import types as T
from .types import (INT, FLOAT, BOOL, STRING, RUNE, VOID, ERROR, is_error,
                    ArrayType, SliceType, StructType, FuncType, PrimitiveType,
                    PREDECLARED_TYPES)
from .symbols import Symbol, SymbolTable


# Conjuntos de operadores por categoria
_MUL_OPS = {'*', '/', '%', '<<', '>>', '&', '&^'}
_ADD_OPS = {'+', '-', '|', '^'}
_REL_OPS = {'==', '!=', '<', '<=', '>', '>='}
_EQ_OPS = {'==', '!='}
_ORD_OPS = {'<', '<=', '>', '>='}
_BIT_OPS = {'<<', '>>', '&', '&^', '|', '^'}


class TypeChecker(MiniGoVisitor):

    def __init__(self, collector):
        self.collector = collector
        self.table = SymbolTable()
        # Pila de tipos de retorno de las funciones que se estan visitando.
        self.return_stack = []
        # Profundidad de loops (para validar break/continue, informativo).
        self.loop_depth = 0

    #  Utilidades de error y posicion
    def error(self, msg, node):
        line, col = self._pos(node)
        self.collector.add('SEMANTICO', msg, line, col)

    def _pos(self, node):
        if node is None:
            return (0, 0)
        if hasattr(node, 'symbol'):          # TerminalNode
            tok = node.symbol
        elif hasattr(node, 'line') and hasattr(node, 'column'):  # Token
            tok = node
        else:                                # ParserRuleContext
            tok = node.start
        return (tok.line, tok.column + 1)

    #  Resolucion de tipos declarados (declType)
    def resolve_type(self, ctx):
        """Convierte un nodo declType en un objeto types.Type."""
        if ctx is None:
            return VOID
        cls = type(ctx).__name__
        if cls == 'DeclTypeParenContext':
            return self.resolve_type(ctx.declType())
        if cls == 'DeclTypeNameContext':
            name = ctx.IDENTIFIER().getText()
            if name in PREDECLARED_TYPES:
                return PREDECLARED_TYPES[name]
            sym = self.table.lookup(name)
            if sym is not None and sym.kind == Symbol.TYPE:
                return sym.type
            self.error(f"tipo no declarado '{name}'", ctx.IDENTIFIER())
            return ERROR
        if cls == 'DeclTypeSliceContext':
            return self.resolve_type_slice(ctx.sliceDeclType())
        if cls == 'DeclTypeArrayContext':
            return self.resolve_type_array(ctx.arrayDeclType())
        if cls == 'DeclTypeStructContext':
            return self.resolve_type_struct(ctx.structDeclType())
        return ERROR

    def resolve_type_slice(self, ctx):
        return SliceType(self.resolve_type(ctx.declType()))

    def resolve_type_array(self, ctx):
        size = T.parse_int_literal(ctx.INTLITERAL().getText())
        if size < 0:
            self.error("el tamano de un arreglo no puede ser negativo",
                       ctx.INTLITERAL())
            size = 0
        return ArrayType(self.resolve_type(ctx.declType()), size)

    def resolve_type_struct(self, ctx, name=''):
        fields = []
        seen = set()
        if ctx.structMemDecls() is not None:
            for mem in ctx.structMemDecls().singleVarDeclNoExps():
                ftype = self.resolve_type(mem.declType())
                for idn in mem.identifierList().IDENTIFIER():
                    fname = idn.getText()
                    if fname in seen:
                        self.error(f"campo '{fname}' duplicado en el struct", idn)
                        continue
                    seen.add(fname)
                    fields.append((fname, ftype))
        return StructType(fields, name)

    #  Punto de entrada: dos pasadas a nivel superior
    def check(self, root_ctx):
        # --- Pasada 1: registrar nombres de tipos (vacios), luego resolverlos ---
        top = root_ctx.topDeclarationList()
        type_decl_ctxs = []
        for child in top.getChildren():
            cname = type(child).__name__
            if cname in ('TypeDeclSingleContext', 'TypeDeclGroupContext', 'TypeDeclEmptyContext'):
                type_decl_ctxs.append(child)
        self._predeclare_types(type_decl_ctxs)

        # --- Pasada 1b: registrar firmas de funciones y variables globales ---
        for child in top.getChildren():
            cname = type(child).__name__
            if cname == 'FuncDeclContext':
                self._declare_func_signature(child)

        # --- Pasada 2a: pre-declarar los NOMBRES de las globales TIPADAS con su
        #     tipo declarado, para que el inicializador de una global pueda
        #     referenciar otra global declarada DESPUES (el ambito de paquete de
        #     Go es independiente del orden). Las inferidas se declaran en 2b, en
        #     orden textual, porque su tipo depende del inicializador. ---
        self._predeclare_global_vars(top)

        # --- Pasada 2b: revisar inicializadores de globales / declarar inferidas
        #     (en orden textual). Todas las globales TIPADAS ya son visibles, y
        #     se declaran ANTES de revisar cualquier cuerpo de funcion. ---
        for child in top.getChildren():
            cname = type(child).__name__
            if cname in ('VarDeclSingleContext', 'VarDeclGroupContext', 'VarDeclEmptyContext'):
                self.visit(child)
        # --- Pasada 3: cuerpos de funciones (todas las globales ya son visibles) ---
        for child in top.getChildren():
            if type(child).__name__ == 'FuncDeclContext':
                self._check_func_body(child)

    def _predeclare_global_vars(self, top):
        """Pre-declara los nombres de las variables globales TIPADAS (con su tipo
        declarado) antes de revisar ningun inicializador, de modo que un
        inicializador global pueda referenciar otra global declarada despues,
        como en el ambito de paquete de Go. Los simbolos creados se guardan en el
        contexto (predeclared_syms) para que el visitor no los redeclare en 2b.
        Las globales inferidas no se tocan aqui: su tipo depende del
        inicializador y se declaran en orden textual en la pasada 2b."""
        for child in top.getChildren():
            cname = type(child).__name__
            if cname == 'VarDeclSingleContext':
                singles = [child.singleVarDecl()]
            elif cname == 'VarDeclGroupContext':
                singles = list(child.innerVarDecls().singleVarDecl())
            else:
                continue
            for s in singles:
                scn = type(s).__name__
                if scn == 'VarTypedInitContext':
                    declared = self.resolve_type(s.declType())
                    idns = s.identifierList().IDENTIFIER()
                elif scn == 'VarTypedNoInitContext':
                    node = s.singleVarDeclNoExps()
                    declared = self.resolve_type(node.declType())
                    idns = node.identifierList().IDENTIFIER()
                else:
                    continue  # VarInferred: se declara en 2b
                s.predeclared_syms = [self._declare_var(idn, declared, s)
                                      for idn in idns]
                s.var_type = declared

    # ---- Registro de tipos ----
    def _predeclare_types(self, type_decl_ctxs):
        singles = []
        for ctx in type_decl_ctxs:
            cname = type(ctx).__name__
            if cname == 'TypeDeclSingleContext':
                singles.append(ctx.singleTypeDecl())
            elif cname == 'TypeDeclGroupContext':
                singles.extend(ctx.innerTypeDecls().singleTypeDecl())
        # 1) crear placeholders por nombre
        placeholders = {}
        for st in singles:
            name = st.IDENTIFIER().getText()
            if self.table.lookup_current(name) is not None:
                self.error(f"'{name}' ya fue declarado en este ambito",
                           st.IDENTIFIER())
                continue
            ph = StructType([], name)  # placeholder; se completa abajo
            sym = Symbol(name, ph, Symbol.TYPE, decl_ctx=st,
                         token=st.IDENTIFIER().symbol)
            self.table.insert(sym)
            placeholders[name] = (sym, st, ph)
        # 2) resolver definicion de cada tipo
        for name, (sym, st, ph) in placeholders.items():
            resolved = self.resolve_type(st.declType())
            if isinstance(resolved, StructType):
                # completar el placeholder in-place para preservar referencias
                ph.fields = resolved.fields
                ph.name = name
                sym.type = ph
            else:
                sym.type = resolved
            st.decl_symbol = sym

    def _declare_func_signature(self, ctx):
        front = ctx.funcFrontDecl()
        name = front.IDENTIFIER().getText()
        params = []
        param_info = []  # (nombre_token, Type)
        if front.funcArgDecls() is not None:
            for noexp in front.funcArgDecls().singleVarDeclNoExps():
                ptype = self.resolve_type(noexp.declType())
                for idn in noexp.identifierList().IDENTIFIER():
                    params.append(ptype)
                    param_info.append((idn, ptype))
        ret = self.resolve_type(front.declType()) if front.declType() is not None else VOID
        if self.table.lookup_current(name) is not None:
            self.error(f"'{name}' ya fue declarado en este ambito",
                       front.IDENTIFIER())
            return
        sym = Symbol(name, FuncType(params, ret), Symbol.FUNC,
                     decl_ctx=ctx, token=front.IDENTIFIER().symbol)
        sym.ret_type = ret
        sym.param_info = param_info
        sym.param_types = params
        self.table.insert(sym)
        ctx.func_symbol = sym

    def _check_func_body(self, ctx):
        front = ctx.funcFrontDecl()
        sym = getattr(ctx, 'func_symbol', None)
        if sym is None:
            # La funcion fue rechazada (p.ej. nombre redeclarado). No se revisa
            # su cuerpo para no emitir errores en cascada (parametros sin
            # insertar, "retornos fantasma", identificadores no declarados...).
            return
        ret = sym.ret_type

        self.table.open_scope()
        # Insertar parametros en el ambito de la funcion
        param_symbols = []
        if sym is not None:
            seen = set()
            for idn, ptype in sym.param_info:
                pname = idn.getText()
                if pname in seen:
                    self.error(f"parametro '{pname}' duplicado", idn)
                    continue
                seen.add(pname)
                psym = Symbol(pname, ptype, Symbol.PARAM, decl_ctx=idn,
                              token=idn.symbol)
                self.table.insert(psym)
                param_symbols.append(psym)
        ctx.param_symbols = param_symbols

        self.return_stack.append(ret)
        # Visitar el cuerpo (sin abrir otro scope: el bloque del cuerpo
        # comparte el ambito de los parametros, como en Go).
        for st in ctx.block().statementList().statement():
            self.visit(st)
        self.return_stack.pop()

        # Chequeo simple de retorno: una funcion no-void debe contener al
        # menos un return (la falta total se reporta; las rutas incompletas
        # se cubren con un retorno por defecto en la generacion de codigo).
        if not is_error(ret) and not (isinstance(ret, PrimitiveType) and ret.name == 'void'):
            if not self._block_terminates(ctx.block()):
                self.error(f"la funcion '{front.IDENTIFIER().getText()}' debe "
                           f"retornar un valor de tipo {ret} en todas sus rutas",
                           front.IDENTIFIER())
        self.table.close_scope()

    # ---- Analisis de rutas de retorno (sentencia terminal, estilo Go) ----
    #  Una funcion no-void es valida si su cuerpo "termina": toda ruta de
    #  ejecucion acaba en return (o en un for infinito sin break, en un if/else
    #  donde ambas ramas terminan, o en un switch con default cuyas clausulas
    #  terminan). Sustituye al chequeo anterior de "existe algun return".
    def _block_terminates(self, block_ctx):
        stmts = block_ctx.statementList().statement()
        if not stmts:
            return False
        return self._stmt_terminates(stmts[-1])

    def _stmt_terminates(self, st):
        cn = type(st).__name__
        if cn == 'ReturnStmtContext':
            return True
        if cn == 'BlockStmtContext':
            return self._block_terminates(st.block())
        if cn == 'IfStmtContext':
            return self._if_terminates(st.ifStatement())
        if cn == 'SwitchStmtContext':
            return self._switch_terminates(st.switchStatement())
        if cn == 'LoopStmtContext':
            return self._loop_terminates(st.loop())
        return False

    def _if_terminates(self, if_ctx):
        if if_ctx.ELSE() is None:
            return False
        blocks = if_ctx.block()
        if not self._block_terminates(blocks[0]):
            return False
        if if_ctx.ifStatement() is not None:        # else if ...
            return self._if_terminates(if_ctx.ifStatement())
        if len(blocks) > 1:                          # else { ... }
            return self._block_terminates(blocks[1])
        return False

    def _switch_terminates(self, sw_ctx):
        clause_list = sw_ctx.expressionCaseClauseList()
        clauses = clause_list.expressionCaseClause() if clause_list is not None else []
        has_default = False
        for c in clauses:
            if type(c.expressionSwitchCase()).__name__ == 'DefaultClauseContext':
                has_default = True
            stmts = c.statementList().statement()
            if not stmts or not self._stmt_terminates(stmts[-1]):
                return False
            if self._has_break(c.statementList()):
                return False
        return has_default

    def _loop_terminates(self, loop_ctx):
        # un 'for { }' (sin condicion) y sin 'break' es un bucle infinito: terminal
        if type(loop_ctx).__name__ != 'ForBlockContext':
            return False
        return not self._has_break(loop_ctx.block())

    _BREAK_BOUNDARY = {
        'LoopStmtContext', 'SwitchStmtContext',
        'ForBlockContext', 'ForCondContext', 'ForClauseContext',
        'ForClauseNoCondContext', 'SwitchInitExprContext', 'SwitchExprContext',
        'SwitchInitContext', 'SwitchBareContext',
    }

    def _has_break(self, node):
        """¿Hay un 'break' que pertenezca a ESTE nivel? No desciende a loops ni
        switch anidados (alli el break corresponde a la estructura interna)."""
        cn = type(node).__name__
        if cn == 'BreakStmtContext':
            return True
        if cn in self._BREAK_BOUNDARY:
            return False
        if not hasattr(node, 'getChildren'):
            return False
        for ch in node.getChildren():
            if self._has_break(ch):
                return True
        return False

    #  Declaraciones de variables
    def visitVarDeclSingle(self, ctx):
        return self.visit(ctx.singleVarDecl())

    def visitVarDeclGroup(self, ctx):
        for s in ctx.innerVarDecls().singleVarDecl():
            self.visit(s)
        return None

    def visitVarDeclEmpty(self, ctx):
        return None

    def visitVarTypedInit(self, ctx):
        """ identifierList declType '=' expressionList """
        # Si es una global ya pre-declarada (pasada 2a), se reutilizan sus
        # simbolos y su tipo en vez de redeclararlos (evita un falso
        # 'ya fue declarado' y permite referencias adelantadas entre globales).
        pre = getattr(ctx, 'predeclared_syms', None)
        declared = getattr(ctx, 'var_type', None)
        if declared is None:
            declared = self.resolve_type(ctx.declType())
        names = ctx.identifierList().IDENTIFIER()
        exprs = ctx.expressionList().expression()
        if len(exprs) != len(names):
            self.error(f"se declaran {len(names)} variables pero se asignan "
                       f"{len(exprs)} expresiones", ctx.identifierList().IDENTIFIER(0))
        syms = []
        for i, idn in enumerate(names):
            if i < len(exprs):
                etype = self.type_of(exprs[i])
                if not self._assign_ok(declared, exprs[i]):
                    self.error(f"no se puede asignar un valor {etype} a '{idn.getText()}' "
                               f"de tipo {declared}", idn)
            syms.append(pre[i] if pre is not None else self._declare_var(idn, declared, ctx))
        ctx.decl_symbols = syms
        ctx.var_type = declared
        return None

    def visitVarInferred(self, ctx):
        """ identifierList '=' expressionList  (inferencia: solo primitivos) """
        names = ctx.identifierList().IDENTIFIER()
        exprs = ctx.expressionList().expression()
        if len(exprs) != len(names):
            self.error(f"se declaran {len(names)} variables pero se asignan "
                       f"{len(exprs)} expresiones", ctx.identifierList().IDENTIFIER(0))
        syms = []
        for i, idn in enumerate(names):
            etype = self.type_of(exprs[i]) if i < len(exprs) else ERROR
            vtype = etype
            if not is_error(etype) and not etype.is_primitive():
                self.error(f"solo se permite inferencia de tipos primitivos; "
                           f"'{idn.getText()}' infiere un tipo no primitivo {etype}", idn)
                vtype = ERROR
            syms.append(self._declare_var(idn, vtype, ctx))
        ctx.decl_symbols = syms
        return None

    def visitVarTypedNoInit(self, ctx):
        """ singleVarDeclNoExps : identifierList declType """
        pre = getattr(ctx, 'predeclared_syms', None)
        node = ctx.singleVarDeclNoExps()
        declared = getattr(ctx, 'var_type', None)
        if declared is None:
            declared = self.resolve_type(node.declType())
        if pre is not None:
            syms = pre
        else:
            syms = [self._declare_var(idn, declared, ctx)
                    for idn in node.identifierList().IDENTIFIER()]
        ctx.decl_symbols = syms
        ctx.var_type = declared
        return None

    def _declare_var(self, idn, vtype, decl_ctx):
        name = idn.getText()
        if self.table.lookup_current(name) is not None:
            self.error(f"'{name}' ya fue declarado en este ambito", idn)
        sym = Symbol(name, vtype, Symbol.VAR, decl_ctx=decl_ctx, token=idn.symbol)
        self.table.insert(sym)
        idn.decl_symbol = sym
        return sym

    # Declaraciones de tipo locales (dentro de funciones)
    def visitTypeDeclStmt(self, ctx):
        td = ctx.typeDecl()
        cname = type(td).__name__
        singles = []
        if cname == 'TypeDeclSingleContext':
            singles.append(td.singleTypeDecl())
        elif cname == 'TypeDeclGroupContext':
            singles.extend(td.innerTypeDecls().singleTypeDecl())
        for st in singles:
            name = st.IDENTIFIER().getText()
            if self.table.lookup_current(name) is not None:
                self.error(f"'{name}' ya fue declarado en este ambito", st.IDENTIFIER())
                continue
            ty = self.resolve_type(st.declType())
            sym = Symbol(name, ty, Symbol.TYPE, decl_ctx=st, token=st.IDENTIFIER().symbol)
            self.table.insert(sym)
        return None

    def visitVarDeclStmt(self, ctx):
        return self.visit(ctx.variableDecl())

    #  Statements
    def visitBlockStmt(self, ctx):
        self.table.open_scope()
        for st in ctx.block().statementList().statement():
            self.visit(st)
        self.table.close_scope()
        return None

    def visitPrintStmt(self, ctx):
        self._check_print_args(ctx.expressionList(), ctx.PRINT())
        return None

    def visitPrintlnStmt(self, ctx):
        self._check_print_args(ctx.expressionList(), ctx.PRINTLN())
        return None

    def _check_print_args(self, exprlist, kw):
        if exprlist is None:
            return
        for e in exprlist.expression():
            t = self.type_of(e)
            if not is_error(t) and not t.is_primitive():
                self.error(f"no se puede imprimir un valor de tipo {t} "
                           f"(solo tipos simples)", e)

    def visitReturnStmt(self, ctx):
        if not self.return_stack:
            self.error("'return' fuera de una funcion", ctx.RETURN())
            return None
        expected = self.return_stack[-1]
        if ctx.expression() is not None:
            got = self.type_of(ctx.expression())
            if isinstance(expected, PrimitiveType) and expected.name == 'void':
                self.error("una funcion sin tipo de retorno no puede retornar un valor",
                           ctx.RETURN())
            elif not self._assign_ok(expected, ctx.expression()):
                self.error(f"el tipo de retorno no coincide: se esperaba {expected}, "
                           f"se obtuvo {got}", ctx.RETURN())
        else:
            if not (isinstance(expected, PrimitiveType) and expected.name == 'void') \
                    and not is_error(expected):
                self.error(f"la funcion debe retornar un valor de tipo {expected}",
                           ctx.RETURN())
        return None

    def visitBreakStmt(self, ctx):
        if self.loop_depth == 0:
            self.error("'break' fuera de un ciclo o switch", ctx.BREAK())
        return None

    def visitContinueStmt(self, ctx):
        if self.loop_depth == 0:
            self.error("'continue' fuera de un ciclo", ctx.CONTINUE())
        return None

    def visitSimpleStmt(self, ctx):
        return self.visit(ctx.simpleStatement())

    # ---- simpleStatement ----
    def visitAssignStmt(self, ctx):
        return self.visit(ctx.assignmentStatement())

    def visitExprStmt(self, ctx):
        t = self.type_of(ctx.expression())
        if (ctx.INC() is not None or ctx.DEC() is not None):
            if not is_error(t) and not (isinstance(t, PrimitiveType) and t.is_integer()):
                self.error("'++'/'--' requiere un operando entero", ctx.expression())
        return None

    def visitEmptyStmt(self, ctx):
        return None

    def visitShortVarDeclStmt(self, ctx):
        """ expressionList ':=' expressionList  (declara nuevas variables) """
        lhs = ctx.expressionList(0).expression()
        rhs = ctx.expressionList(1).expression()
        if len(lhs) != len(rhs):
            self.error(f"el lado izquierdo tiene {len(lhs)} elementos y el "
                       f"derecho {len(rhs)}", ctx.DEFINE())
        syms = []
        num_new = 0       # variables realmente nuevas declaradas
        num_existing = 0  # nombres que ya existian en este ambito (reasignacion)
        for i, le in enumerate(lhs):
            rtype = self.type_of(rhs[i]) if i < len(rhs) else ERROR
            rconst = self._const(rhs[i]) if i < len(rhs) else False
            idn = self._as_simple_ident(le)
            if idn is None:
                self.error("el lado izquierdo de ':=' debe ser un identificador", le)
                continue
            existing = self.table.lookup_current(idn.getText())
            if existing is not None:
                # Go: si el nombre ya esta declarado en ESTE ambito, ':=' lo
                # reasigna (no lo redeclara), siempre que al menos otra variable
                # del lado izquierdo sea nueva. Se valida la compatibilidad de
                # tipos como en una asignacion normal.
                num_existing += 1
                if not self._assignable_const(existing.type, rtype, rconst):
                    self.error(f"no se puede asignar {rtype} a un destino de "
                               f"tipo {existing.type}", le)
                idn.decl_symbol = existing
                syms.append(existing)
                continue
            num_new += 1
            if not is_error(rtype) and not rtype.is_primitive():
                self.error(f"solo se permite inferencia de tipos primitivos; "
                           f"'{idn.getText()}' infiere {rtype}", idn)
                rtype = ERROR
            syms.append(self._declare_var(idn, rtype, ctx))
        # Go exige al menos una variable nueva en el lado izquierdo de ':='.
        if num_new == 0 and num_existing > 0:
            self.error("no hay variables nuevas en el lado izquierdo de ':='",
                       ctx.DEFINE())
        ctx.decl_symbols = syms
        return None

    def visitPlainAssign(self, ctx):
        """ expressionList '=' expressionList """
        lhs = ctx.expressionList(0).expression()
        rhs = ctx.expressionList(1).expression()
        if len(lhs) != len(rhs):
            self.error(f"el lado izquierdo tiene {len(lhs)} elementos y el "
                       f"derecho {len(rhs)}", ctx.ASSIGN())
        for i, le in enumerate(lhs):
            ltype = self.type_of(le)
            rtype = self.type_of(rhs[i]) if i < len(rhs) else ERROR
            if self._string_index_target(le):
                self.error("no se puede asignar a un indice de string "
                           "(las cadenas son inmutables)", le)
                continue
            if not is_error(ltype) and not self._is_assignable_target(le):
                self.error("el lado izquierdo no es asignable", le)
                continue
            if i < len(rhs) and not self._assign_ok(ltype, rhs[i]):
                self.error(f"no se puede asignar {rtype} a un destino de tipo {ltype}", le)
        return None

    def visitCompoundAssign(self, ctx):
        """ expression op= expression  (ej. +=, -=, ...) """
        ltype = self.type_of(ctx.expression(0))
        rtype = self.type_of(ctx.expression(1))
        op = ctx.op.text[:-1]  # quita el '=' final -> operador base
        if self._string_index_target(ctx.expression(0)):
            self.error("no se puede asignar a un indice de string "
                       "(las cadenas son inmutables)", ctx.expression(0))
        elif not self._is_assignable_target(ctx.expression(0)):
            self.error("el lado izquierdo no es asignable", ctx.expression(0))
        self._check_div_zero(op, ctx.expression(1), ctx.op)
        self._check_binary(op, ltype, rtype, ctx.op, False, self._const(ctx.expression(1)))
        return None

    # ---- if / for / switch ----
    def visitIfStmt(self, ctx):
        return self.visit(ctx.ifStatement())

    def visitIfStatement(self, ctx):
        self.table.open_scope()
        if ctx.simpleStatement() is not None:
            self.visit(ctx.simpleStatement())
        cond = self.type_of(ctx.expression())
        if not is_error(cond) and not (isinstance(cond, PrimitiveType) and cond.name == 'bool'):
            self.error(f"la condicion del 'if' debe ser bool, se obtuvo {cond}",
                       ctx.expression())
        blocks = ctx.block()
        # then-block
        self.table.open_scope()
        for st in blocks[0].statementList().statement():
            self.visit(st)
        self.table.close_scope()
        # else (puede ser 'else if' o 'else { }')
        if ctx.ELSE() is not None:
            if ctx.ifStatement() is not None:
                self.visit(ctx.ifStatement())
            elif len(blocks) > 1:
                self.table.open_scope()
                for st in blocks[1].statementList().statement():
                    self.visit(st)
                self.table.close_scope()
        self.table.close_scope()
        return None

    def visitLoopStmt(self, ctx):
        return self.visit(ctx.loop())

    def visitForBlock(self, ctx):
        self.loop_depth += 1
        self.table.open_scope()
        for st in ctx.block().statementList().statement():
            self.visit(st)
        self.table.close_scope()
        self.loop_depth -= 1
        return None

    def visitForCond(self, ctx):
        self.table.open_scope()
        cond = self.type_of(ctx.expression())
        if not is_error(cond) and not (isinstance(cond, PrimitiveType) and cond.name == 'bool'):
            self.error(f"la condicion del 'for' debe ser bool, se obtuvo {cond}",
                       ctx.expression())
        self.loop_depth += 1
        self.table.open_scope()
        for st in ctx.block().statementList().statement():
            self.visit(st)
        self.table.close_scope()
        self.loop_depth -= 1
        self.table.close_scope()
        return None

    def visitForClause(self, ctx):
        self.table.open_scope()
        self.visit(ctx.simpleStatement(0))                 # init
        cond = self.type_of(ctx.expression())
        if not is_error(cond) and not (isinstance(cond, PrimitiveType) and cond.name == 'bool'):
            self.error(f"la condicion del 'for' debe ser bool, se obtuvo {cond}",
                       ctx.expression())
        self.visit(ctx.simpleStatement(1))                 # post
        self.loop_depth += 1
        self.table.open_scope()
        for st in ctx.block().statementList().statement():
            self.visit(st)
        self.table.close_scope()
        self.loop_depth -= 1
        self.table.close_scope()
        return None

    def visitForClauseNoCond(self, ctx):
        self.table.open_scope()
        self.visit(ctx.simpleStatement(0))
        self.visit(ctx.simpleStatement(1))
        self.loop_depth += 1
        self.table.open_scope()
        for st in ctx.block().statementList().statement():
            self.visit(st)
        self.table.close_scope()
        self.loop_depth -= 1
        self.table.close_scope()
        return None

    def visitSwitchStmt(self, ctx):
        return self.visit(ctx.switchStatement())

    def _check_switch(self, init, tag_expr, clause_list):
        self.table.open_scope()
        if init is not None:
            self.visit(init)
        tag_type = self.type_of(tag_expr) if tag_expr is not None else BOOL
        self.loop_depth += 1  # permite break dentro de switch
        for clause in clause_list.expressionCaseClause():
            case = clause.expressionSwitchCase()
            if type(case).__name__ == 'CaseClauseContext':
                for e in case.expressionList().expression():
                    et = self.type_of(e)
                    if not is_error(et) and not is_error(tag_type) and not self._comparable(tag_type, et):
                        self.error(f"el caso de tipo {et} no es comparable con el "
                                   f"switch de tipo {tag_type}", e)
            self.table.open_scope()
            for st in clause.statementList().statement():
                self.visit(st)
            self.table.close_scope()
        self.loop_depth -= 1
        self.table.close_scope()

    def visitSwitchInitExpr(self, ctx):
        self._check_switch(ctx.simpleStatement(), ctx.expression(), ctx.expressionCaseClauseList())
        return None

    def visitSwitchExpr(self, ctx):
        self._check_switch(None, ctx.expression(), ctx.expressionCaseClauseList())
        return None

    def visitSwitchInit(self, ctx):
        self._check_switch(ctx.simpleStatement(), None, ctx.expressionCaseClauseList())
        return None

    def visitSwitchBare(self, ctx):
        self._check_switch(None, None, ctx.expressionCaseClauseList())
        return None

    #  Expresiones  ->  retornan un types.Type (con cache en ctx.eval_type)
    def type_of(self, ctx):
        if ctx is None:
            return ERROR
        cached = getattr(ctx, 'eval_type', None)
        if cached is not None:
            return cached
        t = self.visit(ctx)
        if t is None:
            t = ERROR
        ctx.eval_type = t
        return t

    def visitUnaryExpr(self, ctx):
        op = ctx.op.text
        t = self.type_of(ctx.expression())
        ctx.is_const = self._const(ctx.expression())
        if is_error(t):
            return ERROR
        if op in ('+', '-'):
            if t.is_numeric():
                return t
            self.error(f"el operador unario '{op}' requiere un valor numerico, "
                       f"se obtuvo {t}", ctx.op)
            return ERROR
        if op == '!':
            if isinstance(t, PrimitiveType) and t.name == 'bool':
                return BOOL
            self.error(f"el operador '!' requiere bool, se obtuvo {t}", ctx.op)
            return ERROR
        if op == '^':
            if isinstance(t, PrimitiveType) and t.is_integer():
                return t
            self.error(f"el operador unario '^' requiere un entero, se obtuvo {t}",
                       ctx.op)
            return ERROR
        return ERROR

    def visitMulExpr(self, ctx):
        return self._binary(ctx)

    def visitAddExpr(self, ctx):
        return self._binary(ctx)

    def visitRelExpr(self, ctx):
        return self._binary(ctx)

    def visitAndExpr(self, ctx):
        return self._binary(ctx)

    def visitOrExpr(self, ctx):
        return self._binary(ctx)

    def _binary(self, ctx):
        lt = self.type_of(ctx.expression(0))
        rt = self.type_of(ctx.expression(1))
        lc = self._const(ctx.expression(0))
        rc = self._const(ctx.expression(1))
        ctx.is_const = lc and rc
        op = ctx.op.text
        self._check_div_zero(op, ctx.expression(1), ctx.op)
        return self._check_binary(op, lt, rt, ctx.op, lc, rc)

    def _check_binary(self, op, lt, rt, optok, lc=False, rc=False):
        if is_error(lt) or is_error(rt):
            return ERROR

        if op in ('&&', '||'):
            if self._is(lt, 'bool') and self._is(rt, 'bool'):
                return BOOL
            self.error(f"el operador '{op}' requiere operandos bool, se obtuvo "
                       f"{lt} y {rt}", optok)
            return ERROR

        if op in _EQ_OPS:
            if lt.equals(rt) and lt.is_primitive():
                return BOOL
            # Solo los tipos primitivos son comparables con == / != en este
            # subconjunto. _num_unify devuelve un tipo para CUALQUIER par igual
            # (incluidos slices/structs/arrays), por lo que hay que exigir que el
            # tipo unificado sea primitivo; de lo contrario un 'slice == slice'
            # pasaba el chequeo y reventaba luego en la generacion de codigo LLVM.
            u = self._num_unify(lt, rt, lc, rc)
            if u is not None and u.is_primitive():
                return BOOL
            if isinstance(lt, SliceType) or isinstance(rt, SliceType):
                self.error(f"los slices no son comparables con '{op}' "
                           f"(tipos {lt} y {rt})", optok)
            else:
                self.error(f"no se pueden comparar con '{op}' los tipos {lt} y {rt}", optok)
            return ERROR

        if op in _ORD_OPS:
            if lt.equals(rt) and (lt.is_numeric() or self._is(lt, 'string')):
                return BOOL
            u = self._num_unify(lt, rt, lc, rc)
            if u is not None and u.is_numeric():
                return BOOL
            self.error(f"no se pueden comparar con '{op}' los tipos {lt} y {rt}", optok)
            return ERROR

        if op == '+':
            if lt.equals(rt) and self._is(lt, 'string'):
                return lt
            u = self._num_unify(lt, rt, lc, rc)
            if u is not None and u.is_numeric():
                return u
            self.error(f"el operador '+' no se puede aplicar a {lt} y {rt}", optok)
            return ERROR

        if op in ('-', '*', '/'):
            u = self._num_unify(lt, rt, lc, rc)
            if u is not None and u.is_numeric():
                return u
            self.error(f"el operador '{op}' no se puede aplicar a {lt} y {rt}", optok)
            return ERROR

        if op == '%':
            u = self._num_unify(lt, rt, lc, rc)
            if u is not None and isinstance(u, PrimitiveType) and u.is_integer():
                return u
            self.error(f"el operador '%' requiere enteros, se obtuvo {lt} y {rt}", optok)
            return ERROR

        if op in _BIT_OPS:
            u = self._num_unify(lt, rt, lc, rc)
            if u is not None and isinstance(u, PrimitiveType) and u.is_integer():
                return u
            self.error(f"el operador '{op}' requiere enteros, se obtuvo {lt} y {rt}", optok)
            return ERROR

        self.error(f"operador desconocido '{op}'", optok)
        return ERROR

    def visitPrimaryExpr(self, ctx):
        t = self.type_of(ctx.primaryExpression())
        ctx.is_const = self._const(ctx.primaryExpression())
        return t

    # ---- primaryExpression ----
    def visitPrimOperand(self, ctx):
        t = self.type_of(ctx.operand())
        ctx.is_const = self._const(ctx.operand())
        return t

    def visitOperandLiteral(self, ctx):
        ctx.is_const = True
        return self.type_of(ctx.literal())

    def visitOperandParen(self, ctx):
        t = self.type_of(ctx.expression())
        ctx.is_const = self._const(ctx.expression())
        return t

    def visitOperandId(self, ctx):
        name = ctx.IDENTIFIER().getText()
        sym = self.table.lookup(name)
        if sym is None:
            if name in ('true', 'false'):
                ctx.bool_const = (name == 'true')
                ctx.is_const = True
                return BOOL
            if name == 'fallthrough':
                self.error("'fallthrough' no esta soportado en Mini-GO",
                           ctx.IDENTIFIER())
                return ERROR
            self.error(f"identificador no declarado '{name}'", ctx.IDENTIFIER())
            return ERROR
        if sym.kind == Symbol.TYPE:
            self.error(f"el tipo '{name}' no puede usarse como valor", ctx.IDENTIFIER())
            return ERROR
        if sym.kind == Symbol.FUNC:
            # un nombre de funcion solo: se permite como referencia para llamada
            ctx.ref_symbol = sym
            return sym.type   # FuncType
        ctx.ref_symbol = sym
        return sym.type

    def visitLitInt(self, ctx):
        return INT

    def visitLitFloat(self, ctx):
        return FLOAT

    def visitLitRune(self, ctx):
        return RUNE

    def visitLitRawString(self, ctx):
        return STRING

    def visitLitString(self, ctx):
        return STRING

    def visitPrimIndex(self, ctx):
        base = self.type_of(ctx.primaryExpression())
        idx = self.type_of(ctx.index().expression())
        if not is_error(idx) and not (isinstance(idx, PrimitiveType) and idx.is_integer()):
            self.error(f"el indice debe ser entero, se obtuvo {idx}",
                       ctx.index().expression())
        if is_error(base):
            return ERROR
        if isinstance(base, ArrayType):
            ctx.elem_type = base.elem
            return base.elem
        if isinstance(base, SliceType):
            ctx.elem_type = base.elem
            return base.elem
        if isinstance(base, PrimitiveType) and base.name == 'string':
            ctx.elem_type = RUNE
            return RUNE
        self.error(f"no se puede indexar un valor de tipo {base}", ctx.primaryExpression())
        return ERROR

    def visitPrimSelector(self, ctx):
        base = self.type_of(ctx.primaryExpression())
        field = ctx.selector().IDENTIFIER().getText()
        if is_error(base):
            return ERROR
        if isinstance(base, StructType):
            ftype = base.field_type(field)
            if ftype is None:
                self.error(f"el campo '{field}' no existe en el struct {base}",
                           ctx.selector().IDENTIFIER())
                return ERROR
            ctx.struct_type = base
            ctx.field_name = field
            ctx.field_index = base.field_index(field)
            return ftype
        self.error(f"no se puede acceder al campo '{field}' en un valor de tipo {base}",
                   ctx.selector().IDENTIFIER())
        return ERROR

    def visitPrimCall(self, ctx):
        callee = ctx.primaryExpression()
        ftype = self.type_of(callee)
        args = []
        if ctx.arguments().expressionList() is not None:
            args = ctx.arguments().expressionList().expression()
        arg_types = [self.type_of(a) for a in args]

        if is_error(ftype):
            return ERROR
        if not isinstance(ftype, FuncType):
            self.error(f"no se puede llamar a un valor de tipo {ftype} (no es un metodo)",
                       callee)
            return ERROR

        # chequeo de cantidad de argumentos
        if len(arg_types) != len(ftype.params):
            self.error(f"el metodo espera {len(ftype.params)} argumento(s) pero se "
                       f"recibieron {len(arg_types)}", ctx.arguments())
        else:
            for i, (at, pt) in enumerate(zip(arg_types, ftype.params)):
                if not self._assign_ok(pt, args[i]):
                    self.error(f"el argumento {i+1} es de tipo {at} pero se esperaba "
                               f"{pt}", args[i])
        ctx.func_type = ftype
        return ftype.ret

    def visitPrimAppend(self, ctx):
        return self.type_of(ctx.appendExpression())

    def visitPrimLen(self, ctx):
        return self.type_of(ctx.lengthExpression())

    def visitPrimCap(self, ctx):
        return self.type_of(ctx.capExpression())

    def visitAppendExpression(self, ctx):
        stype = self.type_of(ctx.expression(0))
        etype = self.type_of(ctx.expression(1))
        if is_error(stype):
            return ERROR
        if not isinstance(stype, SliceType):
            self.error(f"el primer argumento de 'append' debe ser un slice, se "
                       f"obtuvo {stype}", ctx.expression(0))
            return ERROR
        if not self._assign_ok(stype.elem, ctx.expression(1)):
            self.error(f"no se puede agregar un valor {etype} a un slice de {stype.elem}",
                       ctx.expression(1))
        return stype

    def visitLengthExpression(self, ctx):
        t = self.type_of(ctx.expression())
        if is_error(t):
            return INT
        if isinstance(t, (ArrayType, SliceType)) or (isinstance(t, PrimitiveType) and t.name == 'string'):
            return INT
        self.error(f"'len' requiere un arreglo, slice o string, se obtuvo {t}",
                   ctx.expression())
        return INT

    def visitCapExpression(self, ctx):
        t = self.type_of(ctx.expression())
        if is_error(t):
            return INT
        if isinstance(t, (ArrayType, SliceType)):
            return INT
        self.error(f"'cap' requiere un arreglo o slice, se obtuvo {t}", ctx.expression())
        return INT

    #  Helpers semanticos
    def _is(self, t, name):
        return isinstance(t, PrimitiveType) and t.name == name

    def _const(self, ctx):
        """Indica si una expresion es una constante 'sin tipo' (literal)."""
        return bool(getattr(ctx, 'is_const', False))

    def _const_int_value(self, ctx):
        """Evalua una expresion constante ENTERA y devuelve su valor, o None si
        no es plegable a un entero constante. Se usa para detectar division por
        cero en tiempo de compilacion. (No pliega a traves de '/' ni '%' para
        no enmascarar una division por cero anidada, que se reporta por su
        cuenta.)"""
        cn = type(ctx).__name__
        if cn == 'PrimaryExprContext':
            return self._const_int_value(ctx.primaryExpression())
        if cn == 'PrimOperandContext':
            return self._const_int_value(ctx.operand())
        if cn == 'OperandLiteralContext':
            return self._const_int_value(ctx.literal())
        if cn == 'OperandParenContext':
            return self._const_int_value(ctx.expression())
        if cn == 'LitIntContext':
            try:
                return T.parse_int_literal(ctx.getText())
            except Exception:
                return None
        if cn == 'UnaryExprContext':
            v = self._const_int_value(ctx.expression())
            if v is None:
                return None
            op = ctx.op.text
            if op == '-':
                return -v
            if op == '+':
                return v
            if op == '^':
                return ~v
            return None
        if cn in ('MulExprContext', 'AddExprContext'):
            a = self._const_int_value(ctx.expression(0))
            b = self._const_int_value(ctx.expression(1))
            if a is None or b is None:
                return None
            op = ctx.op.text
            if op == '+':
                return a + b
            if op == '-':
                return a - b
            if op == '*':
                return a * b
            return None
        return None

    def _check_div_zero(self, op, divisor_ctx, optok):
        """Reporta la division entre la constante cero, tanto ENTERA como
        FLOTANTE. Para '/' se pliega el divisor como numero (int o float); para
        '%' (que en Go es solo entero) se usa el plegado entero. Antes solo se
        detectaba el caso entero, por lo que '1.0/0.0' se colaba y producia
        'inf' en tiempo de ejecucion en vez de un error de compilacion."""
        if op == '/':
            dv = self._const_num_value(divisor_ctx)
            if dv is not None and dv == 0:
                self.error("division por cero (el divisor es la constante 0)", optok)
        elif op == '%' and self._const_int_value(divisor_ctx) == 0:
            self.error("division por cero (el divisor es la constante 0)", optok)

    def _const_num_value(self, ctx):
        """Como _const_int_value pero admite tambien literales/expresiones FLOAT
        constantes. Devuelve un int o un float, o None si no es plegable. No
        pliega a traves de '/' ni '%' para no enmascarar una division anidada
        entre cero, que se reporta por su cuenta."""
        cn = type(ctx).__name__
        if cn == 'PrimaryExprContext':
            return self._const_num_value(ctx.primaryExpression())
        if cn == 'PrimOperandContext':
            return self._const_num_value(ctx.operand())
        if cn == 'OperandLiteralContext':
            return self._const_num_value(ctx.literal())
        if cn == 'OperandParenContext':
            return self._const_num_value(ctx.expression())
        if cn == 'LitIntContext':
            try:
                return T.parse_int_literal(ctx.getText())
            except Exception:
                return None
        if cn == 'LitFloatContext':
            return T.parse_float_literal(ctx.getText())
        if cn == 'UnaryExprContext':
            v = self._const_num_value(ctx.expression())
            if v is None:
                return None
            op = ctx.op.text
            if op == '-':
                return -v
            if op == '+':
                return v
            if op == '^' and isinstance(v, int):
                return ~v
            return None
        if cn in ('MulExprContext', 'AddExprContext'):
            a = self._const_num_value(ctx.expression(0))
            b = self._const_num_value(ctx.expression(1))
            if a is None or b is None:
                return None
            op = ctx.op.text
            if op == '+':
                return a + b
            if op == '-':
                return a - b
            if op == '*':
                return a * b
            return None
        return None

    def _string_index_target(self, le):
        """¿El destino de asignacion es la indexacion de un string? (inmutable)."""
        if type(le).__name__ != 'PrimaryExprContext':
            return False
        p = le.primaryExpression()
        if type(p).__name__ != 'PrimIndexContext':
            return False
        bt = self.type_of(p.primaryExpression())
        return isinstance(bt, PrimitiveType) and bt.name == 'string'

    def _num_unify(self, lt, rt, lc, rc):
        """
        Unifica dos tipos numericos considerando constantes sin tipo (como en
        GoLang). Devuelve el tipo resultante o None si no son combinables.
        """
        if lt.equals(rt):
            return lt

        def is_int(t):
            return isinstance(t, PrimitiveType) and t.is_integer()

        def is_float(t):
            return isinstance(t, PrimitiveType) and t.name == 'float64'

        # constante entera con un tipo entero -> el tipo entero
        if lc and is_int(lt) and is_int(rt):
            return rt
        if rc and is_int(rt) and is_int(lt):
            return lt
        # constante numerica con float64 -> float64
        if lc and (is_int(lt) or is_float(lt)) and is_float(rt):
            return rt
        if rc and (is_int(rt) or is_float(rt)) and is_float(lt):
            return lt
        # ambas constantes numericas
        if lc and rc:
            if is_float(lt) or is_float(rt):
                return FLOAT
            if is_int(lt) and is_int(rt):
                return INT
        return None

    def _assignable(self, target, value):
        if is_error(target) or is_error(value):
            return True
        return target.equals(value)

    def _assignable_const(self, target, value, vc):
        """Compatibilidad de asignacion permitiendo constantes sin tipo."""
        if is_error(target) or is_error(value):
            return True
        if target.equals(value):
            return True
        if vc and isinstance(target, PrimitiveType) and isinstance(value, PrimitiveType):
            if target.name == 'float64' and (value.is_integer() or value.name == 'float64'):
                return True
            if target.is_integer() and value.is_integer():
                return True
        return False

    def _assign_ok(self, target, expr):
        return self._assignable_const(target, self.type_of(expr), self._const(expr))

    def _comparable(self, a, b):
        if is_error(a) or is_error(b):
            return True
        return a.equals(b) and a.is_primitive()

    def _as_simple_ident(self, expr_ctx):
        """Devuelve el TerminalNode IDENTIFIER si expr es un identificador simple."""
        node = expr_ctx
        if type(node).__name__ != 'PrimaryExprContext':
            return None
        p = node.primaryExpression()
        if type(p).__name__ != 'PrimOperandContext':
            return None
        op = p.operand()
        if type(op).__name__ != 'OperandIdContext':
            return None
        return op.IDENTIFIER()

    def _is_assignable_target(self, expr_ctx):
        """Un destino valido: identificador (variable), indexacion o campo."""
        node = expr_ctx
        if type(node).__name__ != 'PrimaryExprContext':
            return False
        p = node.primaryExpression()
        pname = type(p).__name__
        if pname == 'PrimIndexContext' or pname == 'PrimSelectorContext':
            return True
        if pname == 'PrimOperandContext':
            op = p.operand()
            if type(op).__name__ == 'OperandIdContext':
                name = op.IDENTIFIER().getText()
                sym = self.table.lookup(name)
                return sym is not None and sym.kind in (Symbol.VAR, Symbol.PARAM)
        return False
