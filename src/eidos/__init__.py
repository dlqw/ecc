"""
Eidos language interpreter.

Eidos is a statically-typed, expression-oriented programming language
designed for systems programming tasks such as compiler construction.
"""

from .main import run_file, run_source

__version__ = "0.1.0"
__all__ = ["run_file", "run_source"]
