import contextlib
import io
import os
import tempfile
import unittest
from unittest.mock import MagicMock, patch

from sysdiagnose.__main__ import main, validate_rules
from sysdiagnose.analysers.yarascan import validate_yara_rules
from sysdiagnose.sigmascan.validate import validate_rule_file, validate_sigma_rules
from sysdiagnose.utils.rule_validation import STATUS_FAIL, STATUS_OK, STATUS_WARN, format_report

KNOWN = {"mod_a", "mod_b"}

RULE_TEMPLATE = """\
title: Placeholder rule
id: {rule_id}
status: test
description: placeholder
logsource:
  product: ios{logsource_extra}
detection:
  {selection_name}:
    - 'placeholder'
  condition: selection
"""

GOOD_ID = "11111111-2222-4333-8444-555555555555"

GOOD_YARA = 'rule placeholder { strings: $a = "placeholder" condition: $a }\n'
BAD_YARA = "rule broken { condition: undefined_identifier }\n"


def _sigma(
    rule_id: str = GOOD_ID, modules: list[str] | None = None, selection_name: str = "selection", extra: str = ""
) -> str:
    """Build placeholder rule text."""
    logsource_extra = ""
    if modules is not None:
        logsource_extra = "\n  modules: [" + ", ".join(modules) + "]"
    text = RULE_TEMPLATE.format(rule_id=rule_id, logsource_extra=logsource_extra, selection_name=selection_name)
    return text + extra


