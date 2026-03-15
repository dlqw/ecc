"""
Eidos Standard Library - built-in functions and types.
"""

import sys
import os
import math


class EidosError(Exception):
    """Runtime error in Eidos code."""
    pass


class ReturnSignal(Exception):
    def __init__(self, value):
        self.value = value


class BreakSignal(Exception):
    pass


class ContinueSignal(Exception):
    pass


class EidosList:
    def __init__(self, items=None):
        self.items = list(items) if items else []

    def __repr__(self):
        return f"[{', '.join(repr(i) for i in self.items)}]"

    def __len__(self):
        return len(self.items)

    def __iter__(self):
        return iter(self.items)


class EidosDict:
    def __init__(self, pairs=None):
        self.data = dict(pairs) if pairs else {}

    def __repr__(self):
        pairs = ", ".join(f"{k!r}: {v!r}" for k, v in self.data.items())
        return "{" + pairs + "}"

    def __len__(self):
        return len(self.data)

    def __iter__(self):
        return iter(self.data)


class EidosStruct:
    def __init__(self, type_name: str, fields: dict):
        self.type_name = type_name
        self.fields = fields

    def __repr__(self):
        fields = ", ".join(f"{k}: {v!r}" for k, v in self.fields.items())
        return f"{self.type_name} {{ {fields} }}"

    def get_field(self, name: str):
        if name in self.fields:
            return self.fields[name]
        raise EidosError(f"struct {self.type_name!r} has no field {name!r}")

    def set_field(self, name: str, value):
        self.fields[name] = value


class EidosEnum:
    def __init__(self, enum_name: str, variant: str, values: list):
        self.enum_name = enum_name
        self.variant = variant
        self.values = values

    def __repr__(self):
        if self.values:
            args = ", ".join(repr(v) for v in self.values)
            return f"{self.enum_name}.{self.variant}({args})"
        return f"{self.enum_name}.{self.variant}"

    def __eq__(self, other):
        if isinstance(other, EidosEnum):
            return self.enum_name == other.enum_name and self.variant == other.variant
        return NotImplemented

    def __hash__(self):
        return hash((self.enum_name, self.variant))


class EidosFunction:
    def __init__(self, name: str, params: list, body, closure_env, is_method: bool = False):
        self.name = name
        self.params = params
        self.body = body
        self.closure_env = closure_env
        self.is_method = is_method

    def __repr__(self):
        return f"<fn {self.name}>"


class EidosBuiltin:
    def __init__(self, name: str, func):
        self.name = name
        self.func = func

    def __repr__(self):
        return f"<builtin {self.name}>"


class EidosModule:
    def __init__(self, name: str, members: dict):
        self.name = name
        self.members = members

    def __repr__(self):
        return f"<module {self.name}>"

    def get(self, name: str):
        if name in self.members:
            return self.members[name]
        raise EidosError(f"module {self.name!r} has no member {name!r}")


class EidosRange:
    def __init__(self, start: int, end: int, inclusive: bool = False):
        self.start = start
        self.end = end
        self.inclusive = inclusive

    def __iter__(self):
        if self.inclusive:
            return iter(range(self.start, self.end + 1))
        return iter(range(self.start, self.end))

    def __len__(self):
        if self.inclusive:
            return max(0, self.end - self.start + 1)
        return max(0, self.end - self.start)


def _make_io_module() -> EidosModule:
    def eidos_print(*args):
        print(*[str(a) for a in args], end="")
        return None

    def eidos_println(*args):
        print(*[str(a) for a in args])
        return None

    def eidos_eprint(*args):
        print(*[str(a) for a in args], end="", file=sys.stderr)
        return None

    def eidos_eprintln(*args):
        print(*[str(a) for a in args], file=sys.stderr)
        return None

    def eidos_readline(*args):
        try:
            return input()
        except EOFError:
            return None

    def eidos_read_file(path):
        try:
            with open(str(path), "r", encoding="utf-8") as f:
                return f.read()
        except OSError as e:
            raise EidosError(f"read_file: {e}")

    def eidos_write_file(path, content):
        try:
            with open(str(path), "w", encoding="utf-8") as f:
                f.write(str(content))
        except OSError as e:
            raise EidosError(f"write_file: {e}")

    def eidos_file_exists(path):
        return os.path.exists(str(path))

    return EidosModule("io", {
        "print": EidosBuiltin("print", eidos_print),
        "println": EidosBuiltin("println", eidos_println),
        "eprint": EidosBuiltin("eprint", eidos_eprint),
        "eprintln": EidosBuiltin("eprintln", eidos_eprintln),
        "readline": EidosBuiltin("readline", eidos_readline),
        "read_file": EidosBuiltin("read_file", eidos_read_file),
        "write_file": EidosBuiltin("write_file", eidos_write_file),
        "file_exists": EidosBuiltin("file_exists", eidos_file_exists),
    })


