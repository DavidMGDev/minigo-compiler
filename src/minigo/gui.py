"""
Editor / IDE de Mini-GO hecho con Tkinter. Tiene numeros de linea, manejo de
archivos, botones para compilar y ejecutar, y un panel de errores que al hacer
clic lleva el cursor a la fila y columna del error.
"""

import os
import sys
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, font as tkfont

HERE = os.path.dirname(os.path.abspath(__file__))
SRC = os.path.dirname(HERE)
if SRC not in sys.path:
    sys.path.insert(0, SRC)

from minigo import compiler

KEYWORDS = {
    'package', 'var', 'type', 'func', 'struct', 'if', 'else', 'for', 'switch',
    'case', 'default', 'return', 'break', 'continue', 'print', 'println',
    'append', 'len', 'cap',
}
TYPES = {'int', 'float64', 'bool', 'string', 'rune', 'true', 'false'}

SAMPLE = """package main;

// Programa de ejemplo en Mini-GO
func factorial(n int) int {
    if n <= 1 {
        return 1;
    };
    return n * factorial(n - 1);
};

func main() {
    var i int = 0;
    for i = 1; i <= 6; i = i + 1 {
        print(`factorial de `);
        print(i);
        print(` = `);
        println(factorial(i));
    };
};
"""


class LineNumbers(tk.Canvas):
    """Gutter con numeros de linea sincronizado con el editor."""

    def __init__(self, master, text_widget, **kw):
        super().__init__(master, width=52, bg='#1e2127', highlightthickness=0, **kw)
        self.text = text_widget

    def redraw(self, *_):
        self.delete('all')
        i = self.text.index('@0,0')
        while True:
            dline = self.text.dlineinfo(i)
            if dline is None:
                break
            y = dline[1]
            line = str(i).split('.')[0]
            self.create_text(46, y, anchor='ne', text=line,
                             fill='#5c6370', font=self.text['font'])
            i = self.text.index(f'{i}+1line')


