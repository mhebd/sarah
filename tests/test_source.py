import ast
from collections import Counter
from pathlib import Path

import sarah


def test_no_module_defines_or_imports_a_name_twice():
    """A merge can leave a copy behind, and Python takes the later one without a word."""
    for path in Path(sarah.__file__).parent.glob("*.py"):
        names = Counter()
        for node in ast.parse(path.read_text()).body:
            if isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names[node.name] += 1
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                names.update(alias.asname or alias.name for alias in node.names)
        assert [name for name, count in names.items() if count > 1] == [], path.name
