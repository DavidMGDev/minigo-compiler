grammar MiniGo;

// ===================================================================
//  Mini-GO : subconjunto de GoLang
//  Proyecto Final - Compiladores e Interpretes (ITCR San Carlos)
//  Kenneth Araya - David Molina
//
//  Esta gramatica se basa en "MiniGO Grammar". Se corrigieron las
//  siguientes erratas/ambiguedades del enunciado:
//    * 'expresion' (espanol) en la regla return  -> expression
//    * token '&^ ' (con espacio)                 -> '&^'
//    * precedencia del epsilon en print/println/arguments/switch:
//      '(' expressionList | epsilon ')'  ->  '(' expressionList? ')'
//  Las expresiones se modelan con recursion izquierda de ANTLR4 para
//  obtener la precedencia correcta de operadores (estilo GoLang).
// ===================================================================

// ===================================================================
//  REGLA PRINCIPAL
// ===================================================================

root : PACKAGE IDENTIFIER SEMI topDeclarationList EOF ;

topDeclarationList : ( variableDecl | typeDecl | funcDecl )* ;

// ===================================================================
//  DECLARACIONES
// ===================================================================

variableDecl
    : VAR singleVarDecl SEMI                 # varDeclSingle
    | VAR LPAREN innerVarDecls RPAREN SEMI   # varDeclGroup
    | VAR LPAREN RPAREN SEMI                 # varDeclEmpty
    ;

innerVarDecls : singleVarDecl SEMI (singleVarDecl SEMI)* ;

singleVarDecl
    : identifierList declType ASSIGN expressionList   # varTypedInit
    | identifierList ASSIGN expressionList            # varInferred
    | singleVarDeclNoExps                             # varTypedNoInit
    ;

singleVarDeclNoExps : identifierList declType ;

typeDecl
    : TYPE singleTypeDecl SEMI                # typeDeclSingle
    | TYPE LPAREN innerTypeDecls RPAREN SEMI # typeDeclGroup
    | TYPE LPAREN RPAREN SEMI                # typeDeclEmpty
    ;

innerTypeDecls : singleTypeDecl SEMI (singleTypeDecl SEMI)* ;

singleTypeDecl : IDENTIFIER declType ;

funcDecl : funcFrontDecl block SEMI ;

funcFrontDecl : FUNC IDENTIFIER LPAREN funcArgDecls? RPAREN declType? ;

funcArgDecls : singleVarDeclNoExps (COMMA singleVarDeclNoExps)* ;

// ===================================================================
//  TIPOS
// ===================================================================

declType
    : LPAREN declType RPAREN   # declTypeParen
    | IDENTIFIER               # declTypeName
    | sliceDeclType            # declTypeSlice
    | arrayDeclType            # declTypeArray
    | structDeclType           # declTypeStruct
    ;

sliceDeclType  : LBRACK RBRACK declType ;
arrayDeclType  : LBRACK INTLITERAL RBRACK declType ;
structDeclType : STRUCT LBRACE structMemDecls? RBRACE ;
structMemDecls : singleVarDeclNoExps SEMI (singleVarDeclNoExps SEMI)* ;

identifierList : IDENTIFIER (COMMA IDENTIFIER)* ;

// ===================================================================
//  EXPRESIONES  (recursion izquierda -> precedencia correcta)
//  Orden de alternativas = precedencia (la primera, mas alta).
// ===================================================================

expression
    : primaryExpression                                                          # primaryExpr
    | op=(PLUS | MINUS | NOT | CARET) expression                                 # unaryExpr
    | expression op=(STAR | SLASH | PERCENT | SHL | SHR | AMP | AMPCARET) expression # mulExpr
    | expression op=(PLUS | MINUS | PIPE | CARET) expression                     # addExpr
    | expression op=(EQ | NEQ | LT | LE | GT | GE) expression                    # relExpr
    | expression op=LAND expression                                              # andExpr
    | expression op=LOR expression                                               # orExpr
    ;

expressionList : expression (COMMA expression)* ;

primaryExpression
    : operand                            # primOperand
    | primaryExpression selector         # primSelector
    | primaryExpression index            # primIndex
    | primaryExpression arguments        # primCall
    | appendExpression                   # primAppend
    | lengthExpression                   # primLen
    | capExpression                      # primCap
    ;

