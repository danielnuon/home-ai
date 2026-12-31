"""Tests for repo_map.signatures: signatures do not expose implementation details."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts" / "local-coder"))

import repo_map


def _make_source() -> str:
    """Return synthetic source code exercising all signature edge cases."""
    return '''\
"""Module docstring."""


def public_func(pos_only, /, normal, *, kw_only, **kwargs):
    """Public function with positional-only and keyword-only args."""
    secret = "FAKE_SECRET_VALUE"
    annotation: str = "default"
    x = 42
    """Second doc line."""
    pass


def _private_func():
    """Private function should be skipped."""
    pass


def public_nested_outer():
    """Outer function with a nested private function."""
    def _nested_private():
        pass
    pass


def public_nested_outer2():
    """Outer function with a nested public function."""
    def _nested_private():
        pass
    def public_nested_inner():
        """Nested public should not appear (not top-level)."""
        pass
    pass


class PublicClass:
    """A public class."""

    def __init__(self, x, y=10):
        """__init__ should be skipped."""
        pass

    def _private_method(self, a, b):
        """Private method should be skipped."""
        pass

    def public_method(self, arg1, arg2="default"):
        """Public instance method."""
        val = "SECRET"
        annotation: int = 99
        pass

    async def async_method(self, x):
        """Async instance method."""
        pass

    @staticmethod
    def static_method(a, b, c):
        """Static method (no self dropped since none present)."""
        pass

    @classmethod
    def class_method(cls, x, y):
        """Class method with cls parameter."""
        pass

    def _another_private(self):
        """Another private method."""
        pass


class _PrivateClass:
    """Private class should be skipped entirely."""

    def public_method(self):
        """This should not appear."""
        pass


def func_with_all_param_types(p1, /, p2, p3, *args, k1, k2, **kwargs):
    """Function with all parameter kinds."""
    pass
'''


class TestSignaturesBasic:
    """Test basic signature output for top-level functions."""

    def test_public_func_signature(self):
        """Assert public function signature includes positional-only and keyword-only."""
        source = _make_source()
        result = repo_map.signatures(source)
        expected = (
            "def public_func(pos_only, normal, *, kw_only, **kwargs)"
            "  # Public function with positional-only and keyword-only args."
        )
        assert expected in result

    def test_private_func_skipped(self):
        """Assert private top-level function is not in output."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert "_private_func" not in line

    def test_private_class_skipped(self):
        """Assert private class and its methods are not in output."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert "_PrivateClass" not in line
            assert "Private class should be skipped" not in line


class TestSignaturesClass:
    """Test signature output for classes and their methods."""

    def test_public_class_included(self):
        """Assert public class appears with its docstring."""
        source = _make_source()
        result = repo_map.signatures(source)
        expected = "class PublicClass  # A public class."
        assert expected in result

    def test_init_skipped(self):
        """Assert __init__ is not in output."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert "__init__" not in line

    def test_private_method_skipped(self):
        """Assert private methods are not in output."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert "_private_method" not in line
            assert "_another_private" not in line

    def test_public_method_signature(self):
        """Assert public method signature excludes defaults and annotations."""
        source = _make_source()
        result = repo_map.signatures(source)
        expected = "    def public_method(arg1, arg2)  # Public instance method."
        assert expected in result

    def test_async_method_signature(self):
        """Assert async instance method has async def prefix."""
        source = _make_source()
        result = repo_map.signatures(source)
        expected = "    async def async_method(x)  # Async instance method."
        assert expected in result

    def test_static_method_signature(self):
        """Assert static method signature has no self dropped."""
        source = _make_source()
        result = repo_map.signatures(source)
        expected = (
            "    def static_method(a, b, c)  # Static method (no self dropped since none present)."
        )
        assert expected in result

    def test_class_method_signature(self):
        """Assert class method signature drops cls."""
        source = _make_source()
        result = repo_map.signatures(source)
        expected = "    def class_method(x, y)  # Class method with cls parameter."
        assert expected in result


class TestSignaturesNoLeakage:
    """Test that signatures do not leak implementation details."""

    def test_no_default_values(self):
        """Assert default values like 'default' and 10 do not appear."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert '"default"' not in line
            assert "y=10" not in line

    def test_no_annotations(self):
        """Assert annotations like str and int do not appear."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert ": str" not in line
            assert ": int" not in line

    def test_no_literals_from_bodies(self):
        """Assert string literals and numbers from function bodies do not appear."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert "FAKE_SECRET_VALUE" not in line
            assert "SECRET" not in line
            assert "42" not in line
            assert "99" not in line

    def test_no_nested_function_signatures(self):
        """Assert nested function signatures do not appear."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert "public_nested_inner" not in line
            assert "_nested_private" not in line

    def test_no_subsequent_doc_lines(self):
        """Assert only the first docstring line appears, not subsequent ones."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert "Second doc line" not in line


class TestSignaturesAllParamKinds:
    """Test signatures with all parameter kinds."""

    def test_all_param_types(self):
        """Assert function with positional-only, normal, *args, keyword-only, **kwargs."""
        source = _make_source()
        result = repo_map.signatures(source)
        expected = (
            "def func_with_all_param_types(p1, p2, p3, *args, k1, k2, **kwargs)"
            "  # Function with all parameter kinds."
        )
        assert expected in result


class TestSignaturesEdgeCases:
    """Test edge cases for signature output."""

    def test_module_docstring_not_in_output(self):
        """Assert module-level docstring does not appear in signatures."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert "Module docstring" not in line

    def test_nested_public_function_not_in_output(self):
        """Assert nested public function (not top-level) is not in output."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert "public_nested_inner" not in line

    def test_nested_private_function_not_in_output(self):
        """Assert nested private function is not in output."""
        source = _make_source()
        result = repo_map.signatures(source)
        for line in result:
            assert "_nested_private" not in line

    def test_line_order(self):
        """Assert signatures appear in source order."""
        source = _make_source()
        result = repo_map.signatures(source)
        # Find indices of known lines
        public_func_idx = None
        public_class_idx = None
        public_method_idx = None
        async_method_idx = None
        static_method_idx = None
        class_method_idx = None

        for i, line in enumerate(result):
            if "def public_func(" in line:
                public_func_idx = i
            elif "class PublicClass" in line:
                public_class_idx = i
            elif "def public_method(" in line:
                public_method_idx = i
            elif "async def async_method(" in line:
                async_method_idx = i
            elif "def static_method(" in line:
                static_method_idx = i
            elif "def class_method(" in line:
                class_method_idx = i

        assert public_func_idx is not None
        assert public_class_idx is not None
        assert public_method_idx is not None
        assert async_method_idx is not None
        assert static_method_idx is not None
        assert class_method_idx is not None

        # public_func comes before PublicClass
        assert public_func_idx < public_class_idx
        # PublicClass comes before its methods
        assert public_class_idx < public_method_idx
        # Methods are in order within the class
        assert public_method_idx < async_method_idx < static_method_idx < class_method_idx
