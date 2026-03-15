"""
Eidos Parser - converts token stream into AST.

Grammar (simplified):
  program       := decl*
  decl          := func_decl | struct_decl | enum_decl | impl_block
                 | let_decl | const_decl | type_alias | import_decl
  func_decl     := ('pub')? 'extern'? 'fn' IDENT '(' params ')' ('->' type)? (block | ';')
  struct_decl   := ('pub')? 'struct' IDENT '{' (IDENT ':' type ','?)* '}'
  enum_decl     := ('pub')? 'enum' IDENT '{' (variant ','?)* '}'
  impl_block    := 'impl' IDENT '{' func_decl* '}'
  let_decl      := 'let' ('mut')? IDENT (':' type)? ('=' expr)? ';'
  const_decl    := 'const' IDENT (':' type)? '=' expr ';'
  type_alias    := 'type' IDENT '=' type ';'
  import_decl   := 'import' IDENT ('/' IDENT)* ';'
  block         := '{' stmt* '}'
  stmt          := expr ';' | let_decl | const_decl | return_stmt | ...
  expr          := assign_expr
"""

from typing import Optional
from .lexer import Lexer, Token, TT
from . import ast_nodes as ast


class ParseError(Exception):
    def __init__(self, msg: str, line: int, col: int):
        super().__init__(f"ParseError at {line}:{col}: {msg}")
        self.line = line
        self.col = col