class MiniGoIDE(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title('Mini-GO IDE')
        self.geometry('1080x760')
        self.current_path = None
        self.errors = []
        self.modified = False

        self._build_fonts()
        self._build_menu()
        self._build_toolbar()
        self._build_editor()
        self._build_bottom()
        self._build_statusbar()

        self.editor.insert('1.0', SAMPLE)
        self._on_change()
        self._highlight_syntax()
        self.protocol('WM_DELETE_WINDOW', self._on_quit)

    # ----- construccion de la interfaz -----
    def _build_fonts(self):
        self.code_font = tkfont.Font(family='Consolas', size=12)

    def _build_menu(self):
        menubar = tk.Menu(self)

        m_file = tk.Menu(menubar, tearoff=0)
        m_file.add_command(label='Nuevo', accelerator='Ctrl+N', command=self.new_file)
        m_file.add_command(label='Abrir...', accelerator='Ctrl+O', command=self.open_file)
        m_file.add_command(label='Guardar', accelerator='Ctrl+S', command=self.save_file)
        m_file.add_command(label='Guardar como...', command=self.save_file_as)
        m_file.add_separator()
        m_file.add_command(label='Salir', command=self._on_quit)
        menubar.add_cascade(label='Archivo', menu=m_file)

        m_comp = tk.Menu(menubar, tearoff=0)
        m_comp.add_command(label='Compilar', accelerator='F5', command=self.compile_only)
        m_comp.add_command(label='Compilar y Ejecutar', accelerator='F6', command=self.compile_run)
        m_comp.add_separator()
        m_comp.add_command(label='Ver Tokens', command=self.show_tokens)
        m_comp.add_command(label='Ver LLVM IR', command=self.show_ir)
        menubar.add_cascade(label='Compilar', menu=m_comp)

        self.config(menu=menubar)
        self.bind('<Control-n>', lambda e: self.new_file())
        self.bind('<Control-o>', lambda e: self.open_file())
        self.bind('<Control-s>', lambda e: self.save_file())
        self.bind('<F5>', lambda e: self.compile_only())
        self.bind('<F6>', lambda e: self.compile_run())

    def _build_toolbar(self):
        bar = tk.Frame(self, bg='#21252b')
        bar.pack(side='top', fill='x')
        style = {'bg': '#3a3f4b', 'fg': 'white', 'relief': 'flat',
                 'activebackground': '#4b5263', 'padx': 12, 'pady': 5,
                 'font': ('Segoe UI', 9, 'bold'), 'bd': 0}
        tk.Button(bar, text='Nuevo', command=self.new_file, **style).pack(side='left', padx=2, pady=4)
        tk.Button(bar, text='Abrir', command=self.open_file, **style).pack(side='left', padx=2, pady=4)
        tk.Button(bar, text='Guardar', command=self.save_file, **style).pack(side='left', padx=2, pady=4)
        tk.Frame(bar, width=2, bg='#181a1f').pack(side='left', fill='y', padx=6)
        tk.Button(bar, text='▶ Compilar', command=self.compile_only,
                  bg='#2e7d32', fg='white', relief='flat', activebackground='#388e3c',
                  padx=12, pady=5, font=('Segoe UI', 9, 'bold'), bd=0).pack(side='left', padx=2, pady=4)
        tk.Button(bar, text='▶▶ Compilar y Ejecutar', command=self.compile_run,
                  bg='#1565c0', fg='white', relief='flat', activebackground='#1976d2',
                  padx=12, pady=5, font=('Segoe UI', 9, 'bold'), bd=0).pack(side='left', padx=2, pady=4)

    def _build_editor(self):
        frame = tk.Frame(self, bg='#1e2127')
        frame.pack(side='top', fill='both', expand=True)

        self.editor = tk.Text(frame, wrap='none', undo=True, bg='#282c34',
                              fg='#abb2bf', insertbackground='white',
                              font=self.code_font, tabs='    ', bd=0,
                              selectbackground='#3e4451', padx=6, pady=4)
        self.linenumbers = LineNumbers(frame, self.editor)

        yscroll = tk.Scrollbar(frame, orient='vertical', command=self._on_yscroll)
        xscroll = tk.Scrollbar(self, orient='horizontal', command=self.editor.xview)
        self.editor.configure(yscrollcommand=self._yscroll_set, xscrollcommand=xscroll.set)

        self.linenumbers.pack(side='left', fill='y')
        yscroll.pack(side='right', fill='y')
        self.editor.pack(side='left', fill='both', expand=True)
        xscroll.pack(side='top', fill='x')

        # tags de resaltado
        self.editor.tag_configure('kw', foreground='#c678dd')
        self.editor.tag_configure('type', foreground='#56b6c2')
        self.editor.tag_configure('str', foreground='#98c379')
        self.editor.tag_configure('comment', foreground='#5c6370')
        self.editor.tag_configure('num', foreground='#d19a66')
        self.editor.tag_configure('errorline', background='#4a1f1f')

        self.editor.bind('<KeyRelease>', self._on_key)
        self.editor.bind('<ButtonRelease-1>', lambda e: self._update_status())
        self.editor.bind('<MouseWheel>', lambda e: self.after(2, self.linenumbers.redraw))

    def _build_bottom(self):
        nb = ttk.Notebook(self, height=200)
        nb.pack(side='bottom', fill='x')

        # panel de errores
        ef = tk.Frame(nb, bg='#21252b')
        self.error_list = tk.Listbox(ef, bg='#21252b', fg='#e06c75',
                                     font=('Consolas', 10), bd=0,
                                     selectbackground='#3e4451', activestyle='none')
        es = tk.Scrollbar(ef, command=self.error_list.yview)
        self.error_list.configure(yscrollcommand=es.set)
        es.pack(side='right', fill='y')
        self.error_list.pack(side='left', fill='both', expand=True)
        self.error_list.bind('<<ListboxSelect>>', self._on_error_select)
        self.error_list.bind('<Double-Button-1>', self._on_error_select)
        nb.add(ef, text='Errores')

        # consola de salida
        cf = tk.Frame(nb, bg='#1b1d23')
        self.console = tk.Text(cf, bg='#1b1d23', fg='#abb2bf', font=('Consolas', 10),
                               bd=0, state='disabled', height=10)
        cs = tk.Scrollbar(cf, command=self.console.yview)
        self.console.configure(yscrollcommand=cs.set)
        cs.pack(side='right', fill='y')
        self.console.pack(side='left', fill='both', expand=True)
        nb.add(cf, text='Salida')
        self.notebook = nb

    def _build_statusbar(self):
        self.status = tk.Label(self, text='Linea 1, Columna 1', anchor='w',
                               bg='#181a1f', fg='#9da5b4', font=('Segoe UI', 9))
        self.status.pack(side='bottom', fill='x')

    # ----- sincronizacion de scroll y numeros de linea -----
    def _on_yscroll(self, *args):
        self.editor.yview(*args)
        self.linenumbers.redraw()

    def _yscroll_set(self, first, last):
        self.linenumbers.redraw()
        return

    def _on_key(self, event=None):
        self.modified = True
        self._update_title()
        self._refresh()

    def _refresh(self):
        self._on_change()
        self._highlight_syntax()
        self._update_status()

    def _update_title(self):
        base = self.current_path if self.current_path else '(sin titulo)'
        mark = '*' if self.modified else ''
        self.title(f'Mini-GO IDE - {mark}{base}')

    def _on_change(self, *_):
        self.linenumbers.redraw()

    def _update_status(self):
        idx = self.editor.index('insert')
        line, col = idx.split('.')
        self.status.config(text=f'Linea {line}, Columna {int(col) + 1}'
                                + (f'   -   {self.current_path}' if self.current_path else ''))

    # ----- resaltado de sintaxis -----
    def _highlight_syntax(self):
        for tag in ('kw', 'type', 'str', 'comment', 'num'):
            self.editor.tag_remove(tag, '1.0', 'end')
        text = self.editor.get('1.0', 'end-1c')
        import re
        for m in re.finditer(r'`[^`]*`|"(?:[^"\\]|\\.)*"', text):
            self._tag_range('str', m.start(), m.end())
        for m in re.finditer(r'/\*.*?\*/|//[^\n]*', text, re.S):
            self._tag_range('comment', m.start(), m.end())
        # Literales numericos al estilo Go: hex/oct/bin, flotantes con exponente
        # o punto inicial, y guiones bajos como separadores.
        num_re = (r'(?<![\w.])(?:0[xX][0-9a-fA-F_]+|0[bB][01_]+|0[oO][0-7_]+|'
                  r'(?:\d[\d_]*\.\d[\d_]*|\.\d[\d_]*|\d[\d_]*\.|\d[\d_]*)'
                  r'(?:[eE][+-]?\d+)?)')
        for m in re.finditer(num_re, text):
            self._tag_range('num', m.start(), m.end())
        for m in re.finditer(r'\b[a-zA-Z_]\w*\b', text):
            word = m.group()
            if word in KEYWORDS:
                self._tag_range('kw', m.start(), m.end())
            elif word in TYPES:
                self._tag_range('type', m.start(), m.end())

    def _tag_range(self, tag, start, end):
        self.editor.tag_add(tag, f'1.0+{start}c', f'1.0+{end}c')

    # ----- manejo de archivos -----
    def new_file(self):
        if not self._maybe_discard():
            return
        self.editor.delete('1.0', 'end')
        self.current_path = None
        self.modified = False
        self._update_title()
        self._refresh()

    def open_file(self):
        if not self._maybe_discard():
            return
        path = filedialog.askopenfilename(
            filetypes=[('Mini-GO', '*.mgo'), ('Todos', '*.*')])
        if not path:
            return
        try:
            # 'utf-8-sig' descarta una BOM inicial si la hubiera. Si el archivo
            # no es UTF-8 (p. ej. guardado en cp1252/Latin-1, comun en Windows),
            # se reintenta con cp1252 sustituyendo bytes invalidos, de modo que
            # abrir el archivo nunca reviente con UnicodeDecodeError.
            try:
                with open(path, encoding='utf-8-sig') as f:
                    content = f.read()
            except UnicodeDecodeError:
                with open(path, encoding='cp1252', errors='replace') as f:
                    content = f.read()
        except OSError as e:
            messagebox.showerror('Error al abrir',
                                 f'No se pudo abrir el archivo:\n{e}')
            return
        self.editor.delete('1.0', 'end')
        self.editor.insert('1.0', content)
        self.current_path = path
        self.modified = False
        self._update_title()
        self._refresh()

    def save_file(self):
        if self.current_path is None:
            return self.save_file_as()
        try:
            with open(self.current_path, 'w', encoding='utf-8') as f:
                f.write(self.editor.get('1.0', 'end-1c'))
        except OSError as e:
            messagebox.showerror('Error al guardar',
                                 f'No se pudo guardar el archivo:\n{e}')
            return False
        self.modified = False
        self._update_title()
        self._set_console(f'Guardado: {self.current_path}\n')
        return True

    def save_file_as(self):
        path = filedialog.asksaveasfilename(
            defaultextension='.mgo',
            filetypes=[('Mini-GO', '*.mgo'), ('Todos', '*.*')])
        if not path:
            return False
        self.current_path = path
        self.title(f'Mini-GO IDE - {path}')
        return self.save_file()

    def _maybe_discard(self):
        """Si hay cambios sin guardar, pregunta antes de descartarlos. Devuelve
        True si se puede continuar (se guardo o se descarto), False si el usuario
        cancela la operacion."""
        if not self.modified:
            return True
        ans = messagebox.askyesnocancel(
            'Cambios sin guardar',
            'El documento tiene cambios sin guardar.\n¿Desea guardarlos?')
        if ans is None:        # Cancelar -> abortar la operacion
            return False
        if ans:                # Si -> guardar (False si se cancela el dialogo)
            return self.save_file()
        return True            # No -> descartar

    # ----- compilacion -----
    def compile_only(self):
        self._do_compile(run=False)

    def compile_run(self):
        self._do_compile(run=True)

    def _do_compile(self, run):
        self.editor.tag_remove('errorline', '1.0', 'end')
        self.error_list.delete(0, 'end')
        self._set_console('Compilando...\n')
        self.update_idletasks()
        source = self.editor.get('1.0', 'end-1c')

        result = compiler.analyze(source)
        self.errors = list(result.errors)

        if not result.ok:
            self.notebook.select(0)  # pestana Errores
            for e in self.errors:
                self.error_list.insert('end', f'  {e.phase:11} L{e.line}:C{e.column}  {e.message}')
                self.editor.tag_add('errorline', f'{e.line}.0', f'{e.line}.end')
            self._set_console(f'Compilacion fallida: {len(self.errors)} error(es). '
                              f'Haga clic en un error para ir a su posicion.\n')
            return

        self.error_list.insert('end', '  Sin errores. Analisis exitoso.')
        self.notebook.select(1)  # mostrar la pestana Salida con el resultado
        self._set_console('Analisis exitoso (scanner + parser + tipos).\n'
                          'Generando codigo x86-64 via LLVM y enlazando el ejecutable...\n')
        self.update_idletasks()

        # Generacion sincrona (en el hilo principal): Tkinter no es seguro
        # entre hilos, asi que actualizamos los widgets directamente aqui.
        self._generate_and_run(source, run)

    def _generate_and_run(self, source, run):
        try:
            from minigo.codegen import LLVMEmitter, CodegenError
            build = os.path.join(SRC, '..', 'build')
            os.makedirs(build, exist_ok=True)
            base = os.path.join(build, 'gui_out')
            result = compiler.analyze(source)
            emitter = LLVMEmitter()
            emitter.generate(result.tree)
            with open(base + '.ll', 'w', encoding='utf-8') as f:
                f.write(emitter.ir_text())
            emitter.emit_object(base + '.obj')
            try:
                exe = emitter.link_executable(base + '.obj', base + '.exe')
            except CodegenError as e:
                self._append_console(f'Objeto x86-64 generado en {base}.obj\n{e}\n')
                return
            self._append_console(f'Ejecutable generado: {exe}\n')
            if run:
                self.update_idletasks()
                out, rc = emitter.run_executable(exe)
                self._append_console('\n=== Salida del programa ===\n' + out +
                                     f'=== fin (codigo de salida {rc}) ===\n')
        except Exception as e:
            import traceback
            self._append_console('Error de generacion de codigo:\n' + traceback.format_exc())

    # ----- tokens / IR -----
    def show_tokens(self):
        source = self.editor.get('1.0', 'end-1c')
        sys.path.insert(0, os.path.join(SRC, 'minigo', 'parser_gen'))
        from antlr4 import InputStream, CommonTokenStream
        from MiniGoLexer import MiniGoLexer
        lexer = MiniGoLexer(InputStream(source))
        stream = CommonTokenStream(lexer)
        try:
            stream.fill()
        except Exception:
            pass
        names = lexer.symbolicNames
        lines = ['=== TOKENS ===']
        for tok in stream.tokens:
            if tok.type < 0:
                continue
            tname = names[tok.type] if tok.type < len(names) else str(tok.type)
            lines.append(f'  L{tok.line}:C{tok.column + 1:<3} {tname:<22} {tok.text!r}')
        self._set_console('\n'.join(lines) + '\n')
        self.notebook.select(1)

    def show_ir(self):
        source = self.editor.get('1.0', 'end-1c')
        result = compiler.analyze(source)
        if not result.ok:
            self._set_console('No se puede generar IR: corrija los errores primero.\n')
            self.compile_only()
            return
        try:
            from minigo.codegen import LLVMEmitter
            emitter = LLVMEmitter()
            emitter.generate(result.tree)
            self._set_console(emitter.ir_text())
            self.notebook.select(1)
        except Exception as e:
            self._set_console(f'Error generando IR: {e}\n')

    # ----- panel de errores -> salto a posicion -----
    def _on_error_select(self, event=None):
        sel = self.error_list.curselection()
        if not sel or sel[0] >= len(self.errors):
            return
        err = self.errors[sel[0]]
        index = f'{err.line}.{max(err.column - 1, 0)}'
        self.editor.mark_set('insert', index)
        self.editor.see(index)
        self.editor.focus_set()
        self.editor.tag_remove('sel', '1.0', 'end')
        self.editor.tag_add('sel', f'{err.line}.0', f'{err.line}.end')
        self._update_status()

    # ----- consola -----
    def _set_console(self, text):
        self.console.configure(state='normal')
        self.console.delete('1.0', 'end')
        self.console.insert('1.0', text)
        self.console.configure(state='disabled')

    def _append_console(self, text):
        self.console.configure(state='normal')
        self.console.insert('end', text)
        self.console.see('end')
        self.console.configure(state='disabled')

    def _on_quit(self):
        if self._maybe_discard():
            self.destroy()


def launch():
    app = MiniGoIDE()
    app.mainloop()


if __name__ == '__main__':
    launch()
