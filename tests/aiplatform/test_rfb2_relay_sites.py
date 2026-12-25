"""Tests for relay_sites: reading the Owner's site list."""

import json
import os
from pathlib import Path

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from aiplatform.tool_server.browser_relay import Site, check
from aiplatform.tool_server.relay_sites import (
    MAX_BYTES,
    SiteListError,
    load_sites,
    parse_sites,
)

# --- parse_sites ---


class TestParseSites:
    """Tests for parse_sites."""

    def test_good_list_keeps_order(self):
        """test_good_list_keeps_order."""
        data = {
            "version": 1,
            "sites": [
                {"host": "example.com", "category": "news"},
                {"host": "shop.org", "category": "shopping"},
            ],
        }
        result = parse_sites(json.dumps(data))
        assert result == (
            Site(host="example.com", category="news"),
            Site(host="shop.org", category="shopping"),
        )

    def test_empty_list(self):
        """test_empty_list."""
        data = {"version": 1, "sites": []}
        assert parse_sites(json.dumps(data)) == ()

    def test_deeply_nested_json_raises_site_list_error(self):
        """test_deeply_nested_json_raises_site_list_error."""
        with pytest.raises(SiteListError):
            parse_sites("[" * 100_000)

    def test_upper_case_host(self):
        """test_upper_case_host."""
        data = {
            "version": 1,
            "sites": [{"host": "Example.COM", "category": "news"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_port_in_host(self):
        """test_port_in_host."""
        data = {
            "version": 1,
            "sites": [{"host": "example.com:8080", "category": "news"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_trailing_dot(self):
        """test_trailing_dot."""
        data = {
            "version": 1,
            "sites": [{"host": "example.com.", "category": "news"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_xn_labels(self):
        """test_xn_labels."""
        data = {
            "version": 1,
            "sites": [{"host": "xn--e1afg.xn--p1ai", "category": "news"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_ip_address(self):
        """test_ip_address."""
        data = {
            "version": 1,
            "sites": [{"host": "192.168.1.1", "category": "news"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_non_ascii_name(self):
        """test_non_ascii_name."""
        data = {
            "version": 1,
            "sites": [{"host": "münchen.de", "category": "news"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_mail_google_com(self):
        """test_mail_google_com."""
        data = {
            "version": 1,
            "sites": [{"host": "mail.google.com", "category": "news"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_paypal_subdomain(self):
        """test_paypal_subdomain."""
        data = {
            "version": 1,
            "sites": [{"host": "a.paypal.com", "category": "news"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_banking_category(self):
        """test_banking_category."""
        data = {
            "version": 1,
            "sites": [{"host": "example.com", "category": "banking"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_unknown_category(self):
        """test_unknown_category."""
        data = {
            "version": 1,
            "sites": [{"host": "example.com", "category": "unknown"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_repeated_host(self):
        """test_repeated_host."""
        data = {
            "version": 1,
            "sites": [
                {"host": "a.com", "category": "news"},
                {"host": "a.com", "category": "shopping"},
            ],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_repeated_key_in_json(self):
        """test_repeated_key_in_json."""
        text = '{"host": "a.com", "host": "b.com"}'
        data = {"version": 1, "sites": [text]}
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_number_as_host(self):
        """test_number_as_host."""
        data = {
            "version": 1,
            "sites": [{"host": 123, "category": "news"}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_extra_key_in_site(self):
        """test_extra_key_in_site."""
        data = {
            "version": 1,
            "sites": [{"host": "example.com", "category": "news", "extra": 1}],
        }
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_version_2(self):
        """test_version_2."""
        data = {"version": 2, "sites": []}
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_version_true(self):
        """test_version_true."""
        data = {"version": True, "sites": []}
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_too_many_sites(self):
        """test_too_many_sites."""
        sites = [{"host": f"site{i}.com", "category": "news"} for i in range(201)]
        data = {"version": 1, "sites": sites}
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_broken_json(self):
        """test_broken_json."""
        with pytest.raises(SiteListError):
            parse_sites("{bad json")

    def test_deep_nesting(self):
        """test_deep_nesting."""
        data = {"version": 1, "sites": [[[[[]]]]]}
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_extra_key_in_root(self):
        """test_extra_key_in_root."""
        data = {"version": 1, "sites": [], "extra": 1}
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))

    def test_missing_key_in_root(self):
        """test_missing_key_in_root."""
        data = {"version": 1}
        with pytest.raises(SiteListError):
            parse_sites(json.dumps(data))


# --- load_sites ---


class TestLoadSites:
    """Tests for load_sites."""

    def _make_file(self, tmpdir: Path, content: str, **attrs):
        """Create a file with *content* and optional permission/ownership attrs."""
        path = tmpdir / "sites.json"
        path.write_text(content, encoding="utf-8")
        mode = attrs.get("mode", 0o644)
        path.chmod(mode)
        return path

    def test_missing_file(self, tmp_path: Path):
        """test_missing_file."""
        path = tmp_path / "missing.json"
        assert load_sites(path, owner_uid=os.getuid()) == ()

    def test_good_file(self, tmp_path: Path):
        """test_good_file."""
        data = {
            "version": 1,
            "sites": [{"host": "example.com", "category": "news"}],
        }
        path = self._make_file(tmp_path, json.dumps(data))
        result = load_sites(path, owner_uid=os.getuid())
        assert result == (Site(host="example.com", category="news"),)

    def test_symlink_refused(self, tmp_path: Path):
        """test_symlink_refused."""
        data = {
            "version": 1,
            "sites": [{"host": "example.com", "category": "news"}],
        }
        real = tmp_path / "real.json"
        real.write_text(json.dumps(data), encoding="utf-8")
        link = tmp_path / "link.json"
        link.symlink_to(real)
        with pytest.raises(SiteListError):
            load_sites(link, owner_uid=os.getuid())

    def test_hard_link_refused(self, tmp_path: Path):
        """test_hard_link_refused."""
        data = {
            "version": 1,
            "sites": [{"host": "example.com", "category": "news"}],
        }
        real = tmp_path / "real.json"
        real.write_text(json.dumps(data), encoding="utf-8")
        hard = tmp_path / "hard.json"
        os.link(real, hard)
        # Both have nlink=2 now
        with pytest.raises(SiteListError):
            load_sites(hard, owner_uid=os.getuid())

    def test_fifo_refused(self, tmp_path: Path):
        """test_fifo_refused."""
        fifo = tmp_path / "fifo"
        os.mkfifo(fifo)
        with pytest.raises(SiteListError):
            load_sites(fifo, owner_uid=os.getuid())

    def test_group_writable_refused(self, tmp_path: Path):
        """test_group_writable_refused."""
        data = {
            "version": 1,
            "sites": [{"host": "example.com", "category": "news"}],
        }
        path = self._make_file(tmp_path, json.dumps(data), mode=0o664)
        with pytest.raises(SiteListError):
            load_sites(path, owner_uid=os.getuid())

    def test_wrong_owner_refused(self, tmp_path: Path):
        """test_wrong_owner_refused."""
        data = {
            "version": 1,
            "sites": [{"host": "example.com", "category": "news"}],
        }
        path = self._make_file(tmp_path, json.dumps(data))
        # Skip if running as root (root owns everything)
        if os.getuid() == 0:
            pytest.skip("running as root, cannot test wrong owner")
        with pytest.raises(SiteListError):
            load_sites(path, owner_uid=99999)

    def test_file_too_large(self, tmp_path: Path):
        """test_file_too_large."""
        data = {
            "version": 1,
            "sites": [{"host": f"site{i}.com", "category": "news"} for i in range(10)],
        }
        # Pad to exceed MAX_BYTES
        content = json.dumps(data) + "x" * (MAX_BYTES + 1)
        path = self._make_file(tmp_path, content)
        with pytest.raises(SiteListError):
            load_sites(path, owner_uid=os.getuid())


# --- integration with browser_relay ---


class TestIntegration:
    """Integration: accepted sites allow reading via browser_relay.check."""

    def _make_file(self, tmpdir: Path, content: str, **attrs):
        """Create a file with *content* and optional permission/ownership attrs."""
        path = tmpdir / "sites.json"
        path.write_text(content, encoding="utf-8")
        mode = attrs.get("mode", 0o644)
        path.chmod(mode)
        return path

    def test_check_allows_reading(self, tmp_path: Path):
        """test_check_allows_reading."""
        data = {
            "version": 1,
            "sites": [
                {"host": "example.com", "category": "news"},
                {"host": "shop.org", "category": "shopping"},
            ],
        }
        path = self._make_file(tmp_path, json.dumps(data))
        sites = load_sites(path, owner_uid=os.getuid())
        for site in sites:
            decision = check(
                "open",
                f"https://{site.host}/",
                enabled=True,
                sites=sites,
            )
            assert decision.verdict.value == "allow", (
                f"expected allow for {site.host}, got {decision}"
            )


# --- hypothesis ---


class TestHypothesis:
    """Hypothesis: any text gives a tuple or SiteListError."""

    @given(st.text())
    @settings(max_examples=150)
    def test_any_text_or_error(self, text: str):
        """test_any_text_or_error."""
        try:
            result = parse_sites(text)
            assert isinstance(result, tuple)
        except SiteListError:
            pass
        except ValueError:
            pass