class Parser:
    def __init__(self, tokens: list[Token]):
        self.tokens = tokens
        self.pos = 0

    # ── Utilities ─────────────────────────────────────────────────────────────

    def cur(self) -> Token:
        return self.tokens[self.pos]

    def peek(self, offset: int = 1) -> Token:
        idx = self.pos + offset
        if idx < len(self.tokens):
            return self.tokens[idx]
        return self.tokens[-1]  # EOF

    def advance(self) -> Token:
        tok = self.tokens[self.pos]
        if self.pos < len(self.tokens) - 1:
            self.pos += 1
        return tok

    def check(self, type_: TT, value=None) -> bool:
        tok = self.cur()
        if tok.type != type_:
            return False
        if value is not None and tok.value != value:
            return False
        return True

    def match(self, type_: TT, value=None) -> Optional[Token]:
        if self.check(type_, value):
            return self.advance()
        return None

    def expect(self, type_: TT, value=None) -> Token:
        tok = self.cur()
        if not self.check(type_, value):
            expected = f"{type_.name}" + (f"({value!r})" if value else "")
            got = f"{tok.type.name}({tok.value!r})"
            raise ParseError(f"expected {expected}, got {got}", tok.line, tok.col)
        return self.advance()

    def error(self, msg: str) -> ParseError:
        tok = self.cur()
        return ParseError(msg, tok.line, tok.col)

    def is_kw(self, *keywords) -> bool:
        return self.cur().type == TT.KEYWORD and self.cur().value in keywords

    def expect_kw(self, kw: str) -> Token:
        return self.expect(TT.KEYWORD, kw)

    # ── Type annotations ──────────────────────────────────────────────────────

    def parse_type(self) -> ast.TypeAnnotation:
        tok = self.cur()

        if self.match(TT.LBRACKET):
            elem = self.parse_type()
            self.expect(TT.RBRACKET)
            return ast.ListTypeName(elem)

        if self.match(TT.LBRACE):
            key = self.parse_type()
            self.expect(TT.COLON)
            val = self.parse_type()
            self.expect(TT.RBRACE)
            return ast.DictTypeName(key, val)

        if self.match(TT.STAR):
            inner = self.parse_type()
            t = ast.TypeName(f"*{inner.name}" if isinstance(inner, ast.TypeName) else str(inner))
            t.is_ptr = True
            return t

        name = self.expect(TT.IDENT).value
        params = []
        if self.match(TT.LBRACKET):
            params.append(self.parse_type())
            while self.match(TT.COMMA):
                params.append(self.parse_type())
            self.expect(TT.RBRACKET)

        is_opt = bool(self.match(TT.NOT) if False else None)  # placeholder
        t = ast.TypeName(name, params, False)
        return t

    # ── Top-level declarations ────────────────────────────────────────────────

    def parse_program(self) -> ast.Program:
        decls = []
        while not self.check(TT.EOF):
            decl = self.parse_top_decl()
            if decl is not None:
                decls.append(decl)
        return ast.Program(decls)

    def parse_top_decl(self):
        tok = self.cur()
        is_pub = bool(self.match(TT.KEYWORD, "pub"))

        if self.is_kw("fn"):
            return self.parse_func_decl(is_pub=is_pub, is_extern=False)
        if self.is_kw("extern"):
            self.advance()
            if self.is_kw("fn"):
                return self.parse_func_decl(is_pub=is_pub, is_extern=True)
        if self.is_kw("struct"):
            return self.parse_struct_decl(is_pub=is_pub)
        if self.is_kw("enum"):
            return self.parse_enum_decl(is_pub=is_pub)
        if self.is_kw("impl"):
            return self.parse_impl_block()
        if self.is_kw("let"):
            return self.parse_let_decl()
        if self.is_kw("const"):
            return self.parse_const_decl()
        if self.is_kw("type"):
            return self.parse_type_alias()
        if self.is_kw("import"):
            return self.parse_import()

        raise self.error(f"unexpected token {tok.type.name}({tok.value!r}) at top level")

    def parse_func_decl(self, is_pub: bool = False, is_extern: bool = False) -> ast.FuncDecl:
        line = self.cur().line
        self.expect_kw("fn")
        name = self.expect(TT.IDENT).value
        self.expect(TT.LPAREN)
        params = self.parse_params()
        self.expect(TT.RPAREN)

        ret_type = None
        if self.match(TT.ARROW):
            ret_type = self.parse_type()

        if is_extern or self.match(TT.SEMICOLON):
            return ast.FuncDecl(name, params, ret_type, None, is_pub, is_extern, line)

        body = self.parse_block()
        return ast.FuncDecl(name, params, ret_type, body, is_pub, is_extern, line)

    def parse_params(self) -> list:
        params = []
        while not self.check(TT.RPAREN):
            line = self.cur().line
            if self.is_kw("self"):
                self.advance()
                params.append(ast.Param("self", None, None, True, line))
            else:
                name = self.expect(TT.IDENT).value
                type_ann = None
                if self.match(TT.COLON):
                    type_ann = self.parse_type()
                default = None
                if self.match(TT.ASSIGN):
                    default = self.parse_expr()
                params.append(ast.Param(name, type_ann, default, False, line))
            if not self.match(TT.COMMA):
                break
        return params

    def parse_struct_decl(self, is_pub: bool = False) -> ast.StructDecl:
        line = self.cur().line
        self.expect_kw("struct")
        name = self.expect(TT.IDENT).value
        self.expect(TT.LBRACE)
        fields = []
        while not self.check(TT.RBRACE):
            fname = self.expect(TT.IDENT).value
            self.expect(TT.COLON)
            ftype = self.parse_type()
            fields.append((fname, ftype))
            self.match(TT.COMMA)
        self.expect(TT.RBRACE)
        return ast.StructDecl(name, fields, is_pub, line)

    def parse_enum_decl(self, is_pub: bool = False) -> ast.EnumDecl:
        line = self.cur().line
        self.expect_kw("enum")
        name = self.expect(TT.IDENT).value
        self.expect(TT.LBRACE)
        variants = []
        while not self.check(TT.RBRACE):
            vline = self.cur().line
            vname = self.expect(TT.IDENT).value
            vfields = []
            if self.match(TT.LPAREN):
                vfields.append(self.parse_type())
                while self.match(TT.COMMA):
                    vfields.append(self.parse_type())
                self.expect(TT.RPAREN)
            variants.append(ast.EnumVariant(vname, vfields, vline))
            self.match(TT.COMMA)
        self.expect(TT.RBRACE)
        return ast.EnumDecl(name, variants, is_pub, line)

    def parse_impl_block(self) -> ast.ImplBlock:
        line = self.cur().line
        self.expect_kw("impl")
        type_name = self.expect(TT.IDENT).value
        self.expect(TT.LBRACE)
        methods = []
        while not self.check(TT.RBRACE):
            is_pub = bool(self.match(TT.KEYWORD, "pub"))
            methods.append(self.parse_func_decl(is_pub=is_pub))
        self.expect(TT.RBRACE)
        return ast.ImplBlock(type_name, methods, line)

    def parse_let_decl(self) -> ast.LetDecl:
        line = self.cur().line
        self.expect_kw("let")
        mutable = bool(self.match(TT.KEYWORD, "mut"))
        name = self.expect(TT.IDENT).value
        type_ann = None
        if self.match(TT.COLON):
            type_ann = self.parse_type()
        value = None
        if self.match(TT.ASSIGN):
            value = self.parse_expr()
        self.match(TT.SEMICOLON)
        return ast.LetDecl(name, type_ann, value, mutable, line)

    def parse_const_decl(self) -> ast.ConstDecl:
        line = self.cur().line
        self.expect_kw("const")
        name = self.expect(TT.IDENT).value
        type_ann = None
        if self.match(TT.COLON):
            type_ann = self.parse_type()
        self.expect(TT.ASSIGN)
        value = self.parse_expr()
        self.match(TT.SEMICOLON)
        return ast.ConstDecl(name, type_ann, value, line)

    def parse_type_alias(self) -> ast.TypeAlias:
        line = self.cur().line
        self.expect_kw("type")
        name = self.expect(TT.IDENT).value
        self.expect(TT.ASSIGN)
        target = self.parse_type()
        self.match(TT.SEMICOLON)
        return ast.TypeAlias(name, target, line)

    def parse_import(self) -> ast.ImportDecl:
        line = self.cur().line
        self.expect_kw("import")
        path = [self.expect(TT.IDENT).value]
        while self.match(TT.SLASH):
            path.append(self.expect(TT.IDENT).value)
        alias = None
        glob = False
        if self.match(TT.STAR):
            glob = True
        elif self.is_kw("as"):
            self.advance()
            alias = self.expect(TT.IDENT).value
        self.match(TT.SEMICOLON)
        return ast.ImportDecl(path, alias, glob, line)

    # ── Block & statements ────────────────────────────────────────────────────

    def parse_block(self) -> ast.Block:
        line = self.cur().line
        self.expect(TT.LBRACE)
        stmts = []
        while not self.check(TT.RBRACE) and not self.check(TT.EOF):
            stmt = self.parse_stmt()
            stmts.append(stmt)
        self.expect(TT.RBRACE)
        return ast.Block(stmts, line)

    def parse_stmt(self):
        tok = self.cur()

        if self.is_kw("let"):
            return self.parse_let_decl()
        if self.is_kw("const"):
            return self.parse_const_decl()
        if self.is_kw("return"):
            return self.parse_return()
        if self.is_kw("break"):
            self.advance()
            self.match(TT.SEMICOLON)
            return ast.BreakExpr(tok.line)
        if self.is_kw("continue"):
            self.advance()
            self.match(TT.SEMICOLON)
            return ast.ContinueExpr(tok.line)
        if self.is_kw("while"):
            return self.parse_while()
        if self.is_kw("for"):
            return self.parse_for()
        if self.is_kw("if"):
            node = self.parse_if()
            self.match(TT.SEMICOLON)
            return node
        if self.is_kw("match"):
            node = self.parse_match()
            self.match(TT.SEMICOLON)
            return node
        if self.check(TT.LBRACE):
            node = self.parse_block()
            return node

        expr = self.parse_expr()
        self.match(TT.SEMICOLON)
        return expr

    def parse_return(self) -> ast.ReturnExpr:
        line = self.cur().line
        self.expect_kw("return")
        value = None
        if not self.check(TT.SEMICOLON) and not self.check(TT.RBRACE):
            value = self.parse_expr()
        self.match(TT.SEMICOLON)
        return ast.ReturnExpr(value, line)

    def parse_while(self) -> ast.WhileExpr:
        line = self.cur().line
        self.expect_kw("while")
        cond = self.parse_expr()
        body = self.parse_block()
        return ast.WhileExpr(cond, body, line)

    def parse_for(self) -> ast.ForExpr:
        line = self.cur().line
        self.expect_kw("for")
        var = self.expect(TT.IDENT).value
        self.expect_kw("in")
        iterable = self.parse_expr()
        body = self.parse_block()
        return ast.ForExpr(var, iterable, body, line)

    def parse_if(self) -> ast.IfExpr:
        line = self.cur().line
        self.expect_kw("if")
        cond = self.parse_expr()
        then_block = self.parse_block()
        elif_clauses = []
        else_block = None

        while self.is_kw("elif"):
            self.advance()
            elif_cond = self.parse_expr()
            elif_block = self.parse_block()
            elif_clauses.append((elif_cond, elif_block))

        if self.is_kw("else"):
            self.advance()
            else_block = self.parse_block()

        return ast.IfExpr(cond, then_block, elif_clauses, else_block, line)

    def parse_match(self) -> ast.MatchExpr:
        line = self.cur().line
        self.expect_kw("match")
        subject = self.parse_expr()
        self.expect(TT.LBRACE)
        arms = []
        while not self.check(TT.RBRACE):
            arm_line = self.cur().line
            pattern = self.parse_pattern()
            self.expect(TT.FAT_ARROW)
            if self.check(TT.LBRACE):
                body = self.parse_block()
            elif self.is_kw("return") or self.is_kw("break") or self.is_kw("continue"):
                # Allow control-flow statements as single-expression arm bodies
                body = self.parse_stmt()
                self.match(TT.COMMA)
            else:
                body = self.parse_expr()
                self.match(TT.COMMA)
            arms.append(ast.MatchArm(pattern, body, arm_line))
        self.expect(TT.RBRACE)
        return ast.MatchExpr(subject, arms, line)

    def parse_pattern(self) -> object:
        tok = self.cur()

        if tok.type == TT.INT or tok.type == TT.STRING or tok.type == TT.BOOL:
            self.advance()
            return ast.LiteralPattern(tok.value, tok.line)

        if tok.type == TT.NULL:
            self.advance()
            return ast.LiteralPattern(None, tok.line)

        if tok.type == TT.IDENT:
            name = self.advance().value
            # Could be:
            #   Name            -> binding or bare enum
            #   Name.Variant    -> enum pattern
            #   Module.Name.Variant  -> qualified enum pattern (PathPattern)
            if self.match(TT.DOT):
                parts = [name, self.expect(TT.IDENT).value]
                # Collect additional dot-separated segments
                while self.match(TT.DOT):
                    parts.append(self.expect(TT.IDENT).value)
                bindings = []
                if self.match(TT.LPAREN):
                    if not self.check(TT.RPAREN):
                        bindings.append(self.expect(TT.IDENT).value)
                        while self.match(TT.COMMA):
                            bindings.append(self.expect(TT.IDENT).value)
                    self.expect(TT.RPAREN)
                if len(parts) == 2:
                    return ast.EnumPattern(parts[0], parts[1], bindings, tok.line)
                # Qualified path (e.g. module.EnumName.Variant)
                return ast.PathPattern(parts, bindings, tok.line)
            elif self.match(TT.LPAREN):
                # Enum without explicit enum name
                bindings = []
                if not self.check(TT.RPAREN):
                    bindings.append(self.expect(TT.IDENT).value)
                    while self.match(TT.COMMA):
                        bindings.append(self.expect(TT.IDENT).value)
                self.expect(TT.RPAREN)
                return ast.EnumPattern(None, name, bindings, tok.line)
            else:
                return ast.IdentPattern(name, tok.line)

        if tok.type == TT.KEYWORD and tok.value == "_":
            self.advance()
            return ast.WildcardPattern(tok.line)

        # Wildcard via _
        if tok.type == TT.IDENT and tok.value == "_":
            self.advance()
            return ast.WildcardPattern(tok.line)

        raise self.error(f"invalid pattern: {tok.type.name}({tok.value!r})")

    # ── Expressions ───────────────────────────────────────────────────────────

    def parse_expr(self):
        return self.parse_assign()

    def parse_assign(self):
        left = self.parse_range()
        assign_ops = {
            TT.ASSIGN: "=", TT.PLUS_EQ: "+=", TT.MINUS_EQ: "-=",
            TT.STAR_EQ: "*=", TT.SLASH_EQ: "/=", TT.PERCENT_EQ: "%=",
            TT.AMP_EQ: "&=", TT.PIPE_EQ: "|=", TT.CARET_EQ: "^=",
        }
        for tt, op in assign_ops.items():
            if self.match(tt):
                right = self.parse_assign()
                line = self.cur().line
                return ast.AssignExpr(left, op, right, getattr(left, "line", 0))
        return left

    def parse_range(self):
        left = self.parse_or()
        if self.match(TT.DOTDOT):
            line = getattr(left, "line", self.cur().line)
            inclusive = False
            if self.check(TT.ASSIGN):   # ..= for inclusive range
                self.advance()
                inclusive = True
            right = self.parse_or()
            return ast.RangeExpr(left, right, inclusive, line)
        return left

    def parse_or(self):
        left = self.parse_and()
        while self.match(TT.OR) or (self.is_kw("or") and self.advance()):
            right = self.parse_and()
            left = ast.BinaryOp("||", left, right, getattr(left, "line", 0))
        return left

    def parse_and(self):
        left = self.parse_equality()
        while self.match(TT.AND) or (self.is_kw("and") and self.advance()):
            right = self.parse_equality()
            left = ast.BinaryOp("&&", left, right, getattr(left, "line", 0))
        return left

    def parse_equality(self):
        left = self.parse_comparison()
        while True:
            if self.match(TT.EQ):
                right = self.parse_comparison()
                left = ast.BinaryOp("==", left, right, getattr(left, "line", 0))
            elif self.match(TT.NEQ):
                right = self.parse_comparison()
                left = ast.BinaryOp("!=", left, right, getattr(left, "line", 0))
            else:
                break
        return left

    def parse_comparison(self):
        left = self.parse_bitor()
        while True:
            for tt, op in [(TT.LT, "<"), (TT.GT, ">"), (TT.LE, "<="), (TT.GE, ">=")]:
                if self.match(tt):
                    right = self.parse_bitor()
                    left = ast.BinaryOp(op, left, right, getattr(left, "line", 0))
                    break
            else:
                break
        return left

    def parse_bitor(self):
        left = self.parse_bitxor()
        while self.match(TT.PIPE):
            right = self.parse_bitxor()
            left = ast.BinaryOp("|", left, right, getattr(left, "line", 0))
        return left

    def parse_bitxor(self):
        left = self.parse_bitand()
        while self.match(TT.CARET):
            right = self.parse_bitand()
            left = ast.BinaryOp("^", left, right, getattr(left, "line", 0))
        return left

    def parse_bitand(self):
        left = self.parse_shift()
        while self.match(TT.AMP):
            right = self.parse_shift()
            left = ast.BinaryOp("&", left, right, getattr(left, "line", 0))
        return left

    def parse_shift(self):
        left = self.parse_additive()
        while True:
            if self.match(TT.LSHIFT):
                right = self.parse_additive()
                left = ast.BinaryOp("<<", left, right, getattr(left, "line", 0))
            elif self.match(TT.RSHIFT):
                right = self.parse_additive()
                left = ast.BinaryOp(">>", left, right, getattr(left, "line", 0))
            else:
                break
        return left

    def parse_additive(self):
        left = self.parse_multiplicative()
        while True:
            if self.match(TT.PLUS):
                right = self.parse_multiplicative()
                left = ast.BinaryOp("+", left, right, getattr(left, "line", 0))
            elif self.match(TT.MINUS):
                right = self.parse_multiplicative()
                left = ast.BinaryOp("-", left, right, getattr(left, "line", 0))
            else:
                break
        return left

    def parse_multiplicative(self):
        left = self.parse_unary()
        while True:
            if self.match(TT.STAR):
                right = self.parse_unary()
                left = ast.BinaryOp("*", left, right, getattr(left, "line", 0))
            elif self.match(TT.SLASH):
                right = self.parse_unary()
                left = ast.BinaryOp("/", left, right, getattr(left, "line", 0))
            elif self.match(TT.PERCENT):
                right = self.parse_unary()
                left = ast.BinaryOp("%", left, right, getattr(left, "line", 0))
            else:
                break
        return left

    def parse_unary(self):
        tok = self.cur()
        if self.match(TT.NOT) or (self.is_kw("not") and self.advance()):
            operand = self.parse_unary()
            return ast.UnaryOp("!", operand, tok.line)
        if self.match(TT.MINUS):
            operand = self.parse_unary()
            return ast.UnaryOp("-", operand, tok.line)
        if self.match(TT.TILDE):
            operand = self.parse_unary()
            return ast.UnaryOp("~", operand, tok.line)
        if self.match(TT.AMP):
            operand = self.parse_unary()
            return ast.UnaryOp("&", operand, tok.line)
        if self.match(TT.STAR):
            operand = self.parse_unary()
            return ast.UnaryOp("*", operand, tok.line)
        return self.parse_postfix()

    def parse_postfix(self):
        node = self.parse_primary()
        while True:
            if self.match(TT.DOT):
                field_name = self.expect(TT.IDENT).value
                line = getattr(node, "line", 0)
                if self.match(TT.LPAREN):
                    args = self.parse_args()
                    self.expect(TT.RPAREN)
                    node = ast.MethodCall(node, field_name, args, line)
                else:
                    node = ast.FieldAccess(node, field_name, line)
            elif self.match(TT.LBRACKET):
                index = self.parse_expr()
                self.expect(TT.RBRACKET)
                node = ast.IndexExpr(node, index, getattr(node, "line", 0))
            elif self.match(TT.LPAREN):
                args = self.parse_args()
                self.expect(TT.RPAREN)
                node = ast.CallExpr(node, args, getattr(node, "line", 0))
            else:
                break
        return node

    def parse_args(self) -> list:
        args = []
        while not self.check(TT.RPAREN):
            args.append(self.parse_expr())
            if not self.match(TT.COMMA):
                break
        return args

    def parse_primary(self):
        tok = self.cur()

        if tok.type == TT.INT:
            self.advance()
            return ast.NumberLit(tok.value, tok.line)

        if tok.type == TT.FLOAT:
            self.advance()
            return ast.NumberLit(tok.value, tok.line)

        if tok.type == TT.STRING:
            self.advance()
            return ast.StringLit(tok.value, tok.line)

        if tok.type == TT.BOOL:
            self.advance()
            return ast.BoolLit(tok.value, tok.line)

        if tok.type == TT.NULL:
            self.advance()
            return ast.NullLit(tok.line)

        if tok.type == TT.IDENT:
            name = self.advance().value
            # Struct literal: Name { field: val, ... }
            # Heuristic: Name { IDENT : ...} or Name {} - the key is that the
            # token after '{' must be followed immediately by ':' (or '}'
            # for an empty struct).  This prevents match/if/block bodies from
            # being mistaken for struct literals.
            if self.check(TT.LBRACE):
                next1 = self.peek(1)   # first token inside the braces
                next2 = self.peek(2)   # second token inside the braces
                is_struct_lit = (
                    next1.type == TT.RBRACE  # empty struct: Name {}
                    or (next1.type == TT.IDENT and next2.type == TT.COLON)
                )
                if is_struct_lit:
                    self.expect(TT.LBRACE)
                    fields = []
                    while not self.check(TT.RBRACE):
                        fname = self.expect(TT.IDENT).value
                        self.expect(TT.COLON)
                        fval = self.parse_expr()
                        fields.append((fname, fval))
                        self.match(TT.COMMA)
                    self.expect(TT.RBRACE)
                    return ast.StructLit(name, fields, tok.line)
            return ast.Ident(name, tok.line)

        if tok.type == TT.LBRACKET:
            self.advance()
            elems = []
            while not self.check(TT.RBRACKET):
                elems.append(self.parse_expr())
                if not self.match(TT.COMMA):
                    break
            self.expect(TT.RBRACKET)
            return ast.ListLit(elems, tok.line)

        if tok.type == TT.LBRACE:
            self.advance()
            pairs = []
            while not self.check(TT.RBRACE):
                key = self.parse_expr()
                self.expect(TT.COLON)
                val = self.parse_expr()
                pairs.append((key, val))
                self.match(TT.COMMA)
            self.expect(TT.RBRACE)
            return ast.DictLit(pairs, tok.line)

        if tok.type == TT.LPAREN:
            self.advance()
            expr = self.parse_expr()
            self.expect(TT.RPAREN)
            return expr

        if self.is_kw("if"):
            return self.parse_if()

        if self.is_kw("match"):
            return self.parse_match()

        if self.is_kw("fn"):
            return self.parse_lambda()

        raise self.error(f"unexpected token {tok.type.name}({tok.value!r}) in expression")

    def parse_lambda(self) -> ast.LambdaExpr:
        line = self.cur().line
        self.expect_kw("fn")
        self.expect(TT.LPAREN)
        params = self.parse_params()
        self.expect(TT.RPAREN)
        ret_type = None
        if self.match(TT.ARROW):
            ret_type = self.parse_type()
        body = self.parse_block()
        return ast.LambdaExpr(params, ret_type, body, line)


def parse_source(source: str, filename: str = "<string>") -> ast.Program:
    lexer = Lexer(source, filename)
    tokens = lexer.tokenize()
    parser = Parser(tokens)
    return parser.parse_program()
