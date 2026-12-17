"""Case-independent validation of sigmascan rule files, reusing the loader's checks."""

import logging
import os
from collections.abc import Iterator
from contextlib import contextmanager

import yaml
from sigma.exceptions import SigmaError

from sysdiagnose.sigmascan.loader import RuleValidationError, discover_rule_files, extract_modules, load_rule_from_yaml
from sysdiagnose.utils.logger import logger
from sysdiagnose.utils.rule_validation import STATUS_FAIL, STATUS_OK, STATUS_WARN, RuleCheckResult


@contextmanager
def _quiet_logger() -> Iterator[None]:
    """Drop log records emitted while validating.

    The loader logs the problems it finds; the validation report already states each of them
    once, so the log output would only duplicate it.
    """

    def drop_all(_record: logging.LogRecord) -> bool:
        return False

    logger.addFilter(drop_all)
    try:
        yield
    finally:
        logger.removeFilter(drop_all)


def validate_rule_file(rule_file: str, known_modules: set[str] | None = None) -> RuleCheckResult:
    """Validate one rule file with the same checks the loader applies.

    A rule that is kept but had unknown ``logsource.modules`` entries dropped is a WARN.
    """
    try:
        with open(rule_file) as f:
            text = f.read()
        with _quiet_logger():
            loaded = load_rule_from_yaml(text, rule_file, known_modules=known_modules)
    except (SigmaError, RuleValidationError, yaml.YAMLError) as e:
        return RuleCheckResult(rule_file, STATUS_FAIL, [str(e)], e)
    except OSError as e:
        return RuleCheckResult(rule_file, STATUS_FAIL, [f"unreadable: {e}"], e)

    declared = extract_modules(loaded.rule)
    if declared is not None and loaded.modules is not None and len(loaded.modules) < len(declared):
        dropped = [m for m in declared if m not in loaded.modules]
        return RuleCheckResult(rule_file, STATUS_WARN, [f"unknown module(s) dropped from logsource.modules: {dropped}"])
    return RuleCheckResult(rule_file, STATUS_OK)


def validate_sigma_rules(rules_path: str, known_modules: set[str] | None = None) -> list[RuleCheckResult]:
    """Validate every rule file under a directory, or a single rule file.

    Returns one result per file; an empty list if the path has no rule files.
    """
    files = [rules_path] if os.path.isfile(rules_path) else discover_rule_files(rules_path)
    return [validate_rule_file(f, known_modules) for f in files]
