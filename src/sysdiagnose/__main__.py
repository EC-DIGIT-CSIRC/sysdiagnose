#!/usr/bin/env python
# PYTHON_ARGCOMPLETE_OK
import argparse
import os
import sys

import argcomplete

from sysdiagnose import Sysdiagnose
from sysdiagnose.utils.logger import logger, set_console_logging


def _complete_case_ids(prefix: str, **kwargs) -> list[str]:
    """Tab-completion for case IDs. Returns the available case IDs plus "all"."""
    try:
        return ["all", *Sysdiagnose().get_case_ids()]
    except Exception:
        # Completion must never crash the shell; fall back to no suggestions.
        return []


def _complete_parsers(prefix: str, **kwargs) -> list[str]:
    """Tab-completion for parser names, plus the "all" and "list" keywords."""
    try:
        return ["all", "list", *Sysdiagnose().config.get_parsers().keys()]
    except Exception:
        return []


def _complete_analysers(prefix: str, **kwargs) -> list[str]:
    """Tab-completion for analyser names, plus the "all" and "list" keywords."""
    try:
        return ["all", "list", *Sysdiagnose().config.get_analysers().keys()]
    except Exception:
        return []


def parse_parser_error(message: str) -> None:
    sd = Sysdiagnose()
    print(message, file=sys.stderr)
    print("Available parsers:")
    print("")
    sd.print_parsers_list()
    sys.exit(2)


def analyse_parser_error(message: str) -> None:
    sd = Sysdiagnose()
    print(message, file=sys.stderr)
    print("Available analysers:")
    print("")
    sd.print_analysers_list()
    sys.exit(2)


