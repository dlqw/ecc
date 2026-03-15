"""
Eidos AST node definitions.
"""

from dataclasses import dataclass, field
from typing import Optional, Union


# ── Type annotations ──────────────────────────────────────────────────────────

@dataclass
class TypeName:
    name: str
    params: list = field(default_factory=list)   # generic params
    is_optional: bool = False                     # T?
    is_ptr: bool = False                          # *T (for interop)

    def __repr__(self):
        s = self.name
        if self.params:
            s += f"[{', '.join(repr(p) for p in self.params)}]"
        if self.is_optional:
            s += "?"
        return s


@dataclass
class ListTypeName:
    elem_type: "TypeAnnotation"

    def __repr__(self):
        return f"[{self.elem_type}]"


@dataclass
class DictTypeName:
    key_type: "TypeAnnotation"
    val_type: "TypeAnnotation"

    def __repr__(self):
        return f"{{{self.key_type}: {self.val_type}}}"


TypeAnnotation = Union[TypeName, ListTypeName, DictTypeName]


# ── Expressions ───────────────────────────────────────────────────────────────

@dataclass
class NumberLit:
    value: Union[int, float]
    line: int = 0

@dataclass
class StringLit:
    value: str
    line: int = 0

@dataclass
class BoolLit:
    value: bool
    line: int = 0

@dataclass
class NullLit:
    line: int = 0

@dataclass
class Ident:
    name: str
    line: int = 0

@dataclass
class ListLit:
    elements: list
    line: int = 0

@dataclass
class DictLit:
    pairs: list   # list of (key_expr, val_expr)
    line: int = 0

@dataclass
class StructLit:
    struct_name: str
    fields: list   # list of (field_name: str, value_expr)
    line: int = 0

@dataclass
class UnaryOp:
    op: str
    operand: object
    line: int = 0

@dataclass
class BinaryOp:
    op: str
    left: object
    right: object
    line: int = 0

@dataclass
class AssignExpr:
    target: object        # Ident, FieldAccess, or Index
    op: str               # "=", "+=", "-=", etc.
    value: object
    line: int = 0

@dataclass
class CallExpr:
    callee: object
    args: list
    line: int = 0

@dataclass
class MethodCall:
    obj: object
    method: str
    args: list
    line: int = 0

@dataclass
class FieldAccess:
    obj: object
    field: str
    line: int = 0

@dataclass
class IndexExpr:
    obj: object
    index: object
    line: int = 0

@dataclass
class RangeExpr:
    start: object
    end: object
    inclusive: bool = False
    line: int = 0

@dataclass
class IfExpr:
    condition: object
    then_block: "Block"
    elif_clauses: list    # list of (condition, Block)
    else_block: Optional["Block"]
    line: int = 0

@dataclass
class WhileExpr:
    condition: object
    body: "Block"
    line: int = 0

@dataclass
class ForExpr:
    var: str
    iterable: object
    body: "Block"
    line: int = 0

@dataclass
class MatchExpr:
    subject: object
    arms: list   # list of MatchArm
    line: int = 0

@dataclass
class MatchArm:
    pattern: object      # MatchPattern
    body: object         # expression or Block
    line: int = 0

@dataclass
class EnumPattern:
    enum_name: Optional[str]
    variant: str
    bindings: list    # list of str (variable names to bind)
    line: int = 0

@dataclass
class LiteralPattern:
    value: object
    line: int = 0

@dataclass
class WildcardPattern:
    line: int = 0

@dataclass
class IdentPattern:
    name: str
    line: int = 0

@dataclass
class RangePattern:
    start: object
    end: object
    line: int = 0

@dataclass
class PathPattern:
    """Pattern for a qualified name like Module.Enum.Variant resolved at match time."""
    path: list   # list of str segments, e.g. ["ast", "CTopDeclKind", "TOPDECL_FUNC"]
    bindings: list   # list of str (variable names to bind for enum payloads)
    line: int = 0

@dataclass
class ReturnExpr:
    value: Optional[object]
    line: int = 0

@dataclass
class BreakExpr:
    line: int = 0

@dataclass
class ContinueExpr:
    line: int = 0

@dataclass
class Block:
    stmts: list
    line: int = 0

@dataclass
class LambdaExpr:
    params: list     # list of (name: str, type: Optional[TypeAnnotation])
    ret_type: Optional[TypeAnnotation]
    body: "Block"
    line: int = 0


# ── Statements / Declarations ─────────────────────────────────────────────────

@dataclass
class LetDecl:
    name: str
    type_ann: Optional[TypeAnnotation]
    value: Optional[object]
    mutable: bool = True
    line: int = 0

@dataclass
class ConstDecl:
    name: str
    type_ann: Optional[TypeAnnotation]
    value: object
    line: int = 0

@dataclass
class TypeAlias:
    name: str
    target: TypeAnnotation
    line: int = 0

@dataclass
class Param:
    name: str
    type_ann: Optional[TypeAnnotation]
    default: Optional[object] = None
    is_self: bool = False
    line: int = 0

@dataclass
class FuncDecl:
    name: str
    params: list         # list of Param
    ret_type: Optional[TypeAnnotation]
    body: Optional["Block"]   # None for extern declarations
    is_pub: bool = False
    is_extern: bool = False
    line: int = 0

@dataclass
class StructDecl:
    name: str
    fields: list         # list of (name: str, type: TypeAnnotation)
    is_pub: bool = False
    line: int = 0

@dataclass
class EnumDecl:
    name: str
    variants: list       # list of EnumVariant
    is_pub: bool = False
    line: int = 0

@dataclass
class EnumVariant:
    name: str
    fields: list         # list of TypeAnnotation (tuple-style) or [] if unit
    line: int = 0

@dataclass
class ImplBlock:
    type_name: str
    methods: list        # list of FuncDecl
    line: int = 0

@dataclass
class ImportDecl:
    path: list           # e.g. ["std", "io"]
    alias: Optional[str]
    glob: bool = False   # True for "import mod *" (bring all names into scope)
    line: int = 0

@dataclass
class Program:
    decls: list
