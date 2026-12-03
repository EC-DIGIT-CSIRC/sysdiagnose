#! /usr/bin/env python
"""
For Python3
Script to parse sqlite database and export to JSON (generic)
Author: david@autopsit.org

iOS13: 4 SQLite DB
  ./logs/itunesstored/downloads.28.sqlitedb
  ./logs/powerlogs/powerlog_2019-11-07_17-23_ED7F7E2B.PLSQL
  ./logs/Accessibility/TCC.db
  ./logs/appinstallation/appstored.sqlitedb
"""

import argparse
import json
import sqlite3
import sys

from sysdiagnose.utils.logger import logger

version_string = "sqlite2json.py v2020-02-18 Version 1.0"

# --------------------------------------------------------------------------- #


def sqlite2struct(dbpath) -> dict:
    """
    Transform a SQLite DB to a Python struct.
    If any exception, return None
    """
    try:
        dbstruct = {}
        dbfd = sqlite3.connect(dbpath)
        for table in gettables(dbfd):
            content = table2struct(dbfd, table)
            dbstruct[table] = content
        return dbstruct
    except Exception:
        logger.exception(f"Could not parse {dbpath}.")
    return None


def gettables(dbfd):
    tables = []
    cursor = dbfd.cursor()
    for row in cursor.execute("select name from sqlite_master where type = 'table'"):
        [tablename] = row
        tables.append(tablename)
    return tables


def quote_identifier(name: str) -> str:
    """
    Quote a SQLite identifier (e.g. a table name) for use in a query.

    Table names are read from sqlite_master of a database taken from the sysdiagnose archive, so they
    are untrusted input: a name containing the quote character would close the quoted identifier and
    the rest of the name would be parsed as SQL. Doubling embedded double quotes is the escaping
    SQLite defines for double-quoted identifiers.
    """
    return '"' + str(name).replace('"', '""') + '"'


def getcolumnsfromtable(dbfd, tablename):
    cursor = dbfd.cursor()
    # prepared statements do not support identifiers, only data, so the table name is quoted by hand
    cursor.execute(f"SELECT * FROM {quote_identifier(tablename)}")
    col_name_list = [tuple[0] for tuple in cursor.description]
    return col_name_list


def table2struct(dbfd, tablename):
    table = []
    column_names = getcolumnsfromtable(dbfd, tablename)
    cursor = dbfd.cursor()
    # prepared statements do not support identifiers, only data, so the table name is quoted by hand
    for row in cursor.execute(f"SELECT * FROM {quote_identifier(tablename)}"):
        line = {}
        ptr = 0
        for element in row:
            line[column_names[ptr]] = element if isinstance(element, str | int | float | bool) else str(element)
            ptr = ptr + 1
        table.append(line)
    return table


def dump2json(dbstruct, jsonpath="./db.json"):
    jsontxt = json.dumps(dbstruct, indent=4)
    try:
        with open(jsonpath, "w") as fd:
            fd.write(jsontxt)
    except Exception:
        logger.exception(f"Impossible to dump the UUID to Path to {jsonpath}.")
    return jsontxt


# --------------------------------------------------------------------------- #


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("-i", dest="inputfile", type=str, help="SQlite DB To Be Printed")

    args = parser.parse_args()

    # no arguments given by user, print help and exit
    if args.inputfile:
        print(f"Running {version_string}\n")  # noqa: T201
        print(sqlite2struct(args.inputfile))  # noqa: T201
    else:
        parser.print_help()
        sys.exit(-1)


"""
   Call main function
"""
if __name__ == "__main__":
    # Create an instance of the Analysis class (called "base") and run main
    main()

# --------------------------------------------------------------------------- #
# That's all folk ;)