def validate_rules(what: str, path: str | None, sd: Sysdiagnose) -> int:
    """Validate Sigma and/or YARA rules, print a per-file report and return the exit code.

    Returns 0 if no rule failed, 1 if a rule failed, the path is missing or no rule files exist,
    and 2 for invalid arguments.
    """
    # imported here to keep the CLI start-up light; modules (not bare names) so that e.g.
    # get_rules_path() is visibly sigma- or yara-specific at the call site
    from sysdiagnose.analysers import yarascan
    from sysdiagnose.sigmascan import loader as sigma_loader
    from sysdiagnose.sigmascan import logsource as sigma_logsource
    from sysdiagnose.sigmascan import validate as sigma_validate
    from sysdiagnose.utils.rule_validation import STATUS_FAIL, format_report

    if what == "all" and path:
        print("A path cannot be given with 'all', use 'sigma' or 'yara' to validate a specific path", file=sys.stderr)
        return 2

    kinds = ["sigma", "yara"] if what == "all" else [what]
    exit_code = 0
    for kind in kinds:
        default_path = sigma_loader.get_rules_path() if kind == "sigma" else yarascan.get_rules_path()
        rules_path = path or default_path

        print(f"Validating {kind} rules in {rules_path}")
        if not os.path.exists(rules_path):
            print(f"Error: {kind} rules path does not exist: {rules_path}", file=sys.stderr)
            exit_code = 1
            continue

        if kind == "sigma":
            results = sigma_validate.validate_sigma_rules(rules_path, sigma_logsource.discover_modules(sd.config))
        else:
            results = yarascan.validate_yara_rules(rules_path)
        if not results:
            print(f"Error: no {kind} rule files found in {rules_path}", file=sys.stderr)
            exit_code = 1
            continue

        for line in format_report(results):
            print(line)
        if any(r.status == STATUS_FAIL for r in results):
            exit_code = 1
    return exit_code


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="sysdiag", description="Sysdiagnose Analysis Framework - parsing and analysis"
    )
    # available for all
    case_id_arg = parser.add_argument(
        "-c",
        "--case_id",
        required=False,
        default="all",
        help='ID of the case, comma-separated list of IDs, or "all" for all cases (default)',
    )
    case_id_arg.completer = _complete_case_ids
    parser.add_argument(
        "-l",
        "--log",
        default="WARNING",
        choices=["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"],
        help="Enables logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )

    subparsers = parser.add_subparsers(dest="mode")

    # create mode
    init_parser = subparsers.add_parser("init", help='Initialise a new case (deprecated, use "create" instead)')
    init_parser.add_argument("filename", help="Name of the sysdiagnose archive file")
    init_parser.add_argument("--force", action="store_true", help="Force case creation")

    create_parser = subparsers.add_parser("create", help="Create a new case")
    create_parser.add_argument("filename", help="Name of the sysdiagnose archive file")
    create_parser.add_argument("--force", action="store_true", help="Force case creation")

    # delete mode
    delete_parser = subparsers.add_parser("delete", help="Delete a case")
    delete_parser.add_argument("--force", action="store_true", help="Force case deletion, do not ask for confirmation")

    # parse mode
    parse_parser = subparsers.add_parser("parse", help="Parse a case")
    parse_parser_arg = parse_parser.add_argument(
        "parser", help='Name of the parser, "all" for running all parsers, or "list" for a listing of all parsers'
    )
    parse_parser_arg.completer = _complete_parsers
    parse_parser.add_argument(
        "-x", "--exclude", help='Exclude specific parsers (comma separated) (in case using "all")', required=False
    )
    parse_parser.error = parse_parser_error

    # analyse mode
    analyse_parser = subparsers.add_parser("analyse", help="Analyse a case")
    analyse_parser_arg = analyse_parser.add_argument(
        "analyser",
        help='Name of the analyser, "all" for running all analysers, or "list" for a listing of all analysers',
    )
    analyse_parser_arg.completer = _complete_analysers
    analyse_parser.add_argument(
        "-x", "--exclude", help='Exclude specific analysers (comma separated) (in case using "all")', required=False
    )
    analyse_parser.error = analyse_parser_error

    # list mode
    list_parser = subparsers.add_parser("list", help="List ...")
    list_parser.add_argument("what", choices=["cases", "parsers", "analysers"], help="List cases, parsers or analysers")
    list_parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")

    # just for convenience
    cases_parser = subparsers.add_parser("cases", help="List cases")
    cases_parser.add_argument("-v", "--verbose", action="store_true", help="Verbose output")

    subparsers.add_parser("parsers", help="List parsers")
    subparsers.add_parser("analysers", help="List analysers")

    # validate mode (no case needed)
    validate_parser = subparsers.add_parser("validate", help="Validate Sigma and/or YARA rules (no case needed)")
    validate_parser.add_argument("what", choices=["sigma", "yara", "all"], help="Which rules to validate")
    validate_parser.add_argument(
        "path",
        nargs="?",
        help="Rules directory or single rule file (default: the analyser's default or environment variable)",
    )

    # Enable shell tab-completion (no-op unless running under the completion hook).
    # Must be called after the parser is fully built and before parse_args().
    argcomplete.autocomplete(parser)

    args = parser.parse_args()

    # Handle console logging
    set_console_logging(args.log.upper())

    sd = Sysdiagnose()

    if args.mode == "list":
        if args.what == "cases":
            sd.print_list_cases(verbose=args.verbose)
        elif args.what == "parsers":
            sd.print_parsers_list()
        elif args.what == "analysers":
            sd.print_analysers_list()

    elif args.mode == "delete":
        force = args.force
        if not args.case_id and args.case_id not in sd.get_case_ids():
            sys.exit("No valid case ID given, use --case_id to specify a case ID")

        if not force:
            # Ask for confirmation
            confirm = input(f"Are you sure you want to delete case '{args.case_id}'? (y/n): ")
            if confirm.lower() != "y":
                print("Aborting deletion.")
                sys.exit(0)
        # Delete the case
        try:
            sd.delete_case(args.case_id)
            print(f"Case '{args.case_id}' deleted successfully.")
        except Exception as e:
            print(f"Error deleting case: {e!s}")
            sys.exit(1)

    elif args.mode == "validate":
        sys.exit(validate_rules(args.what, args.path, sd))

    elif args.mode == "cases":
        sd.print_list_cases(verbose=args.verbose)

    elif args.mode == "parsers":
        sd.print_parsers_list()

    elif args.mode == "analysers":
        sd.print_analysers_list()

    elif args.mode in {"init", "create"}:
        if args.mode == "init":
            print("The 'init' command is deprecated, use 'create' instead")
        # Handle init mode
        filename = args.filename
        force = args.force

        if not os.path.isfile(filename) and filename.endswith(".tar.gz"):
            sys.exit(f"File {filename} does not exist or is not a tar.gz file")
        # create the case
        try:
            if args.case_id and args.case_id != "all":
                case_id = args.case_id
                sd.create_case(filename, force, case_id)
                print(f"Case '{case_id}' created successfully from '{filename}'")
            else:
                # ignore the given case_id and let the function generate one
                case_id = sd.create_case(filename, force)["case_id"]
                print(f"Case '{case_id}' created successfully from '{filename}'")
        except Exception as e:
            sys.exit(f"Error creating case: {e!s}")

    elif args.mode == "parse":
        # Handle parse mode
        if args.parser == "list":
            sd.print_parsers_list()
            sys.exit("")
        elif args.parser == "all":
            parsers_list = list(sd.config.get_parsers().keys())
            if args.exclude:
                exclude_list = args.exclude.split(",")
                parsers_list = [parser for parser in parsers_list if parser not in exclude_list]
        elif not sd.is_valid_parser_name(args.parser):
            sd.print_parsers_list()
            print("")
            sys.exit(f"Parser '{args.parser}' does not exist, possible options are listed above.")
        else:
            parsers_list = [args.parser]

        # get the case IDs
        case_ids = case_csv_to_case_ids(args.case_id, sd)

        for case_id in case_ids:
            # file logging
            sd.init_case_logging(args.mode, case_id)

            print(f"Case ID: {case_id}")
            total = len(parsers_list)
            for i, parser in enumerate(parsers_list, 1):
                print(f"[{i}/{total}] Parser '{parser}' for case ID '{case_id}'")
                logger.info(f"Parser '{parser}' started", extra={"parser": parser})
                try:
                    summary = sd.parse(parser, case_id)
                except NotImplementedError:
                    logger.warning(
                        f"Parser '{parser}' is not implemented yet, skipping",
                        extra={"parser": parser, "result": "skipped"},
                    )
                    continue
                except Exception:
                    # a crash in one parser must not abort the remaining parsers or the remaining cases
                    logger.exception(
                        f"Parser '{parser}' crashed, skipping",
                        extra={"parser": parser, "result": "error"},
                    )
                    print("  → crashed, see log")
                    continue
                duration_str = f" ({summary.duration:.2f}s)" if summary.duration is not None else ""
                print(
                    f"  → {summary.status}: {summary.num_events} events, {summary.num_errors} errors, {summary.num_warnings} warnings{duration_str}"  # noqa: E501
                )
                logger.info(
                    f"Parser '{parser}' finished {summary.status}",
                    extra={
                        "parser": parser,
                        "status": str(summary.status),
                        "num_events": summary.num_events,
                        "num_errors": summary.num_errors,
                        "num_warnings": summary.num_warnings,
                        "duration": summary.duration,
                    },
                )

    elif args.mode == "analyse":
        # Handle analyse mode
        if args.analyser == "list":
            sd.print_analysers_list()
            sys.exit("")
        elif args.analyser == "all":
            analysers_list = list(sd.config.get_analysers().keys())
            if args.exclude:
                exclude_list = args.exclude.split(",")
                analysers_list = [analyser for analyser in analysers_list if analyser not in exclude_list]
        elif not sd.is_valid_analyser_name(args.analyser):
            sd.print_analysers_list()
            print("")
            sys.exit(f"Analyser '{args.analyser}' does not exist, possible options are listed above.")
        else:
            analysers_list = [args.analyser]

        # get the case IDs
        case_ids = case_csv_to_case_ids(args.case_id, sd)

        for case_id in case_ids:
            # file logging
            sd.init_case_logging(args.mode, case_id)

            print(f"Case ID: {case_id}")
            total = len(analysers_list)
            for i, analyser in enumerate(analysers_list, 1):
                print(f"[{i}/{total}] Analyser '{analyser}' for case ID '{case_id}'")
                logger.info(f"Analyser '{analyser}' started", extra={"analyser": analyser})
                try:
                    summary = sd.analyse(analyser, case_id)
                except NotImplementedError:
                    logger.warning(
                        f"Analyser '{analyser}' is not implemented yet, skipping",
                        extra={"analyser": analyser, "result": "skipped"},
                    )
                    continue
                except Exception:
                    # a crash in one analyser must not abort the remaining analysers or the remaining cases
                    logger.exception(
                        f"Analyser '{analyser}' crashed, skipping",
                        extra={"analyser": analyser, "result": "error"},
                    )
                    print("  → crashed, see log")
                    continue
                duration_str = f" ({summary.duration:.2f}s)" if summary.duration is not None else ""
                print(
                    f"  → {summary.status}: {summary.num_events} events, {summary.num_errors} errors, {summary.num_warnings} warnings{duration_str}"  # noqa: E501
                )
                logger.info(
                    f"Analyser '{analyser}' finished {summary.status}",
                    extra={
                        "analyser": analyser,
                        "status": str(summary.status),
                        "num_events": summary.num_events,
                        "num_errors": summary.num_errors,
                        "num_warnings": summary.num_warnings,
                        "duration": summary.duration,
                    },
                )

    else:
        parser.print_help()


def case_csv_to_case_ids(case_csv: str, sd: Sysdiagnose) -> list:
    case_ids_set = set()
    for case_id in case_csv.split(","):
        if case_id == "all":
            case_ids_set.update(sd.get_case_ids())
        elif sd.is_valid_case_id(case_id):
            case_ids_set.add(case_id)
        else:
            logger.error(f"Case ID '{case_id}' does not exist. Skipping...")
    if len(case_ids_set) == 0:
        sd.print_list_cases()
        print("")
        sys.exit("No valid case IDs given, possible options are listed above.")
    return list(case_ids_set)


if __name__ == "__main__":
    main()