def _make_string_module() -> EidosModule:
    def eidos_len(s):
        if isinstance(s, (str, EidosList, EidosDict)):
            return len(s) if not isinstance(s, EidosList) else len(s.items)
        raise EidosError(f"len: unsupported type {type(s).__name__}")

    def eidos_chars(s):
        return EidosList(list(str(s)))

    def eidos_split(s, sep=None):
        if sep is None:
            return EidosList(str(s).split())
        return EidosList(str(s).split(str(sep)))

    def eidos_trim(s):
        return str(s).strip()

    def eidos_starts_with(s, prefix):
        return str(s).startswith(str(prefix))

    def eidos_ends_with(s, suffix):
        return str(s).endswith(str(suffix))

    def eidos_contains(s, sub):
        return str(sub) in str(s)

    def eidos_replace(s, old, new):
        return str(s).replace(str(old), str(new))

    def eidos_to_upper(s):
        return str(s).upper()

    def eidos_to_lower(s):
        return str(s).lower()

    def eidos_join(sep, lst):
        items = lst.items if isinstance(lst, EidosList) else list(lst)
        return str(sep).join(str(x) for x in items)

    def eidos_parse_int(s):
        try:
            return int(str(s))
        except ValueError:
            raise EidosError(f"parse_int: cannot parse {s!r}")

    def eidos_parse_float(s):
        try:
            return float(str(s))
        except ValueError:
            raise EidosError(f"parse_float: cannot parse {s!r}")

    def eidos_to_string(v):
        return str(v) if not isinstance(v, bool) else ("true" if v else "false")

    def eidos_char_code(c):
        if isinstance(c, str) and len(c) == 1:
            return ord(c)
        raise EidosError(f"char_code: expected single char, got {c!r}")

    def eidos_char_from_code(code):
        return chr(int(code))

    def eidos_format(template, *args):
        # Simple {} substitution
        result = str(template)
        for arg in args:
            result = result.replace("{}", str(arg), 1)
        return result

    def eidos_substr(s, start, end=None):
        s = str(s)
        if end is None:
            return s[int(start):]
        return s[int(start):int(end)]

    def eidos_index_of(s, sub):
        return str(s).find(str(sub))

    def eidos_is_digit(c):
        return str(c).isdigit()

    def eidos_is_alpha(c):
        return str(c).isalpha()

    def eidos_is_alnum(c):
        return str(c).isalnum()

    def eidos_is_space(c):
        return str(c).isspace()

    return EidosModule("string", {
        "len": EidosBuiltin("len", eidos_len),
        "chars": EidosBuiltin("chars", eidos_chars),
        "split": EidosBuiltin("split", eidos_split),
        "trim": EidosBuiltin("trim", eidos_trim),
        "starts_with": EidosBuiltin("starts_with", eidos_starts_with),
        "ends_with": EidosBuiltin("ends_with", eidos_ends_with),
        "contains": EidosBuiltin("contains", eidos_contains),
        "replace": EidosBuiltin("replace", eidos_replace),
        "to_upper": EidosBuiltin("to_upper", eidos_to_upper),
        "to_lower": EidosBuiltin("to_lower", eidos_to_lower),
        "join": EidosBuiltin("join", eidos_join),
        "parse_int": EidosBuiltin("parse_int", eidos_parse_int),
        "parse_float": EidosBuiltin("parse_float", eidos_parse_float),
        "to_string": EidosBuiltin("to_string", eidos_to_string),
        "char_code": EidosBuiltin("char_code", eidos_char_code),
        "char_from_code": EidosBuiltin("char_from_code", eidos_char_from_code),
        "format": EidosBuiltin("format", eidos_format),
        "substr": EidosBuiltin("substr", eidos_substr),
        "index_of": EidosBuiltin("index_of", eidos_index_of),
        "is_digit": EidosBuiltin("is_digit", eidos_is_digit),
        "is_alpha": EidosBuiltin("is_alpha", eidos_is_alpha),
        "is_alnum": EidosBuiltin("is_alnum", eidos_is_alnum),
        "is_space": EidosBuiltin("is_space", eidos_is_space),
    })


