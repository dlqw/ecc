"""
Eidos Evaluator - tree-walking interpreter for the Eidos language.
"""

import os
import sys
from typing import Optional

from . import ast_nodes as ast
from .stdlib import (
    EidosError, ReturnSignal, BreakSignal, ContinueSignal,
    EidosList, EidosDict, EidosStruct, EidosEnum,
    EidosFunction, EidosBuiltin, EidosModule, EidosRange,
    STDLIB_MODULES, STDLIB_BUILTINS,
)


class Environment:
    """Variable binding environment with lexical scoping."""

    def __init__(self, parent: Optional["Environment"] = None):
        self.bindings: dict = {}
        self.parent = parent

    def get(self, name: str):
        if name in self.bindings:
            return self.bindings[name]
        if self.parent:
            return self.parent.get(name)
        raise EidosError(f"undefined variable {name!r}")

    def set(self, name: str, value):
        """Set an existing variable (search up scope chain)."""
        if name in self.bindings:
            self.bindings[name] = value
            return
        if self.parent:
            self.parent.set(name, value)
            return
        raise EidosError(f"undefined variable {name!r}")

    def define(self, name: str, value):
        """Define a new variable in the current scope."""
        self.bindings[name] = value

    def child(self) -> "Environment":
        return Environment(self)


