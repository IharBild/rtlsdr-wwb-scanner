"""21.12.2026: the program never calls BLAS (no dot / matmul / linalg), but numpy's OpenBLAS starts one thread
per logical CPU when numpy is imported and reserves a 32 MB buffer for each. Measured on the owner's PC
(12 logical CPUs, bare ``import numpy``): Private Bytes 370 MB, and 16-17 MB with OPENBLAS_NUM_THREADS=1.
The variable has to be set before the first import of numpy, so the package sets it as its first statement;
a value the user sets himself stays."""
import ast
import os
import subprocess
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _run(code, **env_changes):
    env = dict(os.environ)
    env.pop('OPENBLAS_NUM_THREADS', None)
    env.update(env_changes)
    out = subprocess.run([sys.executable, '-I', '-c', code], cwd=ROOT, env=dict(env, PYTHONPATH=ROOT),
                         capture_output=True, text=True, timeout=120)
    assert out.returncode == 0, out.stderr
    return out.stdout.strip()


def test_importing_the_package_limits_openblas_to_one_thread():
    assert _run('import wwb_scanner, os; print(os.environ.get("OPENBLAS_NUM_THREADS"))') == '1'


def test_a_value_set_by_the_user_stays():
    assert _run('import wwb_scanner, os; print(os.environ["OPENBLAS_NUM_THREADS"])', OPENBLAS_NUM_THREADS='4') == '4'


def test_it_is_set_before_the_package_imports_anything_else():
    """The first statement of wwb_scanner/__init__.py that is not a docstring or a comment sets the variable,
    so that no import above it (dllpath, numpy) can start the BLAS threads first."""
    with open(os.path.join(ROOT, 'wwb_scanner', '__init__.py'), encoding='utf-8') as fh:
        tree = ast.parse(fh.read())
    body = [n for n in tree.body if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Constant))]
    first = ast.unparse(body[0])
    assert 'OPENBLAS_NUM_THREADS' in first and 'setdefault' in first, first
    assert "environ" in first
