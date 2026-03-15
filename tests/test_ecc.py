"""
Tests for the Eidos C Compiler (ecc).

Tests verify that:
1. The Eidos interpreter correctly runs .ed files.
2. The C compiler written in Eidos correctly compiles C programs to x86-64 assembly.
3. The compiled programs produce the correct output when assembled and run.
"""

import os
import subprocess
import sys
import pytest

# Repository root
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC_DIR = os.path.join(ROOT, "src")
ECC_MAIN = os.path.join(SRC_DIR, "ecc", "main.ed")
C_PROGRAMS = os.path.join(ROOT, "tests", "c_programs")
EXPECTED_DIR = os.path.join(ROOT, "tests", "expected")


def run_ecc(c_source: str) -> str:
    """Run the ecc compiler on a C source file and return the assembly output."""
    result = subprocess.run(
        [sys.executable, "-m", "src.eidos.main", ECC_MAIN, c_source],
        cwd=ROOT,
        capture_output=True,
        text=True,
    )
    # Filter out Python RuntimeWarning from module reimport
    asm_lines = [
        line for line in result.stdout.splitlines()
        if "RuntimeWarning" not in line
    ]
    if result.returncode != 0:
        stderr = result.stderr.replace(
            "<frozen runpy>:128: RuntimeWarning: 'src.eidos.main' found in sys.modules "
            "after import of package 'src.eidos', but prior to execution of "
            "'src.eidos.main'; this may result in unpredictable behaviour\n",
            "",
        )
        raise AssertionError(
            f"ecc failed for {c_source!r}:\n{stderr}"
        )
    return "\n".join(asm_lines)


def compile_and_run(asm: str, binary_path: str) -> tuple[str, int]:
    """Assemble, link and execute the given x86-64 assembly. Returns (stdout, returncode)."""
    asm_path = binary_path + ".s"
    with open(asm_path, "w") as f:
        f.write(asm)
    subprocess.run(
        ["gcc", asm_path, "-o", binary_path],
        check=True,
        capture_output=True,
    )
    result = subprocess.run(
        [binary_path], capture_output=True, text=True, timeout=10
    )
    return result.stdout, result.returncode


# ── Eidos interpreter unit tests ──────────────────────────────────────────────

class TestEidosInterpreter:
    """Basic tests for the Eidos language interpreter."""

    def _run_eidos(self, source: str) -> tuple[str, str]:
        """Run inline Eidos source and return (stdout, stderr)."""
        import tempfile
        with tempfile.NamedTemporaryFile(
            suffix=".ed", mode="w", delete=False
        ) as f:
            f.write(source)
            tmp = f.name
        try:
            result = subprocess.run(
                [sys.executable, "-m", "src.eidos.main", tmp],
                cwd=ROOT,
                capture_output=True,
                text=True,
            )
            return result.stdout, result.stderr
        finally:
            os.unlink(tmp)

    def test_hello_world(self, tmp_path):
        src = 'import std/io;\nfn main() { io.println("hello") }\n'
        out, _ = self._run_eidos(src)
        assert "hello" in out

    def test_arithmetic(self, tmp_path):
        src = "import std/io;\nfn main() { io.println(str(2 + 3)) }\n"
        out, _ = self._run_eidos(src)
        assert "5" in out

    def test_for_loop(self, tmp_path):
        src = (
            "import std/io;\n"
            "fn main() {\n"
            "  let s = 0\n"
            "  for i in 0..5 { s = s + i }\n"
            "  io.println(str(s))\n"
            "}\n"
        )
        out, _ = self._run_eidos(src)
        assert "10" in out

    def test_function_call(self, tmp_path):
        src = (
            "import std/io;\n"
            "fn add(a: i32, b: i32) -> i32 { return a + b }\n"
            "fn main() { io.println(str(add(3, 4))) }\n"
        )
        out, _ = self._run_eidos(src)
        assert "7" in out

    def test_glob_import(self, tmp_path):
        """Test that glob imports (import mod *) bring names into scope."""
        src = (
            "import std/io;\n"
            "import ecc/ast *\n"
            "fn main() {\n"
            "  let t = make_int_type()\n"
            "  io.println(str(t.size))\n"
            "}\n"
        )
        out, _ = self._run_eidos(src)
        assert "4" in out

    def test_enum_equality_across_modules(self, tmp_path):
        """Test that EidosEnum values from different module loads compare equal."""
        src = (
            "import std/io;\n"
            "import ecc/ast *\n"
            "import ecc/lexer;\n"
            "fn main() {\n"
            "  let toks = lexer.tokenize(\"int x;\", \"test.c\")\n"
            "  let tok = toks.get(0)\n"
            "  if tok.kind == CTokenKind.TK_INT {\n"
            "    io.println(\"ok\")\n"
            "  } else {\n"
            "    io.println(\"FAIL\")\n"
            "  }\n"
            "}\n"
        )
        out, _ = self._run_eidos(src)
        assert "ok" in out


