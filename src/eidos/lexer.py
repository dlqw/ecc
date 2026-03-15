"""
Eidos Lexer - tokenizes Eidos source (.ed) files.
"""

import re
from enum import Enum, auto


class TT(Enum):
    """Token types."""
    # Literals
    INT = auto()
    FLOAT = auto()
    STRING = auto()
    BOOL = auto()
    NULL = auto()

    # Identifiers and keywords
    IDENT = auto()
    KEYWORD = auto()

    # Operators
    PLUS = auto()        # +
    MINUS = auto()       # -
    STAR = auto()        # *
    SLASH = auto()       # /
    PERCENT = auto()     # %
    AMP = auto()         # &
    PIPE = auto()        # |
    CARET = auto()       # ^
    TILDE = auto()       # ~
    LSHIFT = auto()      # <<
    RSHIFT = auto()      # >>
    EQ = auto()          # ==
    NEQ = auto()         # !=
    LT = auto()          # <
    GT = auto()          # >
    LE = auto()          # <=
    GE = auto()          # >=
    AND = auto()         # &&
    OR = auto()          # ||
    NOT = auto()         # !
    ASSIGN = auto()      # =
    PLUS_EQ = auto()     # +=
    MINUS_EQ = auto()    # -=
    STAR_EQ = auto()     # *=
    SLASH_EQ = auto()    # /=
    PERCENT_EQ = auto()  # %=
    AMP_EQ = auto()      # &=
    PIPE_EQ = auto()     # |=
    CARET_EQ = auto()    # ^=

    # Punctuation
    LPAREN = auto()      # (
    RPAREN = auto()      # )
    LBRACE = auto()      # {
    RBRACE = auto()      # }
    LBRACKET = auto()    # [
    RBRACKET = auto()    # ]
    COMMA = auto()       # ,
    SEMICOLON = auto()   # ;
    COLON = auto()       # :
    DOT = auto()         # .
    DOTDOT = auto()      # ..
    ARROW = auto()       # ->
    FAT_ARROW = auto()   # =>
    HASH = auto()        # #

    EOF = auto()


KEYWORDS = {
    "fn", "struct", "enum", "impl", "let", "const", "mut",
    "if", "elif", "else", "while", "for", "in", "return",
    "true", "false", "null", "match", "import", "type",
    "break", "continue", "self", "new", "and", "or", "not",
    "pub", "extern", "as",
}


class Token:
    __slots__ = ("type", "value", "line", "col")

    def __init__(self, type_: TT, value, line: int, col: int):
        self.type = type_
        self.value = value
        self.line = line
        self.col = col

    def __repr__(self):
        return f"Token({self.type.name}, {self.value!r}, {self.line}:{self.col})"


class LexError(Exception):
    def __init__(self, msg: str, line: int, col: int):
        super().__init__(f"LexError at {line}:{col}: {msg}")
        self.line = line
        self.col = col