operand
    : literal                  # operandLiteral
    | IDENTIFIER               # operandId
    | LPAREN expression RPAREN # operandParen
    ;

literal
    : INTLITERAL                # litInt
    | FLOATLITERAL              # litFloat
    | RUNELITERAL              # litRune
    | RAWSTRINGLITERAL         # litRawString
    | INTERPRETEDSTRINGLITERAL # litString
    ;

index     : LBRACK expression RBRACK ;
arguments : LPAREN expressionList? RPAREN ;
selector  : DOT IDENTIFIER ;

appendExpression : APPEND LPAREN expression COMMA expression RPAREN ;
lengthExpression : LEN LPAREN expression RPAREN ;
capExpression    : CAP LPAREN expression RPAREN ;

// ===================================================================
//  STATEMENTS
// ===================================================================

statementList : statement* ;

block : LBRACE statementList RBRACE ;

statement
    : PRINT LPAREN expressionList? RPAREN SEMI    # printStmt
    | PRINTLN LPAREN expressionList? RPAREN SEMI  # printlnStmt
    | RETURN expression? SEMI                     # returnStmt
    | BREAK SEMI                                  # breakStmt
    | CONTINUE SEMI                               # continueStmt
    | simpleStatement SEMI                        # simpleStmt
    | block SEMI                                  # blockStmt
    | switchStatement SEMI                        # switchStmt
    | ifStatement SEMI                            # ifStmt
    | loop SEMI                                   # loopStmt
    | typeDecl                                    # typeDeclStmt
    | variableDecl                                # varDeclStmt
    ;

simpleStatement
    : assignmentStatement                  # assignStmt
    | expressionList DEFINE expressionList # shortVarDeclStmt
    | expression (INC | DEC)?              # exprStmt
    |                                      # emptyStmt
    ;

assignmentStatement
    : expressionList ASSIGN expressionList # plainAssign
    | expression op=(PLUS_ASSIGN | MINUS_ASSIGN | STAR_ASSIGN | SLASH_ASSIGN
                   | PERCENT_ASSIGN | AMP_ASSIGN | PIPE_ASSIGN | CARET_ASSIGN
                   | SHL_ASSIGN | SHR_ASSIGN | AMPCARET_ASSIGN) expression # compoundAssign
    ;

ifStatement
    : IF (simpleStatement SEMI)? expression block ( ELSE (ifStatement | block) )?
    ;

loop
    : FOR block                                                          # forBlock
    | FOR expression block                                               # forCond
    | FOR simpleStatement SEMI expression SEMI simpleStatement block      # forClause
    | FOR simpleStatement SEMI SEMI simpleStatement block                # forClauseNoCond
    ;

switchStatement
    : SWITCH simpleStatement SEMI expression LBRACE expressionCaseClauseList RBRACE # switchInitExpr
    | SWITCH expression LBRACE expressionCaseClauseList RBRACE                      # switchExpr
    | SWITCH simpleStatement SEMI LBRACE expressionCaseClauseList RBRACE            # switchInit
    | SWITCH LBRACE expressionCaseClauseList RBRACE                                 # switchBare
    ;

expressionCaseClauseList : expressionCaseClause* ;
expressionCaseClause     : expressionSwitchCase COLON statementList ;
expressionSwitchCase     : CASE expressionList # caseClause
                         | DEFAULT             # defaultClause
                         ;

// ===================================================================
//  LEXER
// ===================================================================

// --- Palabras reservadas (antes de IDENTIFIER) ---
PACKAGE  : 'package'  ;
VAR      : 'var'      ;
TYPE     : 'type'     ;
FUNC     : 'func'     ;
STRUCT   : 'struct'   ;
IF       : 'if'       ;
ELSE     : 'else'     ;
FOR      : 'for'      ;
SWITCH   : 'switch'   ;
CASE     : 'case'     ;
DEFAULT  : 'default'  ;
RETURN   : 'return'   ;
BREAK    : 'break'    ;
CONTINUE : 'continue' ;
PRINT    : 'print'    ;
PRINTLN  : 'println'  ;
APPEND   : 'append'   ;
LEN      : 'len'      ;
CAP      : 'cap'      ;