def _make_collections_module() -> EidosModule:
    def eidos_list_new(*args):
        return EidosList(list(args))

    def eidos_list_push(lst, item):
        if isinstance(lst, EidosList):
            lst.items.append(item)
        else:
            raise EidosError("push: expected list")

    def eidos_list_pop(lst):
        if isinstance(lst, EidosList) and lst.items:
            return lst.items.pop()
        raise EidosError("pop: empty list")

    def eidos_list_len(lst):
        if isinstance(lst, EidosList):
            return len(lst.items)
        raise EidosError("list_len: expected list")

    def eidos_list_get(lst, idx):
        if isinstance(lst, EidosList):
            return lst.items[int(idx)]
        raise EidosError("list_get: expected list")

    def eidos_list_set(lst, idx, val):
        if isinstance(lst, EidosList):
            lst.items[int(idx)] = val
        else:
            raise EidosError("list_set: expected list")

    def eidos_list_remove(lst, idx):
        if isinstance(lst, EidosList):
            return lst.items.pop(int(idx))
        raise EidosError("list_remove: expected list")

    def eidos_list_insert(lst, idx, val):
        if isinstance(lst, EidosList):
            lst.items.insert(int(idx), val)
        else:
            raise EidosError("list_insert: expected list")

    def eidos_list_contains(lst, val):
        if isinstance(lst, EidosList):
            return val in lst.items
        raise EidosError("list_contains: expected list")

    def eidos_list_extend(lst, other):
        if isinstance(lst, EidosList) and isinstance(other, EidosList):
            lst.items.extend(other.items)
        else:
            raise EidosError("list_extend: expected lists")

    def eidos_list_reverse(lst):
        if isinstance(lst, EidosList):
            return EidosList(list(reversed(lst.items)))
        raise EidosError("list_reverse: expected list")

    def eidos_list_sort(lst):
        if isinstance(lst, EidosList):
            return EidosList(sorted(lst.items))
        raise EidosError("list_sort: expected list")

    def eidos_dict_new():
        return EidosDict()

    def eidos_dict_get(d, key):
        if isinstance(d, EidosDict):
            return d.data.get(key)
        raise EidosError("dict_get: expected dict")

    def eidos_dict_set(d, key, val):
        if isinstance(d, EidosDict):
            d.data[key] = val
        else:
            raise EidosError("dict_set: expected dict")

    def eidos_dict_has(d, key):
        if isinstance(d, EidosDict):
            return key in d.data
        raise EidosError("dict_has: expected dict")

    def eidos_dict_remove(d, key):
        if isinstance(d, EidosDict):
            return d.data.pop(key, None)
        raise EidosError("dict_remove: expected dict")

    def eidos_dict_keys(d):
        if isinstance(d, EidosDict):
            return EidosList(list(d.data.keys()))
        raise EidosError("dict_keys: expected dict")

    def eidos_dict_values(d):
        if isinstance(d, EidosDict):
            return EidosList(list(d.data.values()))
        raise EidosError("dict_values: expected dict")

    def eidos_dict_len(d):
        if isinstance(d, EidosDict):
            return len(d.data)
        raise EidosError("dict_len: expected dict")

    return EidosModule("collections", {
        "list_new": EidosBuiltin("list_new", eidos_list_new),
        "list_push": EidosBuiltin("list_push", eidos_list_push),
        "list_pop": EidosBuiltin("list_pop", eidos_list_pop),
        "list_len": EidosBuiltin("list_len", eidos_list_len),
        "list_get": EidosBuiltin("list_get", eidos_list_get),
        "list_set": EidosBuiltin("list_set", eidos_list_set),
        "list_remove": EidosBuiltin("list_remove", eidos_list_remove),
        "list_insert": EidosBuiltin("list_insert", eidos_list_insert),
        "list_contains": EidosBuiltin("list_contains", eidos_list_contains),
        "list_extend": EidosBuiltin("list_extend", eidos_list_extend),
        "list_reverse": EidosBuiltin("list_reverse", eidos_list_reverse),
        "list_sort": EidosBuiltin("list_sort", eidos_list_sort),
        "dict_new": EidosBuiltin("dict_new", eidos_dict_new),
        "dict_get": EidosBuiltin("dict_get", eidos_dict_get),
        "dict_set": EidosBuiltin("dict_set", eidos_dict_set),
        "dict_has": EidosBuiltin("dict_has", eidos_dict_has),
        "dict_remove": EidosBuiltin("dict_remove", eidos_dict_remove),
        "dict_keys": EidosBuiltin("dict_keys", eidos_dict_keys),
        "dict_values": EidosBuiltin("dict_values", eidos_dict_values),
        "dict_len": EidosBuiltin("dict_len", eidos_dict_len),
    })