class Lexer:
    def __init__(self, source: str, filename: str = "<string>"):
        self.source = source
        self.filename = filename
        self.pos = 0
        self.line = 1
        self.col = 1
        self.tokens: list[Token] = []

    def error(self, msg: str) -> LexError:
        return LexError(msg, self.line, self.col)

    def peek(self, offset: int = 0) -> str:
        idx = self.pos + offset
        if idx < len(self.source):
            return self.source[idx]
        return "\0"

    def advance(self) -> str:
        ch = self.source[self.pos]
        self.pos += 1
        if ch == "\n":
            self.line += 1
            self.col = 1
        else:
            self.col += 1
        return ch

    def skip_whitespace_and_comments(self):
        while self.pos < len(self.source):
            ch = self.peek()
            if ch in " \t\r\n":
                self.advance()
            elif ch == "/" and self.peek(1) == "/":
                # Line comment
                while self.pos < len(self.source) and self.peek() != "\n":
                    self.advance()
            elif ch == "/" and self.peek(1) == "*":
                # Block comment
                self.advance()
                self.advance()
                while self.pos < len(self.source):
                    if self.peek() == "*" and self.peek(1) == "/":
                        self.advance()
                        self.advance()
                        break
                    self.advance()
                else:
                    raise self.error("unterminated block comment")
            else:
                break

    def read_string(self) -> Token:
        line, col = self.line, self.col
        self.advance()  # consume opening quote
        buf = []
        while self.pos < len(self.source):
            ch = self.peek()
            if ch == '"':
                self.advance()
                return Token(TT.STRING, "".join(buf), line, col)
            elif ch == "\\":
                self.advance()
                esc = self.advance()
                escape_map = {
                    "n": "\n", "t": "\t", "r": "\r",
                    "\\": "\\", '"': '"', "'": "'",
                    "0": "\0", "a": "\a", "b": "\b",
                    "f": "\f", "v": "\v",
                }
                if esc == "x":
                    # Hex escape: \xNN
                    hex_buf = []
                    while len(hex_buf) < 2 and self.peek() in "0123456789abcdefABCDEF":
                        hex_buf.append(self.advance())
                    if not hex_buf:
                        raise self.error("invalid hex escape sequence \\x")
                    buf.append(chr(int("".join(hex_buf), 16)))
                elif esc in escape_map:
                    buf.append(escape_map[esc])
                else:
                    raise self.error(f"unknown escape sequence \\{esc}")
            elif ch == "\n":
                raise self.error("unterminated string literal")
            else:
                buf.append(self.advance())
        raise self.error("unterminated string literal")

    def read_number(self) -> Token:
        line, col = self.line, self.col
        buf = []
        is_float = False
        if self.peek() == "0" and self.peek(1) in ("x", "X"):
            buf.append(self.advance())
            buf.append(self.advance())
            while self.peek() in "0123456789abcdefABCDEF_":
                ch = self.advance()
                if ch != "_":
                    buf.append(ch)
            return Token(TT.INT, int("".join(buf), 16), line, col)

        while self.peek().isdigit() or self.peek() == "_":
            ch = self.advance()
            if ch != "_":
                buf.append(ch)

        if self.peek() == "." and self.peek(1).isdigit():
            is_float = True
            buf.append(self.advance())
            while self.peek().isdigit() or self.peek() == "_":
                ch = self.advance()
                if ch != "_":
                    buf.append(ch)

        if self.peek() in ("e", "E"):
            is_float = True
            buf.append(self.advance())
            if self.peek() in ("+", "-"):
                buf.append(self.advance())
            while self.peek().isdigit():
                buf.append(self.advance())

        text = "".join(buf)
        if is_float:
            return Token(TT.FLOAT, float(text), line, col)
        else:
            return Token(TT.INT, int(text), line, col)

    def tokenize(self) -> list[Token]:
        tokens = []
        while True:
            self.skip_whitespace_and_comments()
            if self.pos >= len(self.source):
                tokens.append(Token(TT.EOF, None, self.line, self.col))
                break

            line, col = self.line, self.col
            ch = self.peek()

            if ch == '"':
                tokens.append(self.read_string())
            elif ch.isdigit():
                tokens.append(self.read_number())
            elif ch.isalpha() or ch == "_":
                buf = []
                while self.peek().isalnum() or self.peek() == "_":
                    buf.append(self.advance())
                word = "".join(buf)
                if word == "true":
                    tokens.append(Token(TT.BOOL, True, line, col))
                elif word == "false":
                    tokens.append(Token(TT.BOOL, False, line, col))
                elif word == "null":
                    tokens.append(Token(TT.NULL, None, line, col))
                elif word in KEYWORDS:
                    tokens.append(Token(TT.KEYWORD, word, line, col))
                else:
                    tokens.append(Token(TT.IDENT, word, line, col))
            else:
                # Multi-char operators
                self.advance()
                ch2 = self.peek()

                if ch == "=" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.EQ, "==", line, col))
                elif ch == "!" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.NEQ, "!=", line, col))
                elif ch == "<" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.LE, "<=", line, col))
                elif ch == ">" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.GE, ">=", line, col))
                elif ch == "<" and ch2 == "<":
                    self.advance()
                    tokens.append(Token(TT.LSHIFT, "<<", line, col))
                elif ch == ">" and ch2 == ">":
                    self.advance()
                    tokens.append(Token(TT.RSHIFT, ">>", line, col))
                elif ch == "&" and ch2 == "&":
                    self.advance()
                    tokens.append(Token(TT.AND, "&&", line, col))
                elif ch == "|" and ch2 == "|":
                    self.advance()
                    tokens.append(Token(TT.OR, "||", line, col))
                elif ch == "-" and ch2 == ">":
                    self.advance()
                    tokens.append(Token(TT.ARROW, "->", line, col))
                elif ch == "=" and ch2 == ">":
                    self.advance()
                    tokens.append(Token(TT.FAT_ARROW, "=>", line, col))
                elif ch == "." and ch2 == ".":
                    self.advance()
                    tokens.append(Token(TT.DOTDOT, "..", line, col))
                elif ch == "+" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.PLUS_EQ, "+=", line, col))
                elif ch == "-" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.MINUS_EQ, "-=", line, col))
                elif ch == "*" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.STAR_EQ, "*=", line, col))
                elif ch == "/" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.SLASH_EQ, "/=", line, col))
                elif ch == "%" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.PERCENT_EQ, "%=", line, col))
                elif ch == "&" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.AMP_EQ, "&=", line, col))
                elif ch == "|" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.PIPE_EQ, "|=", line, col))
                elif ch == "^" and ch2 == "=":
                    self.advance()
                    tokens.append(Token(TT.CARET_EQ, "^=", line, col))
                else:
                    single_map = {
                        "+": TT.PLUS, "-": TT.MINUS, "*": TT.STAR,
                        "/": TT.SLASH, "%": TT.PERCENT, "&": TT.AMP,
                        "|": TT.PIPE, "^": TT.CARET, "~": TT.TILDE,
                        "<": TT.LT, ">": TT.GT, "=": TT.ASSIGN,
                        "!": TT.NOT, "(": TT.LPAREN, ")": TT.RPAREN,
                        "{": TT.LBRACE, "}": TT.RBRACE,
                        "[": TT.LBRACKET, "]": TT.RBRACKET,
                        ",": TT.COMMA, ";": TT.SEMICOLON,
                        ":": TT.COLON, ".": TT.DOT, "#": TT.HASH,
                    }
                    if ch in single_map:
                        tokens.append(Token(single_map[ch], ch, line, col))
                    else:
                        raise self.error(f"unexpected character {ch!r}")

        return tokens