class Evaluator:
    def __init__(self, module_search_path: Optional[list[str]] = None):
        self.global_env = Environment()
        self.module_search_path = module_search_path or []
        self.loaded_modules: dict[str, EidosModule] = {}
        self._setup_globals()

        # Registry of struct and enum types
        self.struct_defs: dict[str, ast.StructDecl] = {}
        self.enum_defs: dict[str, ast.EnumDecl] = {}
        self.impl_methods: dict[str, dict[str, EidosFunction]] = {}

    def _setup_globals(self):
        for name, val in STDLIB_BUILTINS.items():
            self.global_env.define(name, val)

    # ── Module loading ────────────────────────────────────────────────────────

    def load_module(self, path: list[str], alias: Optional[str],
                    glob: bool = False) -> EidosModule:
        module_name = "/".join(path)
        module_key = module_name

        if module_key in self.loaded_modules:
            mod = self.loaded_modules[module_key]
        elif path[0] == "std" and len(path) > 1:
            stdlib_name = path[1]
            if stdlib_name in STDLIB_MODULES:
                mod = STDLIB_MODULES[stdlib_name]
            else:
                raise EidosError(f"unknown stdlib module: std/{stdlib_name}")
        else:
            # Search for .ed file
            mod = self._load_file_module(path)

        self.loaded_modules[module_key] = mod
        if glob:
            # Glob import: bring all module members directly into scope
            for name, val in mod.members.items():
                self.global_env.define(name, val)
        else:
            bound_name = alias if alias else path[-1]
            self.global_env.define(bound_name, mod)
        return mod

    def _load_file_module(self, path: list[str]) -> EidosModule:
        from .parser import parse_source
        filename = os.path.join(*path) + ".ed"
        for search_dir in self.module_search_path:
            full_path = os.path.join(search_dir, filename)
            if os.path.exists(full_path):
                with open(full_path, "r", encoding="utf-8") as f:
                    source = f.read()
                program = parse_source(source, full_path)
                # Evaluate the module in a fresh env
                mod_eval = Evaluator(self.module_search_path)
                mod_eval.eval_program(program)
                # Export public names
                members = {k: v for k, v in mod_eval.global_env.bindings.items()}
                return EidosModule(path[-1], members)
        raise EidosError(f"module not found: {'/'.join(path)}")

    # ── Program evaluation ────────────────────────────────────────────────────

    def eval_program(self, program: ast.Program):
        # First pass: collect all struct/enum/function definitions
        for decl in program.decls:
            if isinstance(decl, ast.StructDecl):
                self.struct_defs[decl.name] = decl
                self._register_struct_constructor(decl)
            elif isinstance(decl, ast.EnumDecl):
                self.enum_defs[decl.name] = decl
                self._register_enum_constructors(decl)
            elif isinstance(decl, ast.ImplBlock):
                self._register_impl(decl)
            elif isinstance(decl, ast.FuncDecl):
                func = EidosFunction(
                    decl.name, decl.params, decl.body,
                    self.global_env, False
                )
                self.global_env.define(decl.name, func)
            elif isinstance(decl, ast.TypeAlias):
                pass  # type aliases are just for documentation in interpreter
            elif isinstance(decl, ast.ImportDecl):
                self.load_module(decl.path, decl.alias, glob=decl.glob)

        # Second pass: execute top-level statements
        for decl in program.decls:
            if isinstance(decl, (ast.LetDecl, ast.ConstDecl)):
                self.eval_node(decl, self.global_env)

        # Call main() if it exists
        if "main" in self.global_env.bindings:
            main_fn = self.global_env.bindings["main"]
            if isinstance(main_fn, EidosFunction):
                try:
                    self.call_function(main_fn, [], self.global_env)
                except ReturnSignal:
                    pass

    def _register_struct_constructor(self, decl: ast.StructDecl):
        """Register a constructor function for a struct type."""
        struct_name = decl.name
        struct_fields = [(fname, ftype) for fname, ftype in decl.fields]

        def constructor(**kwargs):
            fields = {}
            for fname, _ in struct_fields:
                if fname in kwargs:
                    fields[fname] = kwargs[fname]
                else:
                    fields[fname] = None
            return EidosStruct(struct_name, fields)

        # Register as callable with field names
        self.global_env.define(struct_name, EidosBuiltin(
            struct_name,
            lambda *args, _sname=struct_name, _sfields=struct_fields: EidosStruct(
                _sname,
                {fname: (args[i] if i < len(args) else None)
                 for i, (fname, _) in enumerate(_sfields)}
            )
        ))

    def _register_enum_constructors(self, decl: ast.EnumDecl):
        """Register constructor functions for enum variants."""
        enum_name = decl.name
        enum_ns = {}
        for variant in decl.variants:
            vname = variant.name
            if variant.fields:
                def make_constructor(en=enum_name, vn=vname):
                    def ctor(*args):
                        return EidosEnum(en, vn, list(args))
                    return EidosBuiltin(f"{en}.{vn}", ctor)
                enum_ns[vname] = make_constructor()
            else:
                enum_ns[vname] = EidosEnum(enum_name, vname, [])

        # Create a module-like namespace for the enum
        enum_mod = EidosModule(enum_name, enum_ns)
        self.global_env.define(enum_name, enum_mod)

    def _register_impl(self, decl: ast.ImplBlock):
        """Register methods from an impl block."""
        type_name = decl.type_name
        if type_name not in self.impl_methods:
            self.impl_methods[type_name] = {}

        for method in decl.methods:
            func = EidosFunction(
                method.name, method.params, method.body,
                self.global_env, True
            )
            self.impl_methods[type_name][method.name] = func

    # ── Node evaluation ───────────────────────────────────────────────────────

    def eval_node(self, node, env: Environment):
        match type(node).__name__:
            # Literals
            case "NumberLit":
                return node.value
            case "StringLit":
                return node.value
            case "BoolLit":
                return node.value
            case "NullLit":
                return None

            # Variables
            case "Ident":
                return env.get(node.name)

            # Collections
            case "ListLit":
                items = [self.eval_node(e, env) for e in node.elements]
                return EidosList(items)
            case "DictLit":
                d = EidosDict()
                for k, v in node.pairs:
                    d.data[self.eval_node(k, env)] = self.eval_node(v, env)
                return d
            case "StructLit":
                fields = {fname: self.eval_node(fval, env) for fname, fval in node.fields}
                return EidosStruct(node.struct_name, fields)

            # Operators
            case "UnaryOp":
                return self.eval_unary(node, env)
            case "BinaryOp":
                return self.eval_binary(node, env)
            case "AssignExpr":
                return self.eval_assign(node, env)

            # Calls
            case "CallExpr":
                return self.eval_call(node, env)
            case "MethodCall":
                return self.eval_method_call(node, env)

            # Access
            case "FieldAccess":
                return self.eval_field_access(node, env)
            case "IndexExpr":
                return self.eval_index(node, env)

            # Range
            case "RangeExpr":
                start = self.eval_node(node.start, env)
                end = self.eval_node(node.end, env)
                return EidosRange(int(start), int(end), node.inclusive)

            # Control flow
            case "IfExpr":
                return self.eval_if(node, env)
            case "WhileExpr":
                return self.eval_while(node, env)
            case "ForExpr":
                return self.eval_for(node, env)
            case "MatchExpr":
                return self.eval_match(node, env)
            case "Block":
                return self.eval_block(node, env)
            case "ReturnExpr":
                value = self.eval_node(node.value, env) if node.value is not None else None
                raise ReturnSignal(value)
            case "BreakExpr":
                raise BreakSignal()
            case "ContinueExpr":
                raise ContinueSignal()

            # Declarations
            case "LetDecl":
                return self.eval_let(node, env)
            case "ConstDecl":
                return self.eval_const(node, env)
            case "FuncDecl":
                func = EidosFunction(node.name, node.params, node.body, env, False)
                env.define(node.name, func)
                return func
            case "LambdaExpr":
                return EidosFunction("<lambda>", node.params, node.body, env, False)

            case _:
                raise EidosError(f"unknown node type: {type(node).__name__}")

    def eval_unary(self, node: ast.UnaryOp, env: Environment):
        val = self.eval_node(node.operand, env)
        match node.op:
            case "!":
                return not val
            case "-":
                return -val
            case "~":
                return ~int(val)
            case "&":
                # address-of: not meaningful in interpreter, return value
                return val
            case "*":
                # dereference: not meaningful in interpreter, return value
                return val
            case _:
                raise EidosError(f"unknown unary op: {node.op}")

    def eval_binary(self, node: ast.BinaryOp, env: Environment):
        # Short-circuit for && and ||
        if node.op == "&&":
            left = self.eval_node(node.left, env)
            if not left:
                return False
            return bool(self.eval_node(node.right, env))
        if node.op == "||":
            left = self.eval_node(node.left, env)
            if left:
                return True
            return bool(self.eval_node(node.right, env))

        left = self.eval_node(node.left, env)
        right = self.eval_node(node.right, env)

        match node.op:
            case "+":
                if isinstance(left, EidosList) and isinstance(right, EidosList):
                    return EidosList(left.items + right.items)
                if isinstance(left, str) or isinstance(right, str):
                    return str(left) + str(right)
                return left + right
            case "-": return left - right
            case "*": return left * right
            case "/":
                if isinstance(left, int) and isinstance(right, int):
                    if right == 0:
                        raise EidosError("division by zero")
                    return left // right
                return left / right
            case "%":
                if right == 0:
                    raise EidosError("modulo by zero")
                return left % right
            case "&": return int(left) & int(right)
            case "|": return int(left) | int(right)
            case "^": return int(left) ^ int(right)
            case "<<": return int(left) << int(right)
            case ">>": return int(left) >> int(right)
            case "==": return left == right
            case "!=": return left != right
            case "<":  return left < right
            case ">":  return left > right
            case "<=": return left <= right
            case ">=": return left >= right
            case _:
                raise EidosError(f"unknown binary op: {node.op}")

    def eval_assign(self, node: ast.AssignExpr, env: Environment):
        value = self.eval_node(node.value, env)

        # Compute compound assignment value
        if node.op != "=":
            current = self.eval_lvalue_get(node.target, env)
            op = node.op[:-1]  # strip '='
            node_for_op = ast.BinaryOp(op, ast.NumberLit(0), ast.NumberLit(0))
            # Evaluate compound
            fake = ast.BinaryOp(op, ast.NumberLit(0), ast.NumberLit(0))
            match op:
                case "+": value = current + value if not isinstance(current, EidosList) else EidosList(current.items + (value.items if isinstance(value, EidosList) else [value]))
                case "-": value = current - value
                case "*": value = current * value
                case "/": value = current // value if isinstance(current, int) and isinstance(value, int) else current / value
                case "%": value = current % value
                case "&": value = int(current) & int(value)
                case "|": value = int(current) | int(value)
                case "^": value = int(current) ^ int(value)
                case _:   raise EidosError(f"unknown compound assign op: {node.op}")

        self.eval_lvalue_set(node.target, env, value)
        return value

    def eval_lvalue_get(self, target, env: Environment):
        if isinstance(target, ast.Ident):
            return env.get(target.name)
        if isinstance(target, ast.FieldAccess):
            obj = self.eval_node(target.obj, env)
            if isinstance(obj, EidosStruct):
                return obj.get_field(target.field)
            raise EidosError(f"cannot get field of {type(obj).__name__}")
        if isinstance(target, ast.IndexExpr):
            obj = self.eval_node(target.obj, env)
            idx = self.eval_node(target.index, env)
            if isinstance(obj, EidosList):
                return obj.items[int(idx)]
            if isinstance(obj, EidosDict):
                return obj.data.get(idx)
            raise EidosError(f"cannot index {type(obj).__name__}")
        raise EidosError(f"invalid lvalue: {type(target).__name__}")

    def eval_lvalue_set(self, target, env: Environment, value):
        if isinstance(target, ast.Ident):
            try:
                env.set(target.name, value)
            except EidosError:
                env.define(target.name, value)
            return
        if isinstance(target, ast.FieldAccess):
            obj = self.eval_node(target.obj, env)
            if isinstance(obj, EidosStruct):
                obj.set_field(target.field, value)
                return
            raise EidosError(f"cannot set field of {type(obj).__name__}")
        if isinstance(target, ast.IndexExpr):
            obj = self.eval_node(target.obj, env)
            idx = self.eval_node(target.index, env)
            if isinstance(obj, EidosList):
                obj.items[int(idx)] = value
                return
            if isinstance(obj, EidosDict):
                obj.data[idx] = value
                return
            raise EidosError(f"cannot index-assign {type(obj).__name__}")
        raise EidosError(f"invalid lvalue: {type(target).__name__}")

    def eval_call(self, node: ast.CallExpr, env: Environment):
        callee = self.eval_node(node.callee, env)
        args = [self.eval_node(a, env) for a in node.args]
        return self.call_value(callee, args, env)

    def call_value(self, callee, args: list, env: Environment):
        if isinstance(callee, EidosBuiltin):
            return callee.func(*args)
        if isinstance(callee, EidosFunction):
            return self.call_function(callee, args, env)
        if isinstance(callee, EidosModule):
            # Module used as constructor? Shouldn't happen normally
            raise EidosError(f"cannot call module {callee.name!r}")
        if callable(callee):
            return callee(*args)
        raise EidosError(f"cannot call value of type {type(callee).__name__}")

    def call_function(self, func: EidosFunction, args: list, call_env: Environment):
        if func.body is None:
            raise EidosError(f"function {func.name!r} has no body (extern)")

        fn_env = func.closure_env.child()

        # Bind parameters
        params = func.params
        for i, param in enumerate(params):
            if param.is_self:
                continue  # self is pre-bound
            if i < len(args):
                fn_env.define(param.name, args[i])
            elif param.default is not None:
                fn_env.define(param.name, self.eval_node(param.default, fn_env))
            else:
                fn_env.define(param.name, None)

        try:
            return self.eval_block(func.body, fn_env)
        except ReturnSignal as r:
            return r.value

    def eval_method_call(self, node: ast.MethodCall, env: Environment):
        obj = self.eval_node(node.obj, env)
        args = [self.eval_node(a, env) for a in node.args]
        method_name = node.method

        # Module member access
        if isinstance(obj, EidosModule):
            member = obj.members.get(method_name)
            if member is None:
                raise EidosError(f"module {obj.name!r} has no member {method_name!r}")
            return self.call_value(member, args, env)

        # Struct method lookup
        if isinstance(obj, EidosStruct):
            type_name = obj.type_name
            if type_name in self.impl_methods and method_name in self.impl_methods[type_name]:
                method = self.impl_methods[type_name][method_name]
                # Inject self
                fn_env = method.closure_env.child()
                fn_env.define("self", obj)
                params = [p for p in method.params if not p.is_self]
                for i, param in enumerate(params):
                    fn_env.define(param.name, args[i] if i < len(args) else None)
                try:
                    return self.eval_block(method.body, fn_env)
                except ReturnSignal as r:
                    return r.value

            # Built-in struct methods
            match method_name:
                case _:
                    raise EidosError(f"struct {type_name!r} has no method {method_name!r}")

        # List methods
        if isinstance(obj, EidosList):
            match method_name:
                case "push":
                    obj.items.append(args[0])
                    return None
                case "pop":
                    return obj.items.pop()
                case "len":
                    return len(obj.items)
                case "get":
                    return obj.items[int(args[0])]
                case "set":
                    obj.items[int(args[0])] = args[1]
                    return None
                case "remove":
                    return obj.items.pop(int(args[0]))
                case "insert":
                    obj.items.insert(int(args[0]), args[1])
                    return None
                case "contains":
                    return args[0] in obj.items
                case "extend":
                    other = args[0]
                    obj.items.extend(other.items if isinstance(other, EidosList) else list(other))
                    return None
                case "reverse":
                    return EidosList(list(reversed(obj.items)))
                case "sort":
                    return EidosList(sorted(obj.items))
                case "clone":
                    return EidosList(list(obj.items))
                case "join":
                    sep = str(args[0]) if args else ""
                    return sep.join(str(x) for x in obj.items)
                case "first":
                    return obj.items[0] if obj.items else None
                case "last":
                    return obj.items[-1] if obj.items else None
                case "slice":
                    start = int(args[0]) if args else 0
                    end = int(args[1]) if len(args) > 1 else len(obj.items)
                    return EidosList(obj.items[start:end])
                case "map":
                    fn = args[0]
                    return EidosList([self.call_value(fn, [x], env) for x in obj.items])
                case "filter":
                    fn = args[0]
                    return EidosList([x for x in obj.items if self.call_value(fn, [x], env)])
                case "reduce":
                    fn = args[0]
                    acc = args[1] if len(args) > 1 else obj.items[0]
                    start_idx = 0 if len(args) > 1 else 1
                    for item in obj.items[start_idx:]:
                        acc = self.call_value(fn, [acc, item], env)
                    return acc
                case "find":
                    fn = args[0]
                    for item in obj.items:
                        if self.call_value(fn, [item], env):
                            return item
                    return None
                case _:
                    raise EidosError(f"list has no method {method_name!r}")

        # Dict methods
        if isinstance(obj, EidosDict):
            match method_name:
                case "get":
                    return obj.data.get(args[0])
                case "set":
                    obj.data[args[0]] = args[1]
                    return None
                case "has":
                    return args[0] in obj.data
                case "remove":
                    return obj.data.pop(args[0], None)
                case "keys":
                    return EidosList(list(obj.data.keys()))
                case "values":
                    return EidosList(list(obj.data.values()))
                case "len":
                    return len(obj.data)
                case _:
                    raise EidosError(f"dict has no method {method_name!r}")

        # String methods
        if isinstance(obj, str):
            match method_name:
                case "len":
                    return len(obj)
                case "chars":
                    return EidosList(list(obj))
                case "split":
                    sep = str(args[0]) if args else None
                    return EidosList(obj.split(sep) if sep else obj.split())
                case "trim":
                    return obj.strip()
                case "starts_with":
                    return obj.startswith(str(args[0]))
                case "ends_with":
                    return obj.endswith(str(args[0]))
                case "contains":
                    return str(args[0]) in obj
                case "replace":
                    return obj.replace(str(args[0]), str(args[1]))
                case "to_upper":
                    return obj.upper()
                case "to_lower":
                    return obj.lower()
                case "parse_int":
                    return int(obj)
                case "substr":
                    start = int(args[0]) if args else 0
                    end = int(args[1]) if len(args) > 1 else len(obj)
                    return obj[start:end]
                case "index_of":
                    return obj.find(str(args[0]))
                case "is_digit":
                    return obj.isdigit()
                case "is_alpha":
                    return obj.isalpha()
                case "is_alnum":
                    return obj.isalnum()
                case "is_empty":
                    return len(obj) == 0
                case "char_at":
                    idx = int(args[0])
                    if 0 <= idx < len(obj):
                        return obj[idx]
                    return None
                case _:
                    raise EidosError(f"string has no method {method_name!r}")

        # Enum methods
        if isinstance(obj, EidosEnum):
            match method_name:
                case "variant":
                    return obj.variant
                case "values":
                    return EidosList(obj.values)
                case _:
                    raise EidosError(f"enum has no method {method_name!r}")

        raise EidosError(f"value of type {type(obj).__name__} has no method {method_name!r}")

    def eval_field_access(self, node: ast.FieldAccess, env: Environment):
        obj = self.eval_node(node.obj, env)

        if isinstance(obj, EidosStruct):
            return obj.get_field(node.field)

        if isinstance(obj, EidosModule):
            member = obj.members.get(node.field)
            if member is None:
                raise EidosError(f"module {obj.name!r} has no member {node.field!r}")
            return member

        if isinstance(obj, EidosEnum):
            match node.field:
                case "variant":
                    return obj.variant
                case "values":
                    return EidosList(obj.values)
                case _:
                    raise EidosError(f"enum has no field {node.field!r}")

        if isinstance(obj, EidosList):
            if node.field == "len":
                return len(obj.items)
            raise EidosError(f"list has no field {node.field!r}")

        if isinstance(obj, str):
            if node.field == "len":
                return len(obj)
            raise EidosError(f"string has no field {node.field!r}")

        raise EidosError(f"value of type {type(obj).__name__} has no field {node.field!r}")

    def eval_index(self, node: ast.IndexExpr, env: Environment):
        obj = self.eval_node(node.obj, env)
        idx = self.eval_node(node.index, env)

        if isinstance(obj, EidosList):
            i = int(idx)
            if not (0 <= i < len(obj.items)):
                raise EidosError(f"index {i} out of range (len={len(obj.items)})")
            return obj.items[i]

        if isinstance(obj, EidosDict):
            return obj.data.get(idx)

        if isinstance(obj, str):
            i = int(idx)
            if not (0 <= i < len(obj)):
                raise EidosError(f"string index {i} out of range")
            return obj[i]

        raise EidosError(f"cannot index value of type {type(obj).__name__}")

    def eval_if(self, node: ast.IfExpr, env: Environment):
        cond = self.eval_node(node.condition, env)
        if cond:
            return self.eval_block(node.then_block, env)

        for elif_cond, elif_block in node.elif_clauses:
            if self.eval_node(elif_cond, env):
                return self.eval_block(elif_block, env)

        if node.else_block:
            return self.eval_block(node.else_block, env)

        return None

    def eval_while(self, node: ast.WhileExpr, env: Environment):
        while True:
            cond = self.eval_node(node.condition, env)
            if not cond:
                break
            try:
                self.eval_block(node.body, env)
            except BreakSignal:
                break
            except ContinueSignal:
                continue
        return None

    def eval_for(self, node: ast.ForExpr, env: Environment):
        iterable = self.eval_node(node.iterable, env)

        if isinstance(iterable, EidosList):
            items = iterable.items
        elif isinstance(iterable, EidosRange):
            items = list(iterable)
        elif isinstance(iterable, EidosDict):
            items = list(iterable.data.keys())
        elif isinstance(iterable, str):
            items = list(iterable)
        else:
            raise EidosError(f"cannot iterate over {type(iterable).__name__}")

        for item in items:
            loop_env = env.child()
            loop_env.define(node.var, item)
            try:
                self.eval_block(node.body, loop_env)
            except BreakSignal:
                break
            except ContinueSignal:
                continue
        return None

    def eval_match(self, node: ast.MatchExpr, env: Environment):
        subject = self.eval_node(node.subject, env)
        for arm in node.arms:
            matched, bindings = self.match_pattern(arm.pattern, subject)
            if matched:
                arm_env = env.child()
                for name, val in bindings.items():
                    arm_env.define(name, val)
                if isinstance(arm.body, ast.Block):
                    return self.eval_block(arm.body, arm_env)
                else:
                    return self.eval_node(arm.body, arm_env)
        raise EidosError(f"non-exhaustive match on {subject!r}")

    def match_pattern(self, pattern, subject) -> tuple[bool, dict]:
        """Returns (matched, bindings)."""
        if isinstance(pattern, ast.WildcardPattern):
            return True, {}

        if isinstance(pattern, ast.LiteralPattern):
            return pattern.value == subject, {}

        if isinstance(pattern, ast.IdentPattern):
            name = pattern.name
            if name == "_":
                return True, {}
            # Try to resolve as enum variant in global scope
            try:
                val = self.global_env.get(name)
                if isinstance(val, EidosEnum):
                    return val == subject, {}
            except EidosError:
                pass
            # Otherwise it's a binding
            return True, {name: subject}

        if isinstance(pattern, ast.EnumPattern):
            if not isinstance(subject, EidosEnum):
                return False, {}
            if pattern.enum_name and subject.enum_name != pattern.enum_name:
                return False, {}
            if subject.variant != pattern.variant:
                return False, {}
            bindings = {}
            for i, bname in enumerate(pattern.bindings):
                if i < len(subject.values):
                    bindings[bname] = subject.values[i]
                else:
                    bindings[bname] = None
            return True, bindings

        if isinstance(pattern, ast.PathPattern):
            # Evaluate the path (e.g. ["ast", "CTopDeclKind", "TOPDECL_FUNC"])
            # as a chain of field accesses on the global environment.
            try:
                val = self.global_env.get(pattern.path[0])
                for seg in pattern.path[1:]:
                    if isinstance(val, (EidosModule, EidosStruct)):
                        val = val.members[seg] if isinstance(val, EidosModule) else val.fields[seg]
                    else:
                        raise EidosError(f"not a module/struct: {val!r}")
            except (EidosError, KeyError):
                return False, {}
            if isinstance(val, EidosEnum):
                if val == subject:
                    bindings = {}
                    for i, bname in enumerate(pattern.bindings):
                        if isinstance(subject, EidosEnum) and i < len(subject.values):
                            bindings[bname] = subject.values[i]
                        else:
                            bindings[bname] = None
                    return True, bindings
                return False, {}
            return val == subject, {}

        if isinstance(pattern, ast.RangePattern):
            try:
                start = self.eval_node(pattern.start, self.global_env)
                end = self.eval_node(pattern.end, self.global_env)
                return start <= subject <= end, {}
            except Exception:
                return False, {}

        return False, {}

    def eval_block(self, block: ast.Block, parent_env: Environment):
        env = parent_env.child()
        result = None
        for stmt in block.stmts:
            result = self.eval_node(stmt, env)
        return result

    def eval_let(self, node: ast.LetDecl, env: Environment):
        value = self.eval_node(node.value, env) if node.value is not None else None
        env.define(node.name, value)
        return value

    def eval_const(self, node: ast.ConstDecl, env: Environment):
        value = self.eval_node(node.value, env)
        env.define(node.name, value)
        return value


def eval_program(program, search_path=None):
    ev = Evaluator(search_path)
    ev.eval_program(program)
    return ev