// --- Operadores compuestos de asignacion (los mas largos primero) ---
SHL_ASSIGN      : '<<=' ;
SHR_ASSIGN      : '>>=' ;
AMPCARET_ASSIGN : '&^=' ;
PLUS_ASSIGN     : '+='  ;
MINUS_ASSIGN    : '-='  ;
STAR_ASSIGN     : '*='  ;
SLASH_ASSIGN    : '/='  ;
PERCENT_ASSIGN  : '%='  ;
AMP_ASSIGN      : '&='  ;
PIPE_ASSIGN     : '|='  ;
CARET_ASSIGN    : '^='  ;

// --- Operadores ---
AMPCARET : '&^' ;
SHL      : '<<' ;
SHR      : '>>' ;
LAND     : '&&' ;
LOR      : '||' ;
INC      : '++' ;
DEC      : '--' ;
EQ       : '==' ;
NEQ      : '!=' ;
LE       : '<=' ;
GE       : '>=' ;
DEFINE   : ':=' ;
PLUS     : '+'  ;
MINUS    : '-'  ;
STAR     : '*'  ;
SLASH    : '/'  ;
PERCENT  : '%'  ;
AMP      : '&'  ;
PIPE     : '|'  ;
CARET    : '^'  ;
NOT      : '!'  ;
LT       : '<'  ;
GT       : '>'  ;
ASSIGN   : '='  ;

// --- Puntuacion ---
LPAREN : '(' ;
RPAREN : ')' ;
LBRACK : '[' ;
RBRACK : ']' ;
LBRACE : '{' ;
RBRACE : '}' ;
SEMI   : ';' ;
COLON  : ':' ;
COMMA  : ',' ;
DOT    : '.' ;

// --- Literales numericos (GoLang) ---
FLOATLITERAL
    : DIGITS '.' DIGITS? EXPONENT?
    | DIGITS EXPONENT
    | '.' DIGITS EXPONENT?
    | HEXFLOAT
    ;

INTLITERAL
    : '0' [xX] HEXDIGIT ('_'? HEXDIGIT)*
    | '0' [oO] [0-7] ('_'? [0-7])*
    | '0' [bB] [01] ('_'? [01])*
    | DIGITS
    ;

// --- Literales de caracter y cadena (GoLang) ---
RUNELITERAL : '\'' ( ~['\\\r\n] | ESCAPE ) '\'' ;

RAWSTRINGLITERAL : '`' ~[`]* '`' ;

INTERPRETEDSTRINGLITERAL : '"' ( ~["\\\r\n] | ESCAPE )* '"' ;

// --- Identificadores ---
IDENTIFIER : LETTER (LETTER | DIGIT)* ;

// --- Comentarios y espacios ---
LINE_COMMENT  : '//' ~[\r\n]* -> skip ;
BLOCK_COMMENT : '/*' .*? '*/' -> skip ;
WS            : [ \t\r\n]+    -> skip ;

// --- Fragmentos ---
fragment LETTER   : [a-zA-Z_] ;
fragment DIGIT    : [0-9] ;
fragment DIGITS   : DIGIT ('_'? DIGIT)* ;
fragment HEXDIGIT : [0-9a-fA-F] ;
fragment HEXDIGITS : HEXDIGIT ('_'? HEXDIGIT)* ;
fragment EXPONENT : [eE] [+-]? DIGITS ;
// Flotante hexadecimal estilo GoLang: 0x1p4, 0x1.8p-3, 0x.1p4 (exponente 'p' obligatorio)
fragment HEXFLOAT
    : '0' [xX] HEXDIGITS '.' HEXDIGITS? [pP] [+-]? DIGITS
    | '0' [xX] HEXDIGITS [pP] [+-]? DIGITS
    | '0' [xX] '.' HEXDIGITS [pP] [+-]? DIGITS
    ;
fragment ESCAPE
    : '\\' ( [abfnrtv\\'"]
           | 'x' HEXDIGIT HEXDIGIT
           | 'u' HEXDIGIT HEXDIGIT HEXDIGIT HEXDIGIT
           | 'U' HEXDIGIT HEXDIGIT HEXDIGIT HEXDIGIT HEXDIGIT HEXDIGIT HEXDIGIT HEXDIGIT
           | [0-7] [0-7] [0-7]
           )
    ;
