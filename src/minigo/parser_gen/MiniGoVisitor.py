# Generated from D:/Ultra/Downloads/proyectoFinalCompi/proyectoFInalKennethArayaDavidMolina-FIXED/src/grammar/MiniGo.g4 by ANTLR 4.13.2
from antlr4 import *
if "." in __name__:
    from .MiniGoParser import MiniGoParser
else:
    from MiniGoParser import MiniGoParser

# This class defines a complete generic visitor for a parse tree produced by MiniGoParser.

class MiniGoVisitor(ParseTreeVisitor):

    # Visit a parse tree produced by MiniGoParser#root.
    def visitRoot(self, ctx:MiniGoParser.RootContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#topDeclarationList.
    def visitTopDeclarationList(self, ctx:MiniGoParser.TopDeclarationListContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#varDeclSingle.
    def visitVarDeclSingle(self, ctx:MiniGoParser.VarDeclSingleContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#varDeclGroup.
    def visitVarDeclGroup(self, ctx:MiniGoParser.VarDeclGroupContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#varDeclEmpty.
    def visitVarDeclEmpty(self, ctx:MiniGoParser.VarDeclEmptyContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#innerVarDecls.
    def visitInnerVarDecls(self, ctx:MiniGoParser.InnerVarDeclsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#varTypedInit.
    def visitVarTypedInit(self, ctx:MiniGoParser.VarTypedInitContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#varInferred.
    def visitVarInferred(self, ctx:MiniGoParser.VarInferredContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#varTypedNoInit.
    def visitVarTypedNoInit(self, ctx:MiniGoParser.VarTypedNoInitContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#singleVarDeclNoExps.
    def visitSingleVarDeclNoExps(self, ctx:MiniGoParser.SingleVarDeclNoExpsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#typeDeclSingle.
    def visitTypeDeclSingle(self, ctx:MiniGoParser.TypeDeclSingleContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#typeDeclGroup.
    def visitTypeDeclGroup(self, ctx:MiniGoParser.TypeDeclGroupContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#typeDeclEmpty.
    def visitTypeDeclEmpty(self, ctx:MiniGoParser.TypeDeclEmptyContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#innerTypeDecls.
    def visitInnerTypeDecls(self, ctx:MiniGoParser.InnerTypeDeclsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#singleTypeDecl.
    def visitSingleTypeDecl(self, ctx:MiniGoParser.SingleTypeDeclContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#funcDecl.
    def visitFuncDecl(self, ctx:MiniGoParser.FuncDeclContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#funcFrontDecl.
    def visitFuncFrontDecl(self, ctx:MiniGoParser.FuncFrontDeclContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#funcArgDecls.
    def visitFuncArgDecls(self, ctx:MiniGoParser.FuncArgDeclsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#declTypeParen.
    def visitDeclTypeParen(self, ctx:MiniGoParser.DeclTypeParenContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#declTypeName.
    def visitDeclTypeName(self, ctx:MiniGoParser.DeclTypeNameContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#declTypeSlice.
    def visitDeclTypeSlice(self, ctx:MiniGoParser.DeclTypeSliceContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#declTypeArray.
    def visitDeclTypeArray(self, ctx:MiniGoParser.DeclTypeArrayContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#declTypeStruct.
    def visitDeclTypeStruct(self, ctx:MiniGoParser.DeclTypeStructContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#sliceDeclType.
    def visitSliceDeclType(self, ctx:MiniGoParser.SliceDeclTypeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#arrayDeclType.
    def visitArrayDeclType(self, ctx:MiniGoParser.ArrayDeclTypeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#structDeclType.
    def visitStructDeclType(self, ctx:MiniGoParser.StructDeclTypeContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#structMemDecls.
    def visitStructMemDecls(self, ctx:MiniGoParser.StructMemDeclsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#identifierList.
    def visitIdentifierList(self, ctx:MiniGoParser.IdentifierListContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#unaryExpr.
    def visitUnaryExpr(self, ctx:MiniGoParser.UnaryExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#primaryExpr.
    def visitPrimaryExpr(self, ctx:MiniGoParser.PrimaryExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#addExpr.
    def visitAddExpr(self, ctx:MiniGoParser.AddExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#mulExpr.
    def visitMulExpr(self, ctx:MiniGoParser.MulExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#orExpr.
    def visitOrExpr(self, ctx:MiniGoParser.OrExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#relExpr.
    def visitRelExpr(self, ctx:MiniGoParser.RelExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#andExpr.
    def visitAndExpr(self, ctx:MiniGoParser.AndExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#expressionList.
    def visitExpressionList(self, ctx:MiniGoParser.ExpressionListContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#primOperand.
    def visitPrimOperand(self, ctx:MiniGoParser.PrimOperandContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#primCap.
    def visitPrimCap(self, ctx:MiniGoParser.PrimCapContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#primIndex.
    def visitPrimIndex(self, ctx:MiniGoParser.PrimIndexContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#primCall.
    def visitPrimCall(self, ctx:MiniGoParser.PrimCallContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#primLen.
    def visitPrimLen(self, ctx:MiniGoParser.PrimLenContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#primAppend.
    def visitPrimAppend(self, ctx:MiniGoParser.PrimAppendContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#primSelector.
    def visitPrimSelector(self, ctx:MiniGoParser.PrimSelectorContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#operandLiteral.
    def visitOperandLiteral(self, ctx:MiniGoParser.OperandLiteralContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#operandId.
    def visitOperandId(self, ctx:MiniGoParser.OperandIdContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#operandParen.
    def visitOperandParen(self, ctx:MiniGoParser.OperandParenContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#litInt.
    def visitLitInt(self, ctx:MiniGoParser.LitIntContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#litFloat.
    def visitLitFloat(self, ctx:MiniGoParser.LitFloatContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#litRune.
    def visitLitRune(self, ctx:MiniGoParser.LitRuneContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#litRawString.
    def visitLitRawString(self, ctx:MiniGoParser.LitRawStringContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#litString.
    def visitLitString(self, ctx:MiniGoParser.LitStringContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#index.
    def visitIndex(self, ctx:MiniGoParser.IndexContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#arguments.
    def visitArguments(self, ctx:MiniGoParser.ArgumentsContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#selector.
    def visitSelector(self, ctx:MiniGoParser.SelectorContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#appendExpression.
    def visitAppendExpression(self, ctx:MiniGoParser.AppendExpressionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#lengthExpression.
    def visitLengthExpression(self, ctx:MiniGoParser.LengthExpressionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#capExpression.
    def visitCapExpression(self, ctx:MiniGoParser.CapExpressionContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#statementList.
    def visitStatementList(self, ctx:MiniGoParser.StatementListContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#block.
    def visitBlock(self, ctx:MiniGoParser.BlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#printStmt.
    def visitPrintStmt(self, ctx:MiniGoParser.PrintStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#printlnStmt.
    def visitPrintlnStmt(self, ctx:MiniGoParser.PrintlnStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#returnStmt.
    def visitReturnStmt(self, ctx:MiniGoParser.ReturnStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#breakStmt.
    def visitBreakStmt(self, ctx:MiniGoParser.BreakStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#continueStmt.
    def visitContinueStmt(self, ctx:MiniGoParser.ContinueStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#simpleStmt.
    def visitSimpleStmt(self, ctx:MiniGoParser.SimpleStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#blockStmt.
    def visitBlockStmt(self, ctx:MiniGoParser.BlockStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#switchStmt.
    def visitSwitchStmt(self, ctx:MiniGoParser.SwitchStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#ifStmt.
    def visitIfStmt(self, ctx:MiniGoParser.IfStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#loopStmt.
    def visitLoopStmt(self, ctx:MiniGoParser.LoopStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#typeDeclStmt.
    def visitTypeDeclStmt(self, ctx:MiniGoParser.TypeDeclStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#varDeclStmt.
    def visitVarDeclStmt(self, ctx:MiniGoParser.VarDeclStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#assignStmt.
    def visitAssignStmt(self, ctx:MiniGoParser.AssignStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#shortVarDeclStmt.
    def visitShortVarDeclStmt(self, ctx:MiniGoParser.ShortVarDeclStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#exprStmt.
    def visitExprStmt(self, ctx:MiniGoParser.ExprStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#emptyStmt.
    def visitEmptyStmt(self, ctx:MiniGoParser.EmptyStmtContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#plainAssign.
    def visitPlainAssign(self, ctx:MiniGoParser.PlainAssignContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#compoundAssign.
    def visitCompoundAssign(self, ctx:MiniGoParser.CompoundAssignContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#ifStatement.
    def visitIfStatement(self, ctx:MiniGoParser.IfStatementContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#forBlock.
    def visitForBlock(self, ctx:MiniGoParser.ForBlockContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#forCond.
    def visitForCond(self, ctx:MiniGoParser.ForCondContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#forClause.
    def visitForClause(self, ctx:MiniGoParser.ForClauseContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#forClauseNoCond.
    def visitForClauseNoCond(self, ctx:MiniGoParser.ForClauseNoCondContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#switchInitExpr.
    def visitSwitchInitExpr(self, ctx:MiniGoParser.SwitchInitExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#switchExpr.
    def visitSwitchExpr(self, ctx:MiniGoParser.SwitchExprContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#switchInit.
    def visitSwitchInit(self, ctx:MiniGoParser.SwitchInitContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#switchBare.
    def visitSwitchBare(self, ctx:MiniGoParser.SwitchBareContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#expressionCaseClauseList.
    def visitExpressionCaseClauseList(self, ctx:MiniGoParser.ExpressionCaseClauseListContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#expressionCaseClause.
    def visitExpressionCaseClause(self, ctx:MiniGoParser.ExpressionCaseClauseContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#caseClause.
    def visitCaseClause(self, ctx:MiniGoParser.CaseClauseContext):
        return self.visitChildren(ctx)


    # Visit a parse tree produced by MiniGoParser#defaultClause.
    def visitDefaultClause(self, ctx:MiniGoParser.DefaultClauseContext):
        return self.visitChildren(ctx)



del MiniGoParser