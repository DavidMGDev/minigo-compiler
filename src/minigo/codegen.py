"""
Generacion de codigo. Recorre el arbol (visitor de ANTLR) y va emitiendo LLVM
IR con llvmlite. Despues el IR se baja a un objeto x86-64 y se enlaza con el
link.exe de las Build Tools de Visual Studio para sacar el ejecutable.
"""

import os
import glob
import subprocess

from llvmlite import ir
from llvmlite import binding

import sys as _sys
_PG = os.path.join(os.path.dirname(__file__), 'parser_gen')
if _PG not in _sys.path:
    _sys.path.insert(0, _PG)
from MiniGoVisitor import MiniGoVisitor

from . import types as T
from .types import (PrimitiveType, ArrayType, SliceType, StructType, FuncType,
                    is_error)

# Tipos LLVM base
I1 = ir.IntType(1)
I8 = ir.IntType(8)
I32 = ir.IntType(32)
I64 = ir.IntType(64)
F64 = ir.DoubleType()
I8P = I8.as_pointer()
VOIDTY = ir.VoidType()

_ELEM_BYTES = {'int': 8, 'rune': 4, 'float64': 8, 'bool': 1, 'string': 8}


class CodegenError(Exception):
    pass


class LLVMEmitter(MiniGoVisitor):

    def __init__(self):
        binding.initialize_native_target()
        binding.initialize_native_asmprinter()

        # Contexto propio por emisor: los tipos identificados (struct.<nombre>)
        # se registran en el contexto, no en el modulo. Con el contexto global
        # compartido, compilar dos veces un programa con el mismo struct (p.ej.
        # recompilar en el IDE) fallaba con "struct.<X> is already defined".
        self.module = ir.Module(name="minigo", context=ir.Context())
        self.module.triple = binding.get_default_triple()
        self._target = binding.Target.from_default_triple()
        self._tm = self._target.create_target_machine(codemodel='small')
        self.module.data_layout = str(self._tm.target_data)

        self.builder = None
        self.alloca_builder = None
        self.func = None
        self.cur_ret_type = None
        self.is_main = False

        self._str_globals = {}     # texto -> GlobalVariable (arreglo de i8)
        self._struct_types = {}    # nombre -> tipo identificado LLVM
        self._append_helpers = {}  # nombre tipo elem -> Function
        self._anon_struct_n = 0

        self.global_inits = []     # (GlobalVariable, expr_ctx, sym)
        self.break_stack = []
        self.continue_stack = []

        self._declare_externals()
        self.global_init_fn = None

    #  Declaraciones externas (runtime de C)
    def _declare_externals(self):
        m = self.module
        self.printf = ir.Function(m, ir.FunctionType(I32, [I8P], var_arg=True), 'printf')
        self.malloc = ir.Function(m, ir.FunctionType(I8P, [I64]), 'malloc')
        self.realloc = ir.Function(m, ir.FunctionType(I8P, [I8P, I64]), 'realloc')
        self.memcpy = ir.Function(m, ir.FunctionType(I8P, [I8P, I8P, I64]), 'memcpy')
        self.strlen = ir.Function(m, ir.FunctionType(I64, [I8P]), 'strlen')
        self.strcmp = ir.Function(m, ir.FunctionType(I32, [I8P, I8P]), 'strcmp')
        # Runtime adicional: panics (exit), formato de floats (snprintf/strtod)
        # y vaciado del buffer de stdout (fflush) para no perder salida ante un
        # fallo posterior.
        self.exit = ir.Function(m, ir.FunctionType(VOIDTY, [I32]), 'exit')
        self.snprintf = ir.Function(
            m, ir.FunctionType(I32, [I8P, I64, I8P], var_arg=True), 'snprintf')
        self.strtod = ir.Function(
            m, ir.FunctionType(F64, [I8P, I8P.as_pointer()]), 'strtod')
        self.atoi = ir.Function(m, ir.FunctionType(I32, [I8P]), 'atoi')
        self.fflush = ir.Function(m, ir.FunctionType(I32, [I8P]), 'fflush')
        self._printfloat_fn = None

    #  Mapeo de tipos Mini-GO -> LLVM
    def llvm_type(self, t):
        if isinstance(t, PrimitiveType):
            return {'int': I64, 'rune': I32, 'bool': I1,
                    'float64': F64, 'string': I8P, 'void': VOIDTY}[t.name]
        if isinstance(t, ArrayType):
            return ir.ArrayType(self.llvm_type(t.elem), t.size)
        if isinstance(t, SliceType):
            return self.slice_type(t.elem)
        if isinstance(t, StructType):
            return self.struct_type(t)
        if isinstance(t, FuncType):
            ret = self.llvm_type(t.ret)
            params = [self.llvm_type(p) for p in t.params]
            return ir.FunctionType(ret, params).as_pointer()
        return I64  # fallback para tipos error

    def slice_type(self, elem):
        return ir.LiteralStructType([self.llvm_type(elem).as_pointer(), I64, I64])

    def struct_type(self, t):
        key = t.name if t.name else f"@anon{id(t)}"
        if key in self._struct_types:
            return self._struct_types[key]
        ident = self.module.context.get_identified_type("struct." + key)
        self._struct_types[key] = ident
        ident.set_body(*[self.llvm_type(ft) for _, ft in t.fields])
        return ident

    #  Punto de entrada
    def generate(self, root):
        top = root.topDeclarationList()
        func_ctxs = []

        # 1) Predeclarar todas las funciones (para permitir referencias adelantadas)
        for child in top.getChildren():
            if type(child).__name__ == 'FuncDeclContext':
                self._predeclare_func(child)
                func_ctxs.append(child)

        # 2) Crear variables globales (con inicializacion en cero) y registrar inits
        for child in top.getChildren():
            cn = type(child).__name__
            if cn == 'VarDeclSingleContext':
                self._collect_global(child.singleVarDecl())
            elif cn == 'VarDeclGroupContext':
                for s in child.innerVarDecls().singleVarDecl():
                    self._collect_global(s)

        # 3) Construir la funcion de inicializacion de variables globales
        self._build_global_init()

        # 4) Emitir cuerpos de funciones
        for ctx in func_ctxs:
            self._emit_function(ctx)

        # 5) Verificar que exista main
        if self.module.globals.get('main') is None:
            raise CodegenError("no se encontro la funcion 'main'")

    def _predeclare_func(self, ctx):
        sym = ctx.func_symbol
        if sym.name == 'main':
            fnty = ir.FunctionType(I32, [])
        else:
            ret = self.llvm_type(sym.ret_type)
            params = [self.llvm_type(p) for p in sym.param_types]
            fnty = ir.FunctionType(ret, params)
        func = ir.Function(self.module, fnty, name=sym.name)
        sym.llvm = func

    def _collect_global(self, single_ctx):
        cn = type(single_ctx).__name__
        syms = getattr(single_ctx, 'decl_symbols', [])
        exprs = []
        if cn in ('VarTypedInitContext', 'VarInferredContext'):
            exprs = single_ctx.expressionList().expression()
        for i, sym in enumerate(syms):
            llt = self.llvm_type(sym.type)
            g = ir.GlobalVariable(self.module, llt, name="g." + sym.name)
            g.linkage = 'internal'
            g.global_constant = False
            g.initializer = ir.Constant(llt, None)  # zeroinitializer
            sym.llvm = g
            if i < len(exprs):
                self.global_inits.append((g, exprs[i], sym))

    def _build_global_init(self):
        fnty = ir.FunctionType(VOIDTY, [])
        fn = ir.Function(self.module, fnty, name="minigo.global_init")
        block = fn.append_basic_block('entry')
        self.builder = ir.IRBuilder(block)
        self.alloca_builder = ir.IRBuilder(block)
        self.func = fn
        for g, expr in self._ordered_global_inits():
            val = self.visit(expr)
            # El tipo a almacenar es el tipo de valor de la global (g.value_type
            # YA es el tipo apuntado, p. ej. double). Antes se usaba
            # g.value_type.pointee -> None, por lo que no se ensanchaba un literal
            # entero al tipo de la global y 'var f float64 = 3' (global) reventaba
            # con 'cannot store i64 to double*'. Se coacciona al tipo correcto.
            val = self._coerce_store(val, g.value_type, expr)
            self.builder.store(val, g)
        self.builder.ret_void()
        self.global_init_fn = fn
        self.builder = None

    def _ordered_global_inits(self):
        """Ordena las inicializaciones de variables globales por DEPENDENCIAS,
        como Go: una global se inicializa DESPUES de las globales que su
        inicializador referencia (de lo contrario leeria un cero). Las globales
        independientes conservan el orden de declaracion. Ante un ciclo (que Go
        rechaza) se degrada al orden de declaracion para no abortar.
        Devuelve una lista de (GlobalVariable, expr)."""
        inits = self.global_inits  # [(g, expr, sym), ...]
        by_name = {sym.name: (g, expr) for (g, expr, sym) in inits}
        init_names = set(by_name)
        order_index = {sym.name: i for i, (g, expr, sym) in enumerate(inits)}
        deps = {}
        for (g, expr, sym) in inits:
            ids = set()
            self._collect_operand_ids(expr, ids)
            deps[sym.name] = (ids & init_names) - {sym.name}
        state = {}   # ausente=sin visitar, 1=en proceso, 2=listo
        ordered = []

        def dfs(n):
            st = state.get(n, 0)
            if st == 2 or st == 1:   # listo, o ciclo -> no reentrar
                return
            state[n] = 1
            for d in sorted(deps[n], key=lambda x: order_index[x]):
                dfs(d)
            state[n] = 2
            ordered.append(by_name[n])

        for (g, expr, sym) in inits:   # el orden de declaracion desempata
            dfs(sym.name)
        return ordered

    def _collect_operand_ids(self, ctx, out):
        """Recoge los nombres usados como OPERANDO (referencias a variables)
        dentro de una expresion, ignorando los nombres de campo de los selectores
        (p. ej. en 'p.x' recoge 'p' pero no 'x'). Sirve para detectar las
        dependencias entre inicializadores de globales."""
        if type(ctx).__name__ == 'OperandIdContext':
            out.add(ctx.IDENTIFIER().getText())
        n = ctx.getChildCount() if hasattr(ctx, 'getChildCount') else 0
        for i in range(n):
            ch = ctx.getChild(i)
            if hasattr(ch, 'getChildCount'):
                self._collect_operand_ids(ch, out)

    #  Emision de una funcion
    def _emit_function(self, ctx):
        sym = ctx.func_symbol
        func = sym.llvm
        self.func = func
        self.cur_ret_type = sym.ret_type
        self.is_main = (sym.name == 'main')

        entry = func.append_basic_block('entry')
        body = func.append_basic_block('body')
        self.alloca_builder = ir.IRBuilder(entry)
        self.builder = ir.IRBuilder(body)

        # Parametros: alloca + store del argumento entrante
        for i, psym in enumerate(ctx.param_symbols):
            llt = self.llvm_type(psym.type)
            a = self.alloca_builder.alloca(llt, name=psym.name)
            self.builder.store(func.args[i], a)
            psym.llvm = a

        # main inicia llamando a la inicializacion de globales
        if self.is_main and self.global_init_fn is not None:
            self.builder.call(self.global_init_fn, [])

        for st in ctx.block().statementList().statement():
            self.visit(st)

        # Terminador por defecto si el flujo cae al final
        if not self.builder.block.is_terminated:
            self._default_return()

        self.alloca_builder.branch(body)

    def _default_return(self):
        if self.is_main:
            self.builder.ret(ir.Constant(I32, 0))
        elif isinstance(self.cur_ret_type, PrimitiveType) and self.cur_ret_type.name == 'void':
            self.builder.ret_void()
        else:
            llt = self.llvm_type(self.cur_ret_type)
            self.builder.ret(ir.Constant(llt, None))

    # alloca en el bloque de entrada (evita crecer la pila en ciclos)
    def _entry_alloca(self, llt, name=''):
        return self.alloca_builder.alloca(llt, name=name)

    #  Metodos visitor (estructura ANTLR4: visitXxx)
    # ---- Declaraciones locales ----
    def visitVarDeclStmt(self, ctx):
        return self.visit(ctx.variableDecl())

    def visitVarDeclSingle(self, ctx):
        return self.visit(ctx.singleVarDecl())

    def visitVarDeclGroup(self, ctx):
        for s in ctx.innerVarDecls().singleVarDecl():
            self.visit(s)

    def visitVarDeclEmpty(self, ctx):
        pass

    def visitVarTypedInit(self, ctx):
        syms = ctx.decl_symbols
        exprs = ctx.expressionList().expression()
        for i, sym in enumerate(syms):
            llt = self.llvm_type(sym.type)
            a = self._entry_alloca(llt, name=sym.name)
            sym.llvm = a
            if i < len(exprs):
                val = self._coerce_store(self.visit(exprs[i]), llt, exprs[i])
                self.builder.store(val, a)
            else:
                self.builder.store(ir.Constant(llt, None), a)

    def visitVarInferred(self, ctx):
        syms = ctx.decl_symbols
        exprs = ctx.expressionList().expression()
        for i, sym in enumerate(syms):
            llt = self.llvm_type(sym.type)
            a = self._entry_alloca(llt, name=sym.name)
            sym.llvm = a
            if i < len(exprs):
                val = self._coerce_store(self.visit(exprs[i]), llt, exprs[i])
                self.builder.store(val, a)

    def visitVarTypedNoInit(self, ctx):
        node = ctx.singleVarDeclNoExps()
        for sym in ctx.decl_symbols:
            llt = self.llvm_type(sym.type)
            a = self._entry_alloca(llt, name=sym.name)
            sym.llvm = a
            self.builder.store(ir.Constant(llt, None), a)  # zero-init

    def visitTypeDeclStmt(self, ctx):
        pass  # los tipos no generan codigo

    # ---- Statements simples ----
    def visitSimpleStmt(self, ctx):
        return self.visit(ctx.simpleStatement())

    def visitEmptyStmt(self, ctx):
        pass

    def visitAssignStmt(self, ctx):
        return self.visit(ctx.assignmentStatement())

    def visitShortVarDeclStmt(self, ctx):
        syms = ctx.decl_symbols
        rhs = ctx.expressionList(1).expression()
        for i, sym in enumerate(syms):
            llt = self.llvm_type(sym.type)
            # Con ':=' un nombre ya existente en el ambito se reasigna: reutiliza
            # su almacenamiento en vez de crear un alloca nuevo (que lo ocultaria).
            a = getattr(sym, 'llvm', None)
            if a is None:
                a = self._entry_alloca(llt, name=sym.name)
                sym.llvm = a
            if i < len(rhs):
                val = self._coerce_store(self.visit(rhs[i]), llt, rhs[i])
                self.builder.store(val, a)

    def visitExprStmt(self, ctx):
        if ctx.INC() is not None or ctx.DEC() is not None:
            ptr = self.lvalue(ctx.expression())
            cur = self.builder.load(ptr)
            one = ir.Constant(cur.type, 1)
            res = self.builder.add(cur, one) if ctx.INC() is not None else self.builder.sub(cur, one)
            self.builder.store(res, ptr)
        else:
            self.visit(ctx.expression())  # solo efectos secundarios (llamadas)

    def visitPlainAssign(self, ctx):
        lhs = ctx.expressionList(0).expression()
        rhs = ctx.expressionList(1).expression()
        # Evaluar primero todos los RHS (semantica de asignacion multiple)
        vals = [self.visit(rhs[i]) for i in range(len(rhs))]
        for i, le in enumerate(lhs):
            if i < len(vals):
                ptr = self.lvalue(le)
                val = self._coerce_store(vals[i], ptr.type.pointee, rhs[i])
                self.builder.store(val, ptr)

    def visitCompoundAssign(self, ctx):
        op = ctx.op.text[:-1]
        ptr = self.lvalue(ctx.expression(0))
        cur = self.builder.load(ptr)
        rhs = self.visit(ctx.expression(1))
        oty = ctx.expression(0).eval_type
        res = self._binop(op, cur, rhs, oty)
        res = self._coerce_store(res, ptr.type.pointee, ctx.expression(1))
        self.builder.store(res, ptr)

    # ---- print / println ----
    def visitPrintStmt(self, ctx):
        self._emit_print(ctx.expressionList(), newline=False, sep="")

    def visitPrintlnStmt(self, ctx):
        self._emit_print(ctx.expressionList(), newline=True, sep=" ")

    def _emit_print(self, exprlist, newline, sep):
        exprs = exprlist.expression() if exprlist is not None else []
        for i, e in enumerate(exprs):
            if i > 0 and sep:
                self._printf(sep)
            val = self.visit(e)
            self._print_value(val, e.eval_type)
        if newline:
            self._printf("\n")
        # Vaciar stdout para que la salida quede a salvo aunque el programa
        # falle mas adelante (p.ej. desbordamiento de pila por recursion).
        self.builder.call(self.fflush, [ir.Constant(I8P, None)])

    def _print_value(self, val, ty):
        if isinstance(ty, PrimitiveType):
            if ty.name == 'int':
                self._printf("%lld", val)
            elif ty.name == 'rune':
                self._printf("%d", val)
            elif ty.name == 'float64':
                self.builder.call(self._get_printfloat_fn(), [val])
            elif ty.name == 'string':
                self._printf("%s", val)
            elif ty.name == 'bool':
                tptr = self._cstr("true")
                fptr = self._cstr("false")
                sel = self.builder.select(val, tptr, fptr)
                self._printf("%s", sel)

    # ---- return ----
    def visitReturnStmt(self, ctx):
        if self.is_main:
            self.builder.ret(ir.Constant(I32, 0))
            return
        if ctx.expression() is not None:
            val = self.visit(ctx.expression())
            llt = self.llvm_type(self.cur_ret_type)
            val = self._coerce_store(val, llt, ctx.expression())
            self.builder.ret(val)
        else:
            self.builder.ret_void()

    def visitBreakStmt(self, ctx):
        if self.break_stack:
            self.builder.branch(self.break_stack[-1])

    def visitContinueStmt(self, ctx):
        if self.continue_stack:
            self.builder.branch(self.continue_stack[-1])

    def visitBlockStmt(self, ctx):
        for st in ctx.block().statementList().statement():
            self.visit(st)

    # ---- if ----
    def visitIfStmt(self, ctx):
        return self.visit(ctx.ifStatement())

    def visitIfStatement(self, ctx):
        if ctx.simpleStatement() is not None:
            self.visit(ctx.simpleStatement())
        cond = self.visit(ctx.expression())
        blocks = ctx.block()
        then_blk = self.func.append_basic_block('if.then')
        end_blk = self.func.append_basic_block('if.end')
        has_else = ctx.ELSE() is not None
        else_blk = self.func.append_basic_block('if.else') if has_else else end_blk

        self.builder.cbranch(cond, then_blk, else_blk)

        # then
        self.builder.position_at_end(then_blk)
        for st in blocks[0].statementList().statement():
            self.visit(st)
        if not self.builder.block.is_terminated:
            self.builder.branch(end_blk)

        # else
        if has_else:
            self.builder.position_at_end(else_blk)
            if ctx.ifStatement() is not None:
                self.visit(ctx.ifStatement())
            elif len(blocks) > 1:
                for st in blocks[1].statementList().statement():
                    self.visit(st)
            if not self.builder.block.is_terminated:
                self.builder.branch(end_blk)

        self.builder.position_at_end(end_blk)

    # ---- for ----
    def visitLoopStmt(self, ctx):
        return self.visit(ctx.loop())

    def visitForBlock(self, ctx):
        body = self.func.append_basic_block('for.body')
        end = self.func.append_basic_block('for.end')
        self.builder.branch(body)
        self.builder.position_at_end(body)
        self.break_stack.append(end)
        self.continue_stack.append(body)
        for st in ctx.block().statementList().statement():
            self.visit(st)
        self.break_stack.pop()
        self.continue_stack.pop()
        if not self.builder.block.is_terminated:
            self.builder.branch(body)
        self.builder.position_at_end(end)

    def visitForCond(self, ctx):
        cond_blk = self.func.append_basic_block('for.cond')
        body = self.func.append_basic_block('for.body')
        end = self.func.append_basic_block('for.end')
        self.builder.branch(cond_blk)
        self.builder.position_at_end(cond_blk)
        cond = self.visit(ctx.expression())
        self.builder.cbranch(cond, body, end)
        self.builder.position_at_end(body)
        self.break_stack.append(end)
        self.continue_stack.append(cond_blk)
        for st in ctx.block().statementList().statement():
            self.visit(st)
        self.break_stack.pop()
        self.continue_stack.pop()
        if not self.builder.block.is_terminated:
            self.builder.branch(cond_blk)
        self.builder.position_at_end(end)

    def visitForClause(self, ctx):
        self.visit(ctx.simpleStatement(0))  # init
        cond_blk = self.func.append_basic_block('for.cond')
        body = self.func.append_basic_block('for.body')
        post = self.func.append_basic_block('for.post')
        end = self.func.append_basic_block('for.end')
        self.builder.branch(cond_blk)
        self.builder.position_at_end(cond_blk)
        cond = self.visit(ctx.expression())
        self.builder.cbranch(cond, body, end)
        self.builder.position_at_end(body)
        self.break_stack.append(end)
        self.continue_stack.append(post)
        for st in ctx.block().statementList().statement():
            self.visit(st)
        self.break_stack.pop()
        self.continue_stack.pop()
        if not self.builder.block.is_terminated:
            self.builder.branch(post)
        self.builder.position_at_end(post)
        self.visit(ctx.simpleStatement(1))  # post
        if not self.builder.block.is_terminated:
            self.builder.branch(cond_blk)
        self.builder.position_at_end(end)

    def visitForClauseNoCond(self, ctx):
        self.visit(ctx.simpleStatement(0))
        body = self.func.append_basic_block('for.body')
        post = self.func.append_basic_block('for.post')
        end = self.func.append_basic_block('for.end')
        self.builder.branch(body)
        self.builder.position_at_end(body)
        self.break_stack.append(end)
        self.continue_stack.append(post)
        for st in ctx.block().statementList().statement():
            self.visit(st)
        self.break_stack.pop()
        self.continue_stack.pop()
        if not self.builder.block.is_terminated:
            self.builder.branch(post)
        self.builder.position_at_end(post)
        self.visit(ctx.simpleStatement(1))
        if not self.builder.block.is_terminated:
            self.builder.branch(body)
        self.builder.position_at_end(end)

    # ---- switch ----
    def visitSwitchStmt(self, ctx):
        return self.visit(ctx.switchStatement())

    def visitSwitchInitExpr(self, ctx):
        self.visit(ctx.simpleStatement())
        self._emit_switch(ctx.expression(), ctx.expressionCaseClauseList())

    def visitSwitchExpr(self, ctx):
        self._emit_switch(ctx.expression(), ctx.expressionCaseClauseList())

    def visitSwitchInit(self, ctx):
        self.visit(ctx.simpleStatement())
        self._emit_switch(None, ctx.expressionCaseClauseList())

    def visitSwitchBare(self, ctx):
        self._emit_switch(None, ctx.expressionCaseClauseList())

    def _emit_switch(self, tag_expr, clause_list):
        end = self.func.append_basic_block('switch.end')
        self.break_stack.append(end)

        tag_val = self.visit(tag_expr) if tag_expr is not None else None
        tag_ty = tag_expr.eval_type if tag_expr is not None else T.BOOL

        clauses = clause_list.expressionCaseClause()
        # Preparar bloques de cuerpo
        body_blocks = [self.func.append_basic_block(f'case.body{i}') for i in range(len(clauses))]
        default_idx = None

        # Cadena de pruebas de condiciones
        for i, clause in enumerate(clauses):
            case = clause.expressionSwitchCase()
            if type(case).__name__ == 'DefaultClauseContext':
                default_idx = i
                continue
            for e in case.expressionList().expression():
                test_blk = self.func.append_basic_block(f'case.test{i}')
                ev = self.visit(e)
                if tag_val is not None:
                    cmp = self._binop('==', tag_val, ev, tag_ty)
                else:
                    cmp = ev  # switch sin tag: cada case es una condicion bool
                self.builder.cbranch(cmp, body_blocks[i], test_blk)
                self.builder.position_at_end(test_blk)
        # Si ninguna coincide: ir al default o al final
        if default_idx is not None:
            self.builder.branch(body_blocks[default_idx])
        else:
            self.builder.branch(end)

        # Emitir cuerpos (sin fallthrough: cada uno salta al final)
        for i, clause in enumerate(clauses):
            self.builder.position_at_end(body_blocks[i])
            for st in clause.statementList().statement():
                self.visit(st)
            if not self.builder.block.is_terminated:
                self.builder.branch(end)

        self.break_stack.pop()
        self.builder.position_at_end(end)

    #  Expresiones (rvalue)
    def visitPrimaryExpr(self, ctx):
        return self.visit(ctx.primaryExpression())

    def visitUnaryExpr(self, ctx):
        op = ctx.op.text
        v = self.visit(ctx.expression())
        ty = ctx.expression().eval_type
        if op == '+':
            return v
        if op == '-':
            if isinstance(ty, PrimitiveType) and ty.name == 'float64':
                return self.builder.fsub(ir.Constant(F64, 0.0), v)
            return self.builder.neg(v)
        if op == '!':
            return self.builder.xor(v, ir.Constant(I1, 1))
        if op == '^':
            return self.builder.not_(v)
        raise CodegenError(f"operador unario no soportado '{op}'")

    def visitMulExpr(self, ctx): return self._bin(ctx)
    def visitAddExpr(self, ctx): return self._bin(ctx)
    def visitRelExpr(self, ctx): return self._bin(ctx)

    def visitAndExpr(self, ctx):
        return self._short_circuit(ctx, is_and=True)

    def visitOrExpr(self, ctx):
        return self._short_circuit(ctx, is_and=False)

    def _short_circuit(self, ctx, is_and):
        lhs = self.visit(ctx.expression(0))
        start = self.builder.block
        rhs_blk = self.func.append_basic_block('sc.rhs')
        cont = self.func.append_basic_block('sc.cont')
        if is_and:
            self.builder.cbranch(lhs, rhs_blk, cont)
        else:
            self.builder.cbranch(lhs, cont, rhs_blk)
        self.builder.position_at_end(rhs_blk)
        rhs = self.visit(ctx.expression(1))
        rhs_end = self.builder.block
        self.builder.branch(cont)
        self.builder.position_at_end(cont)
        phi = self.builder.phi(I1)
        phi.add_incoming(ir.Constant(I1, 0 if is_and else 1), start)
        phi.add_incoming(rhs, rhs_end)
        return phi

    def _bin(self, ctx):
        l = self.visit(ctx.expression(0))
        r = self.visit(ctx.expression(1))
        oty = ctx.expression(0).eval_type
        res = self._binop(ctx.op.text, l, r, oty)
        # ajustar el resultado al tipo esperado (constantes sin tipo)
        rty = getattr(ctx, 'eval_type', None)
        if rty is not None and not is_error(rty):
            target = self.llvm_type(rty)
            if isinstance(target, ir.IntType) or target == F64:
                res = self._coerce_store(res, target)
        return res

    def _binop(self, op, l, r, oty):
        is_string = isinstance(oty, PrimitiveType) and oty.name == 'string'
        b = self.builder

        # coercion numerica de operandos (no aplica a string ni a logicos)
        if not is_string and op not in ('&&', '||'):
            l_num = isinstance(l.type, ir.IntType) or l.type == F64
            r_num = isinstance(r.type, ir.IntType) or r.type == F64
            if l_num and r_num:
                l, r = self._arith_coerce(l, r)
        is_float = (l.type == F64)

        if op in ('==', '!=', '<', '<=', '>', '>='):
            if is_float:
                return b.fcmp_ordered(op, l, r)
            if is_string:
                cmp = b.call(self.strcmp, [l, r])
                zero = ir.Constant(I32, 0)
                return b.icmp_signed(op, cmp, zero)
            return b.icmp_signed(op, l, r)

        if op == '+':
            if is_float:
                return b.fadd(l, r)
            if is_string:
                return self._str_concat(l, r)
            return b.add(l, r)
        if op == '-':
            return b.fsub(l, r) if is_float else b.sub(l, r)
        if op == '*':
            return b.fmul(l, r) if is_float else b.mul(l, r)
        if op == '/':
            if is_float:
                return b.fdiv(l, r)
            self._divzero_check(r)
            return b.sdiv(l, r)
        if op == '%':
            self._divzero_check(r)
            return b.srem(l, r)
        if op == '<<':
            return b.shl(l, r)
        if op == '>>':
            return b.ashr(l, r)
        if op == '&':
            return b.and_(l, r)
        if op == '|':
            return b.or_(l, r)
        if op == '^':
            return b.xor(l, r)
        if op == '&^':
            return b.and_(l, b.not_(r))
        if op == '&&':
            return b.and_(l, r)
        if op == '||':
            return b.or_(l, r)
        raise CodegenError(f"operador binario no soportado '{op}'")

    # ---- primary ----
    def visitPrimOperand(self, ctx):
        return self.visit(ctx.operand())

    def visitOperandLiteral(self, ctx):
        return self.visit(ctx.literal())

    def visitOperandParen(self, ctx):
        return self.visit(ctx.expression())

    def visitOperandId(self, ctx):
        if getattr(ctx, 'bool_const', None) is not None:
            return ir.Constant(I1, 1 if ctx.bool_const else 0)
        sym = ctx.ref_symbol
        return self.builder.load(sym.llvm, name=sym.name + "_v")

    def visitLitInt(self, ctx):
        return ir.Constant(I64, T.parse_int_literal(ctx.getText()))

    def visitLitFloat(self, ctx):
        text = ctx.getText().replace('_', '')
        # Flotante hexadecimal (0x1p4) -> float.fromhex; decimal -> float()
        value = float.fromhex(text) if text[:2].lower() == '0x' else float(text)
        return ir.Constant(F64, value)

    def visitLitRune(self, ctx):
        return ir.Constant(I32, self._rune_value(ctx.getText()))

    def visitLitRawString(self, ctx):
        text = ctx.getText()[1:-1]  # quita los backticks
        return self._cstr(text)

    def visitLitString(self, ctx):
        return self._cstr(self._unescape(ctx.getText()[1:-1]))

    def visitPrimCall(self, ctx):
        callee = ctx.primaryExpression()
        sym = self._callee_symbol(callee)
        func = sym.llvm
        args = []
        if ctx.arguments().expressionList() is not None:
            arg_exprs = ctx.arguments().expressionList().expression()
            for i, ae in enumerate(arg_exprs):
                v = self.visit(ae)
                target = func.function_type.args[i] if i < len(func.function_type.args) else v.type
                v = self._coerce_store(v, target, ae)
                args.append(v)
        call = self.builder.call(func, args)
        return call

    def visitPrimIndex(self, ctx):
        ptr = self._index_addr(ctx)
        return self.builder.load(ptr)

    def visitPrimSelector(self, ctx):
        ptr = self._selector_addr(ctx)
        return self.builder.load(ptr)

    def visitPrimLen(self, ctx):
        return self.visit(ctx.lengthExpression())

    def visitPrimCap(self, ctx):
        return self.visit(ctx.capExpression())

    def visitPrimAppend(self, ctx):
        return self.visit(ctx.appendExpression())

    def visitLengthExpression(self, ctx):
        e = ctx.expression()
        ty = e.eval_type
        if isinstance(ty, ArrayType):
            return ir.Constant(I64, ty.size)
        if isinstance(ty, SliceType):
            sval = self.visit(e)
            return self.builder.extract_value(sval, 1)
        if isinstance(ty, PrimitiveType) and ty.name == 'string':
            return self.builder.call(self.strlen, [self.visit(e)])
        return ir.Constant(I64, 0)

    def visitCapExpression(self, ctx):
        e = ctx.expression()
        ty = e.eval_type
        if isinstance(ty, ArrayType):
            return ir.Constant(I64, ty.size)
        if isinstance(ty, SliceType):
            sval = self.visit(e)
            return self.builder.extract_value(sval, 2)
        return ir.Constant(I64, 0)

    def visitAppendExpression(self, ctx):
        slice_val = self.visit(ctx.expression(0))
        elem_val = self.visit(ctx.expression(1))
        elem_ty = ctx.expression(0).eval_type.elem
        elem_val = self._coerce_store(elem_val, self.llvm_type(elem_ty), ctx.expression(1))
        helper = self._get_append_helper(elem_ty)
        return self.builder.call(helper, [slice_val, elem_val])

    #  Lvalues (direcciones para asignacion)
    def lvalue(self, expr_ctx):
        # expr_ctx es un PrimaryExprContext
        p = expr_ctx.primaryExpression()
        return self._lvalue_primary(p)

    def _lvalue_primary(self, p):
        cn = type(p).__name__
        if cn == 'PrimOperandContext':
            op = p.operand()
            if type(op).__name__ == 'OperandIdContext':
                return op.ref_symbol.llvm
            if type(op).__name__ == 'OperandParenContext':
                return self.lvalue(op.expression())
        if cn == 'PrimIndexContext':
            return self._index_addr(p)
        if cn == 'PrimSelectorContext':
            return self._selector_addr(p)
        raise CodegenError(f"lvalue no soportado: {cn}")

    def _index_addr(self, ctx):
        base = ctx.primaryExpression()
        base_ty = base.eval_type
        idx = self.visit(ctx.index().expression())
        if isinstance(base_ty, ArrayType):
            base_ptr = self._lvalue_primary(base)
            idx = self._bounds_check(idx, ir.Constant(I64, base_ty.size))
            return self.builder.gep(base_ptr, [ir.Constant(I32, 0), idx], inbounds=True)
        if isinstance(base_ty, SliceType):
            base_ptr = self._lvalue_primary(base)
            len_field = self.builder.gep(base_ptr, [ir.Constant(I32, 0), ir.Constant(I32, 1)])
            length = self.builder.load(len_field)
            idx = self._bounds_check(idx, length)
            data_ptr_field = self.builder.gep(base_ptr, [ir.Constant(I32, 0), ir.Constant(I32, 0)])
            data_ptr = self.builder.load(data_ptr_field)
            return self.builder.gep(data_ptr, [idx], inbounds=True)
        if isinstance(base_ty, PrimitiveType) and base_ty.name == 'string':
            sval = self.visit(base)
            length = self.builder.call(self.strlen, [sval])
            idx = self._bounds_check(idx, length)
            return self.builder.gep(sval, [idx], inbounds=True)
        raise CodegenError("indexacion no soportada")

    def _selector_addr(self, ctx):
        base = ctx.primaryExpression()
        base_ptr = self._lvalue_primary(base)
        fidx = ctx.field_index
        return self.builder.gep(base_ptr, [ir.Constant(I32, 0), ir.Constant(I32, fidx)], inbounds=True)

    #  Helpers de slices (append con realloc)
    def _get_append_helper(self, elem_ty):
        key = str(elem_ty)
        if key in self._append_helpers:
            return self._append_helpers[key]
        ll_elem = self.llvm_type(elem_ty)
        slice_ty = self.slice_type(elem_ty)
        elem_size = _ELEM_BYTES.get(getattr(elem_ty, 'name', ''), 8)

        fnty = ir.FunctionType(slice_ty, [slice_ty, ll_elem])
        fn = ir.Function(self.module, fnty, name=f"minigo.append.{key.replace('[','').replace(']','sl').replace(' ','')}")
        saved = (self.builder, self.func)

        entry = fn.append_basic_block('entry')
        grow = fn.append_basic_block('grow')
        store_blk = fn.append_basic_block('store')
        b = ir.IRBuilder(entry)

        sval = fn.args[0]
        elem = fn.args[1]
        ptr = b.extract_value(sval, 0)
        length = b.extract_value(sval, 1)
        cap = b.extract_value(sval, 2)
        room = b.icmp_signed('<', length, cap)
        b.cbranch(room, store_blk, grow)

        # grow: nueva capacidad = (cap==0)?1:cap*2 ; realloc
        bg = ir.IRBuilder(grow)
        is_zero = bg.icmp_signed('==', cap, ir.Constant(I64, 0))
        doubled = bg.mul(cap, ir.Constant(I64, 2))
        newcap = bg.select(is_zero, ir.Constant(I64, 1), doubled)
        raw_old = bg.bitcast(ptr, I8P)
        nbytes = bg.mul(newcap, ir.Constant(I64, elem_size))
        raw_new = bg.call(self.realloc, [raw_old, nbytes])
        newptr = bg.bitcast(raw_new, ll_elem.as_pointer())
        bg.branch(store_blk)

        # store: phi de ptr y cap, escribe elemento, arma slice resultante
        bs = ir.IRBuilder(store_blk)
        pptr = bs.phi(ll_elem.as_pointer())
        pptr.add_incoming(ptr, entry)
        pptr.add_incoming(newptr, grow)
        pcap = bs.phi(I64)
        pcap.add_incoming(cap, entry)
        pcap.add_incoming(newcap, grow)
        elem_addr = bs.gep(pptr, [length], inbounds=True)
        bs.store(elem, elem_addr)
        newlen = bs.add(length, ir.Constant(I64, 1))
        res = ir.Constant(slice_ty, None)
        res = bs.insert_value(res, pptr, 0)
        res = bs.insert_value(res, newlen, 1)
        res = bs.insert_value(res, pcap, 2)
        bs.ret(res)

        self.builder, self.func = saved
        self._append_helpers[key] = fn
        return fn

    #  Cadenas
    def _cstr(self, text):
        if text in self._str_globals:
            g = self._str_globals[text]
        else:
            data = bytearray(text.encode('utf-8')) + b'\x00'
            aty = ir.ArrayType(I8, len(data))
            g = ir.GlobalVariable(self.module, aty, name=f".str.{len(self._str_globals)}")
            g.linkage = 'internal'
            g.global_constant = True
            g.initializer = ir.Constant(aty, data)
            self._str_globals[text] = g
        return self.builder.gep(g, [ir.Constant(I32, 0), ir.Constant(I32, 0)], inbounds=True)

    def _str_concat(self, a, b):
        la = self.builder.call(self.strlen, [a])
        lb = self.builder.call(self.strlen, [b])
        total = self.builder.add(self.builder.add(la, lb), ir.Constant(I64, 1))
        buf = self.builder.call(self.malloc, [total])
        self.builder.call(self.memcpy, [buf, a, la])
        buf_a = self.builder.gep(buf, [la], inbounds=True)
        lb1 = self.builder.add(lb, ir.Constant(I64, 1))
        self.builder.call(self.memcpy, [buf_a, b, lb1])
        return buf

    def _printf(self, fmt, *args):
        fmt_ptr = self._cstr(fmt)
        self.builder.call(self.printf, [fmt_ptr] + list(args))

    #  Runtime: panics y comprobaciones de seguridad
    def _emit_panic(self, fmt, *args):
        """Emite (en el bloque actual) el mensaje de panic, vacia stdout y
        termina el proceso con codigo 2. Cierra el bloque con 'unreachable'."""
        self._printf(fmt, *args)
        self.builder.call(self.fflush, [ir.Constant(I8P, None)])
        self.builder.call(self.exit, [ir.Constant(I32, 2)])
        self.builder.unreachable()

    def _divzero_check(self, divisor):
        """Aborta con panic si 'divisor' (entero) es 0, como hace Go en runtime."""
        ok = self.builder.icmp_signed('!=', divisor, ir.Constant(divisor.type, 0))
        fail = self.func.append_basic_block('divzero')
        cont = self.func.append_basic_block('div.ok')
        self.builder.cbranch(ok, cont, fail)
        self.builder.position_at_end(fail)
        self._emit_panic("panic: runtime error: integer divide by zero\n")
        self.builder.position_at_end(cont)

    def _bounds_check(self, idx, length):
        """Aborta con panic si idx esta fuera de [0, length). Devuelve idx (i64)."""
        idx = self._coerce_store(idx, I64)
        lo = self.builder.icmp_signed('>=', idx, ir.Constant(I64, 0))
        hi = self.builder.icmp_signed('<', idx, length)
        ok = self.builder.and_(lo, hi)
        fail = self.func.append_basic_block('oob')
        cont = self.func.append_basic_block('idx.ok')
        self.builder.cbranch(ok, cont, fail)
        self.builder.position_at_end(fail)
        self._emit_panic(
            "panic: runtime error: index out of range [%lld] with length %lld\n",
            idx, length)
        self.builder.position_at_end(cont)
        return idx

    #  Impresion de float64 con la representacion mas corta que round-trip
    #  (equivalente a la de Go: 2.5 -> "2.5", pi -> "3.141592653589793").
    def _get_printfloat_fn(self):
        if self._printfloat_fn is not None:
            return self._printfloat_fn
        fnty = ir.FunctionType(VOIDTY, [F64])
        fn = ir.Function(self.module, fnty, name='minigo.printfloat')
        x = fn.args[0]
        saved = (self.builder, self.func, self.alloca_builder)
        self.func = fn

        # Imprime un float64 con el mismo formato "mas corto" que Go (strconv
        # 'g' con precision -1): se buscan los digitos significativos minimos que
        # reproducen el valor (round-trip con "%.*g") y luego se decide la
        # NOTACION con la regla de Go -- forma exponencial solo si el exponente
        # decimal es < -4 o >= 21; en caso contrario, forma decimal. El "%g" de C
        # cambia a exponencial cuando exp >= precision, lo que hacia que valores
        # redondos como 100.0 se imprimieran "1e+02" en vez de "100".
        entry = fn.append_basic_block('entry')
        loop = fn.append_basic_block('loop')
        inc = fn.append_basic_block('inc')
        scan = fn.append_basic_block('scan')
        scan_chk_e = fn.append_basic_block('scan.chk_e')
        scan_next = fn.append_basic_block('scan.next')
        found_e = fn.append_basic_block('found_e')
        to_fixed = fn.append_basic_block('to_fixed')
        print_g = fn.append_basic_block('print_g')
        end = fn.append_basic_block('end')

        b = ir.IRBuilder(entry)
        self.builder = b
        buf = b.alloca(ir.ArrayType(I8, 64), name='buf')
        buf0 = b.gep(buf, [ir.Constant(I32, 0), ir.Constant(I32, 0)])
        buf2 = b.alloca(ir.ArrayType(I8, 64), name='buf2')
        buf20 = b.gep(buf2, [ir.Constant(I32, 0), ir.Constant(I32, 0)])
        pvar = b.alloca(I32, name='p')
        ivar = b.alloca(I32, name='i')
        b.store(ir.Constant(I32, 1), pvar)
        b.store(ir.Constant(I32, 0), ivar)

        # Casos especiales no finitos / cero negativo, con el MISMO formato que
        # Go (strconv): NaN -> "NaN", +-infinito -> "+Inf"/"-Inf" y el cero
        # negativo -> "-0". El camino normal ("%g" + round-trip) imprimiria
        # "nan"/"inf"/"0" (representacion de C), por lo que estos valores se
        # interceptan aqui antes del bucle.
        nan_bb = fn.append_basic_block('nan')
        chk_inf = fn.append_basic_block('chk_inf')
        posinf_bb = fn.append_basic_block('posinf')
        chk_neg = fn.append_basic_block('chk_neginf')
        neginf_bb = fn.append_basic_block('neginf')
        chk_nzero = fn.append_basic_block('chk_negzero')
        nzero_bb = fn.append_basic_block('negzero')

        is_nan = b.fcmp_unordered('!=', x, x)          # NaN: unordered (x != x)
        b.cbranch(is_nan, nan_bb, chk_inf)

        b.position_at_end(nan_bb)
        self._printf("NaN")
        b.branch(end)

        b.position_at_end(chk_inf)
        is_pinf = b.fcmp_ordered('==', x, ir.Constant(F64, float('inf')))
        b.cbranch(is_pinf, posinf_bb, chk_neg)
        b.position_at_end(posinf_bb)
        self._printf("+Inf")
        b.branch(end)

        b.position_at_end(chk_neg)
        is_ninf = b.fcmp_ordered('==', x, ir.Constant(F64, float('-inf')))
        b.cbranch(is_ninf, neginf_bb, chk_nzero)
        b.position_at_end(neginf_bb)
        self._printf("-Inf")
        b.branch(end)

        # cero negativo: x == 0.0 y el bit de signo activo (bits < 0 como i64).
        b.position_at_end(chk_nzero)
        is_zero = b.fcmp_ordered('==', x, ir.Constant(F64, 0.0))
        bits = b.bitcast(x, I64)
        is_neg = b.icmp_signed('<', bits, ir.Constant(I64, 0))
        b.cbranch(b.and_(is_zero, is_neg), nzero_bb, loop)
        b.position_at_end(nzero_bb)
        self._printf("-0")
        b.branch(end)

        # loop: snprintf(buf, 64, "%.*g", p, x); termina si round-trip o p>=17.
        b.position_at_end(loop)
        p = b.load(pvar)
        fmt_g = self._cstr("%.*g")
        b.call(self.snprintf, [buf0, ir.Constant(I64, 64), fmt_g, p, x])
        parsed = b.call(self.strtod, [buf0, ir.Constant(I8P.as_pointer(), None)])
        eq = b.fcmp_ordered('==', parsed, x)
        pmax = b.icmp_signed('>=', p, ir.Constant(I32, 17))
        b.cbranch(b.or_(eq, pmax), scan, inc)

        b.position_at_end(inc)
        b.store(b.add(p, ir.Constant(I32, 1)), pvar)
        b.branch(loop)

        # scan: busca 'e'/'E' en buf para saber si "%g" eligio notacion
        # exponencial y, de ser asi, leer el exponente. (Se entra desde 'loop'.)
        b.position_at_end(scan)
        i = b.load(ivar)
        c = b.load(b.gep(buf, [ir.Constant(I32, 0), i]))
        is_nul = b.icmp_signed('==', c, ir.Constant(I8, 0))
        # sin 'e' -> "%g" ya dio forma decimal (exp en [-4, p-1]); Go tambien.
        b.cbranch(is_nul, print_g, scan_chk_e)

        b.position_at_end(scan_chk_e)
        is_e = b.or_(b.icmp_signed('==', c, ir.Constant(I8, ord('e'))),
                     b.icmp_signed('==', c, ir.Constant(I8, ord('E'))))
        b.cbranch(is_e, found_e, scan_next)

        b.position_at_end(scan_next)
        b.store(b.add(i, ir.Constant(I32, 1)), ivar)
        b.branch(scan)

        # found_e: E = atoi(&buf[i+1]). Notacion exponencial de Go si E<-4 o E>=21.
        b.position_at_end(found_e)
        i_e = b.load(ivar)
        eptr = b.gep(buf, [ir.Constant(I32, 0),
                           b.add(i_e, ir.Constant(I32, 1))])
        bigE = b.call(self.atoi, [eptr])
        go_exp = b.or_(b.icmp_signed('<', bigE, ir.Constant(I32, -4)),
                       b.icmp_signed('>=', bigE, ir.Constant(I32, 21)))
        b.cbranch(go_exp, print_g, to_fixed)

        # to_fixed: en la zona p<=E<21 el valor es entero -> "%.0f".
        b.position_at_end(to_fixed)
        fmt_f = self._cstr("%.0f")
        b.call(self.snprintf, [buf20, ir.Constant(I64, 64), fmt_f, x])
        self._printf("%s", buf20)
        b.branch(end)

        b.position_at_end(print_g)
        self._printf("%s", buf0)
        b.branch(end)

        b.position_at_end(end)
        b.ret_void()

        self.builder, self.func, self.alloca_builder = saved
        self._printfloat_fn = fn
        return fn

    #  Coercion numerica: adapta el valor LLVM al tipo destino.
    #  Soporta el "ensanchamiento" de constantes sin tipo (como en Go):
    #  literal entero -> float64 (sitofp), ajuste de ancho de enteros, etc.
    def _coerce_store(self, val, target_llt, expr_ctx=None):
        vt = val.type
        if vt == target_llt:
            return val
        if isinstance(target_llt, ir.IntType) and isinstance(vt, ir.IntType):
            if target_llt.width > vt.width:
                return self.builder.sext(val, target_llt)
            if target_llt.width < vt.width:
                return self.builder.trunc(val, target_llt)
            return val
        if target_llt == F64 and isinstance(vt, ir.IntType):
            return self.builder.sitofp(val, F64)
        if isinstance(target_llt, ir.IntType) and vt == F64:
            return self.builder.fptosi(val, target_llt)
        return val

    def _arith_coerce(self, l, r):
        """Lleva dos operandos numericos a un tipo comun (para operar)."""
        lt, rt = l.type, r.type
        if lt == rt:
            return l, r
        # si alguno es float64, ambos a float64
        if lt == F64 or rt == F64:
            if isinstance(lt, ir.IntType):
                l = self.builder.sitofp(l, F64)
            if isinstance(rt, ir.IntType):
                r = self.builder.sitofp(r, F64)
            return l, r
        # ambos enteros: ensanchar el menor
        if isinstance(lt, ir.IntType) and isinstance(rt, ir.IntType):
            if lt.width < rt.width:
                l = self.builder.sext(l, rt)
            elif rt.width < lt.width:
                r = self.builder.sext(r, lt)
        return l, r

    #  Utilidades varias
    def _callee_symbol(self, callee_ctx):
        p = callee_ctx
        if type(p).__name__ == 'PrimaryExprContext':
            p = p.primaryExpression()
        if type(p).__name__ == 'PrimOperandContext':
            op = p.operand()
            if type(op).__name__ == 'OperandIdContext':
                return op.ref_symbol
        raise CodegenError("solo se soportan llamadas a funciones por nombre")

    def _rune_value(self, text):
        inner = text[1:-1]
        if inner.startswith('\\'):
            esc = inner[1]
            mapping = {'n': 10, 't': 9, 'r': 13, '\\': 92, "'": 39,
                       '"': 34, 'a': 7, 'b': 8, 'f': 12, 'v': 11, '0': 0}
            if esc in mapping:
                return mapping[esc]
            if esc == 'x':
                return int(inner[2:], 16)
            if esc in ('u', 'U'):
                return int(inner[2:], 16)
            return ord(esc)
        return ord(inner)

    def _unescape(self, s):
        out = []
        i = 0
        while i < len(s):
            c = s[i]
            if c == '\\' and i + 1 < len(s):
                nxt = s[i + 1]
                mapping = {'n': '\n', 't': '\t', 'r': '\r', '\\': '\\',
                           '"': '"', "'": "'", 'a': '\a', 'b': '\b',
                           'f': '\f', 'v': '\v', '0': '\0'}
                if nxt in mapping:
                    out.append(mapping[nxt]); i += 2; continue
                if nxt == 'x':
                    out.append(chr(int(s[i + 2:i + 4], 16))); i += 4; continue
            out.append(c); i += 1
        return ''.join(out)

    #  Salida: IR, objeto, enlazado, ejecucion
    def ir_text(self):
        return str(self.module)

    def verify(self):
        mod = binding.parse_assembly(str(self.module))
        mod.verify()
        return mod

    def emit_object(self, obj_path):
        mod = self.verify()
        obj = self._tm.emit_object(mod)
        with open(obj_path, 'wb') as f:
            f.write(obj)
        return obj_path

    def emit_assembly(self, asm_path):
        mod = self.verify()
        asm = self._tm.emit_assembly(mod)
        with open(asm_path, 'w', encoding='utf-8') as f:
            f.write(asm)
        return asm_path

    # ---- Enlazado con MSVC link.exe ----
    @staticmethod
    def _find_toolchain():
        msvc_versions = sorted(glob.glob(
            r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools\VC\Tools\MSVC\*"))
        if not msvc_versions:
            msvc_versions = sorted(glob.glob(
                r"C:\Program Files\Microsoft Visual Studio\2022\*\VC\Tools\MSVC\*"))
        kit_versions = sorted(glob.glob(r"C:\Program Files (x86)\Windows Kits\10\Lib\10.*"))
        if not msvc_versions or not kit_versions:
            return None
        msvc = msvc_versions[-1]
        kit = kit_versions[-1]
        link = os.path.join(msvc, "bin", "Hostx64", "x64", "link.exe")
        return {
            'link': link,
            'msvc_lib': os.path.join(msvc, "lib", "x64"),
            'ucrt_lib': os.path.join(kit, "ucrt", "x64"),
            'um_lib': os.path.join(kit, "um", "x64"),
        }

    def link_executable(self, obj_path, exe_path):
        tc = self._find_toolchain()
        if tc is None or not os.path.exists(tc['link']):
            raise CodegenError("no se encontro link.exe (MSVC Build Tools). "
                               "El objeto x86 se genero pero no se pudo enlazar.")
        cmd = [
            tc['link'], obj_path,
            "/OUT:" + exe_path,
            "/SUBSYSTEM:CONSOLE",
            "/NOLOGO",
            "/LIBPATH:" + tc['msvc_lib'],
            "/LIBPATH:" + tc['ucrt_lib'],
            "/LIBPATH:" + tc['um_lib'],
            os.path.join(tc['ucrt_lib'], "ucrt.lib"),
            os.path.join(tc['msvc_lib'], "msvcrt.lib"),
            os.path.join(tc['msvc_lib'], "vcruntime.lib"),
            os.path.join(tc['msvc_lib'], "legacy_stdio_definitions.lib"),
            os.path.join(tc['um_lib'], "kernel32.lib"),
        ]
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            raise CodegenError("fallo el enlazado:\n" + proc.stdout + proc.stderr)
        return exe_path

    @staticmethod
    def run_executable(exe_path, timeout=15):
        exe_abs = os.path.abspath(exe_path)
        proc = subprocess.run([exe_abs], capture_output=True, text=True,
                              timeout=timeout, cwd=os.path.dirname(exe_abs) or None)
        return proc.stdout, proc.returncode
