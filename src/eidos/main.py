"""
Eidos language entry point - run .ed files.
"""

import sys
import os

from .lexer import Lexer, LexError
from .parser import Parser, ParseError
from .evaluator import Evaluator
from .stdlib import EidosError


def run_source(source: str, filename: str = "<string>",
               search_path: list[str] | None = None) -> Evaluator:
    """Parse and run Eidos source code. Returns the evaluator."""
    if search_path is None:
        search_path = []
    if filename != "<string>":
        base = os.path.dirname(os.path.abspath(filename))
        if base not in search_path:
            search_path = [base] + search_path

    try:
        lexer = Lexer(source, filename)
        tokens = lexer.tokenize()
    except LexError as e:
        print(f"Lex error: {e}", file=sys.stderr)
        sys.exit(1)

    try:
        parser = Parser(tokens)
        program = parser.parse_program()
    except ParseError as e:
        print(f"Parse error: {e}", file=sys.stderr)
        sys.exit(1)

    evaluator = Evaluator(search_path)
    try:
        evaluator.eval_program(program)
    except EidosError as e:
        print(f"Runtime error: {e}", file=sys.stderr)
        sys.exit(1)

    return evaluator


def run_file(filename: str, search_path: list[str] | None = None) -> Evaluator:
    """Run an Eidos source file."""
    try:
        with open(filename, "r", encoding="utf-8") as f:
            source = f.read()
    except OSError as e:
        print(f"Error reading file {filename!r}: {e}", file=sys.stderr)
        sys.exit(1)

    return run_source(source, filename, search_path)


def main():
    if len(sys.argv) < 2:
        print("Usage: eidos <file.ed> [args...]", file=sys.stderr)
        sys.exit(1)

    filename = sys.argv[1]
    # Pass remaining args as sys.argv for the script
    sys.argv = sys.argv[1:]

    # Set up module search path
    script_dir = os.path.dirname(os.path.abspath(filename))
    src_dir = os.path.join(os.path.dirname(__file__), "..", "..", "src")
    search_path = [script_dir, os.path.abspath(src_dir)]

    run_file(filename, search_path)


if __name__ == "__main__":
    main()