def _make_math_module() -> EidosModule:
    def eidos_abs(x):
        return abs(x)

    def eidos_min(a, b):
        return min(a, b)

    def eidos_max(a, b):
        return max(a, b)

    def eidos_sqrt(x):
        return math.sqrt(x)

    def eidos_pow(base, exp):
        return base ** exp

    def eidos_floor(x):
        return math.floor(x)

    def eidos_ceil(x):
        return math.ceil(x)

    def eidos_round(x):
        return round(x)

    return EidosModule("math", {
        "abs": EidosBuiltin("abs", eidos_abs),
        "min": EidosBuiltin("min", eidos_min),
        "max": EidosBuiltin("max", eidos_max),
        "sqrt": EidosBuiltin("sqrt", eidos_sqrt),
        "pow": EidosBuiltin("pow", eidos_pow),
        "floor": EidosBuiltin("floor", eidos_floor),
        "ceil": EidosBuiltin("ceil", eidos_ceil),
        "round": EidosBuiltin("round", eidos_round),
        "PI": math.pi,
        "E": math.e,
    })


def _make_sys_module() -> EidosModule:
    def eidos_exit(code=0):
        sys.exit(int(code))

    def eidos_args():
        return EidosList(sys.argv[1:])

    def eidos_env(name):
        return os.environ.get(str(name))

    return EidosModule("sys", {
        "exit": EidosBuiltin("exit", eidos_exit),
        "args": EidosBuiltin("args", eidos_args),
        "env": EidosBuiltin("env", eidos_env),
    })


STDLIB_MODULES = {
    "io": _make_io_module(),
    "string": _make_string_module(),
    "collections": _make_collections_module(),
    "math": _make_math_module(),
    "sys": _make_sys_module(),
}

STDLIB_BUILTINS: dict = {
    "print": EidosBuiltin("print", lambda *args: print(*[str(a) for a in args], end="")),
    "println": EidosBuiltin("println", lambda *args: print(*[str(a) for a in args])),
    "len": EidosBuiltin("len", lambda x: len(x.items) if isinstance(x, EidosList) else len(x)),
    "range": EidosBuiltin("range", lambda a, b=None: EidosRange(0, int(a)) if b is None else EidosRange(int(a), int(b))),
    "assert": EidosBuiltin("assert", lambda cond, msg="assertion failed": None if cond else (_ for _ in ()).throw(EidosError(str(msg)))),
    "type_of": EidosBuiltin("type_of", lambda x: type(x).__name__),
    "str": EidosBuiltin("str", lambda x: str(x) if not isinstance(x, bool) else ("true" if x else "false")),
    "int": EidosBuiltin("int", lambda x: int(x)),
    "float": EidosBuiltin("float", lambda x: float(x)),
    "bool": EidosBuiltin("bool", lambda x: bool(x)),
    "ord": EidosBuiltin("ord", lambda c: ord(str(c))),
    "chr": EidosBuiltin("chr", lambda n: chr(int(n))),
    "abs": EidosBuiltin("abs", lambda x: abs(x)),
    "min": EidosBuiltin("min", lambda a, b: min(a, b)),
    "max": EidosBuiltin("max", lambda a, b: max(a, b)),
    "panic": EidosBuiltin("panic", lambda msg: (_ for _ in ()).throw(EidosError(str(msg)))),
}


def make_assert():
    def _assert(cond, msg="assertion failed"):
        if not cond:
            raise EidosError(str(msg))
    return EidosBuiltin("assert", _assert)


def make_panic():
    def _panic(msg="panic"):
        raise EidosError(str(msg))
    return EidosBuiltin("panic", _panic)


STDLIB_BUILTINS["assert"] = make_assert()
STDLIB_BUILTINS["panic"] = make_panic()