# ── C compiler integration tests ──────────────────────────────────────────────

class TestCCompilerAssembly:
    """Test that the C compiler produces the expected assembly output."""

    def test_hello_asm(self):
        asm = run_ecc(os.path.join(C_PROGRAMS, "hello.c"))
        expected_path = os.path.join(EXPECTED_DIR, "hello.asm")
        with open(expected_path) as f:
            expected = f.read().strip()
        # Strip the .file directive which contains an absolute path
        def strip_file_line(s):
            return "\n".join(
                l for l in s.splitlines() if not l.strip().startswith(".file")
            ).strip()
        assert strip_file_line(asm) == strip_file_line(expected), (
            f"Assembly mismatch for hello.c\nGot:\n{asm}\n\nExpected:\n{expected}"
        )

    def test_arithmetic_asm(self):
        asm = run_ecc(os.path.join(C_PROGRAMS, "arithmetic.c"))
        # At least check key structural elements
        assert ".globl main" in asm
        assert "call printf" in asm

    def test_fibonacci_asm(self):
        asm = run_ecc(os.path.join(C_PROGRAMS, "fibonacci.c"))
        assert ".globl fib" in asm
        assert ".globl main" in asm

    def test_pointers_asm(self):
        asm = run_ecc(os.path.join(C_PROGRAMS, "pointers.c"))
        assert ".globl swap" in asm
        assert "call printf" in asm

    def test_note_gnu_stack_present(self):
        """Generated assembly should mark the stack as non-executable."""
        asm = run_ecc(os.path.join(C_PROGRAMS, "hello.c"))
        assert ".note.GNU-stack" in asm


class TestCCompilerExecution:
    """Test that compiled C programs produce the correct runtime output."""

    def _compile_and_run(self, name: str, tmp_path) -> str:
        asm = run_ecc(os.path.join(C_PROGRAMS, f"{name}.c"))
        binary = str(tmp_path / name)
        stdout, retcode = compile_and_run(asm, binary)
        return stdout, retcode

    def test_hello_output(self, tmp_path):
        stdout, retcode = self._compile_and_run("hello", tmp_path)
        assert retcode == 0
        assert stdout.strip() == "Hello, World!"

    def test_arithmetic_output(self, tmp_path):
        stdout, retcode = self._compile_and_run("arithmetic", tmp_path)
        assert retcode == 0
        lines = stdout.strip().splitlines()
        assert lines[0] == "7"     # 3 + 4
        assert lines[1] == "42"    # 6 * 7
        assert lines[2] == "26"    # 30 - 4

    def test_fibonacci_output(self, tmp_path):
        stdout, retcode = self._compile_and_run("fibonacci", tmp_path)
        assert retcode == 0
        lines = [int(x) for x in stdout.strip().splitlines()]
        # First 10 Fibonacci numbers
        assert lines == [0, 1, 1, 2, 3, 5, 8, 13, 21, 34]

    def test_pointers_output(self, tmp_path):
        stdout, retcode = self._compile_and_run("pointers", tmp_path)
        assert retcode == 0
        # swap(10, 20) should print "20 10"
        assert stdout.strip() == "20 10"