class _TempDirTestCase(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name

    def write(self, name: str, content: str) -> str:
        path = os.path.join(self.dir, name)
        with open(path, "w") as f:
            f.write(content)
        return path


class TestValidateSigma(_TempDirTestCase):
    def check(self, content: str) -> object:
        return validate_rule_file(self.write("rule.yml", content), KNOWN)

    def test_valid_rule_is_ok(self) -> None:
        result = self.check(_sigma(modules=["mod_a"]))
        self.assertEqual(STATUS_OK, result.status)
        self.assertEqual([], result.messages)

    def test_bad_uuid_fails(self) -> None:
        result = self.check(_sigma(rule_id="not-a-uuid"))
        self.assertEqual(STATUS_FAIL, result.status)
        self.assertTrue(result.messages[0])

    def test_regex_modifier_fails(self) -> None:
        content = _sigma().replace(
            "  selection:\n    - 'placeholder'", "  selection:\n    data.field|re: 'placeholder.*'"
        )
        result = self.check(content)
        self.assertEqual(STATUS_FAIL, result.status)
        self.assertIn("unsupported modifier", result.messages[0])

    def test_undefined_condition_selection_fails(self) -> None:
        result = self.check(_sigma(selection_name="other"))
        self.assertEqual(STATUS_FAIL, result.status)

    def test_malformed_yaml_fails(self) -> None:
        result = self.check("title: [unclosed\n  id: : :\n")
        self.assertEqual(STATUS_FAIL, result.status)

    def test_known_and_unknown_module_warns(self) -> None:
        result = self.check(_sigma(modules=["mod_a", "mod_unknown"]))
        self.assertEqual(STATUS_WARN, result.status)
        self.assertIn("mod_unknown", result.messages[0])

    def test_validation_does_not_log_loader_messages(self) -> None:
        # the report already states each problem once; the loader's own logging is silenced
        with self.assertNoLogs("sysdiagnose", level="DEBUG"):
            result = self.check(_sigma(modules=["mod_a", "mod_unknown"]))
        self.assertEqual(STATUS_WARN, result.status)

    def test_all_unknown_modules_fails(self) -> None:
        result = self.check(_sigma(modules=["mod_unknown"]))
        self.assertEqual(STATUS_FAIL, result.status)
        self.assertIn("unknown module", result.messages[0])

    def test_unreadable_file_fails(self) -> None:
        result = validate_rule_file(os.path.join(self.dir, "missing.yml"), KNOWN)
        self.assertEqual(STATUS_FAIL, result.status)

    def test_directory_and_single_file(self) -> None:
        good = self.write("good.yml", _sigma())
        self.write("bad.yaml", _sigma(rule_id="nope"))
        results = validate_sigma_rules(self.dir, KNOWN)
        self.assertEqual({STATUS_OK, STATUS_FAIL}, {r.status for r in results})
        self.assertEqual(2, len(results))
        single = validate_sigma_rules(good, KNOWN)
        self.assertEqual([STATUS_OK], [r.status for r in single])

    def test_empty_directory_has_no_results(self) -> None:
        self.assertEqual([], validate_sigma_rules(self.dir, KNOWN))


class TestValidateYara(_TempDirTestCase):
    def test_valid_and_invalid(self) -> None:
        good = self.write("good.yar", GOOD_YARA)
        bad = self.write("bad.yar", BAD_YARA)
        by_path = {r.path: r for r in validate_yara_rules(self.dir)}
        self.assertEqual(STATUS_OK, by_path[good].status)
        self.assertEqual(STATUS_FAIL, by_path[bad].status)
        self.assertTrue(by_path[bad].messages[0])

    def test_single_file(self) -> None:
        good = self.write("good.yar", GOOD_YARA)
        self.assertEqual([STATUS_OK], [r.status for r in validate_yara_rules(good)])

    def test_empty_directory_has_no_results(self) -> None:
        self.assertEqual([], validate_yara_rules(self.dir))


class TestReport(unittest.TestCase):
    def test_format_report_summary(self) -> None:
        from sysdiagnose.utils.rule_validation import RuleCheckResult

        lines = format_report(
            [
                RuleCheckResult("a.yml", STATUS_OK),
                RuleCheckResult("b.yml", STATUS_WARN, ["note"]),
                RuleCheckResult("c.yml", STATUS_FAIL, ["reason"]),
            ]
        )
        self.assertEqual("FAIL c.yml: reason", lines[2])
        self.assertEqual("Summary: 1 ok, 1 warn, 1 fail", lines[-1])


class TestValidateCommand(_TempDirTestCase):
    def run_validate(self, what: str, path: str | None) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        sd = MagicMock()
        with (
            patch("sysdiagnose.sigmascan.logsource.discover_modules", return_value=KNOWN),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            code = validate_rules(what, path, sd)
        return code, out.getvalue(), err.getvalue()

    def test_sigma_ok_and_warn_exit_zero(self) -> None:
        self.write("a.yml", _sigma())
        self.write("b.yml", _sigma(modules=["mod_a", "mod_unknown"]))
        code, out, _ = self.run_validate("sigma", self.dir)
        self.assertEqual(0, code)
        self.assertIn("Summary: 1 ok, 1 warn, 0 fail", out)

    def test_sigma_fail_exits_nonzero(self) -> None:
        self.write("a.yml", _sigma())
        self.write("b.yml", _sigma(rule_id="nope"))
        code, out, _ = self.run_validate("sigma", self.dir)
        self.assertEqual(1, code)
        self.assertIn("Summary: 1 ok, 0 warn, 1 fail", out)

    def test_yara_fail_exits_nonzero(self) -> None:
        self.write("a.yar", GOOD_YARA)
        self.write("b.yar", BAD_YARA)
        code, out, _ = self.run_validate("yara", self.dir)
        self.assertEqual(1, code)
        self.assertIn("FAIL", out)

    def test_single_file_path(self) -> None:
        path = self.write("a.yar", GOOD_YARA)
        code, out, _ = self.run_validate("yara", path)
        self.assertEqual(0, code)
        self.assertIn("Summary: 1 ok", out)

    def test_missing_path_fails(self) -> None:
        code, _, err = self.run_validate("sigma", os.path.join(self.dir, "nope"))
        self.assertEqual(1, code)
        self.assertIn("does not exist", err)

    def test_empty_directory_fails(self) -> None:
        code, _, err = self.run_validate("yara", self.dir)
        self.assertEqual(1, code)
        self.assertIn("no yara rule files found", err)

    def test_all_with_path_is_rejected(self) -> None:
        code, _, err = self.run_validate("all", self.dir)
        self.assertEqual(2, code)
        self.assertIn("cannot be given", err)

    def test_all_uses_default_paths(self) -> None:
        sigma_dir = os.path.join(self.dir, "sigma")
        yara_dir = os.path.join(self.dir, "yara")
        os.mkdir(sigma_dir)
        os.mkdir(yara_dir)
        with open(os.path.join(sigma_dir, "a.yml"), "w") as f:
            f.write(_sigma())
        with open(os.path.join(yara_dir, "a.yar"), "w") as f:
            f.write(GOOD_YARA)
        env = {"SYSDIAGNOSE_SIGMA_RULES_PATH": sigma_dir, "SYSDIAGNOSE_YARA_RULES_PATH": yara_dir}
        with patch.dict(os.environ, env):
            code, out, _ = self.run_validate("all", None)
        self.assertEqual(0, code)
        self.assertEqual(2, out.count("Summary: 1 ok"))

    def test_main_exit_code(self) -> None:
        self.write("a.yar", BAD_YARA)
        out = io.StringIO()
        with (
            patch("sysdiagnose.__main__.sys.argv", ["sysdiagnose", "validate", "yara", self.dir]),
            patch("sysdiagnose.__main__.Sysdiagnose", return_value=MagicMock()),
            contextlib.redirect_stdout(out),
            self.assertRaises(SystemExit) as ctx,
        ):
            main()
        self.assertEqual(1, ctx.exception.code)


if __name__ == "__main__":
    unittest.main()
