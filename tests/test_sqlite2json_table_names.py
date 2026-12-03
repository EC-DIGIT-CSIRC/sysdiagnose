import multiprocessing
import os
import sqlite3
import tempfile
import unittest

from sysdiagnose.utils import sqlite2json

# generous bound: the patched parse takes milliseconds, the injected query never returns
TIMEOUT_SECONDS = 30

# an endless recursive CTE smuggled in through a table name: with the name spliced into the query
# unescaped, SELECT * FROM `<name>` never returns
ENDLESS_QUERY = "WITH RECURSIVE r(i) AS (SELECT 1 UNION ALL SELECT i+1 FROM r) SELECT i FROM r"
EVIL_TABLE_NAMES = [
    f"x` UNION SELECT 1 FROM ({ENDLESS_QUERY}) --",
    f'x" UNION SELECT 1 FROM ({ENDLESS_QUERY}) --',
    "x` UNION SELECT sql FROM sqlite_master --",
]


def _sqlite2struct_worker(dbpath: str, queue) -> None:
    queue.put(sqlite2json.sqlite2struct(dbpath))


class TestSqlite2JsonTableNames(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.dbpath = os.path.join(self._tmp.name, "evil.sqlitedb")
        con = sqlite3.connect(self.dbpath)
        con.execute("CREATE TABLE x (a TEXT)")
        con.execute("INSERT INTO x VALUES ('ok')")
        for name in EVIL_TABLE_NAMES:
            quoted = '"' + name.replace('"', '""') + '"'
            con.execute(f"CREATE TABLE {quoted} (b TEXT)")
        con.commit()
        con.close()

    def tearDown(self):
        self._tmp.cleanup()

    def test_quote_identifier(self):
        self.assertEqual('"plain"', sqlite2json.quote_identifier("plain"))
        self.assertEqual('"a""b"', sqlite2json.quote_identifier('a"b'))
        self.assertEqual('"a`b"', sqlite2json.quote_identifier("a`b"))

    def test_table_names_are_not_parsed_as_sql(self):
        queue = multiprocessing.Queue()
        process = multiprocessing.Process(target=_sqlite2struct_worker, args=(self.dbpath, queue))
        process.start()
        process.join(TIMEOUT_SECONDS)
        if process.is_alive():
            process.terminate()
            process.join()
            self.fail(f"sqlite2struct() did not finish within {TIMEOUT_SECONDS}s: a table name was run as SQL")
        self.assertEqual(0, process.exitcode)

        result = queue.get(timeout=5)
        self.assertIsNotNone(result)
        self.assertEqual([{"a": "ok"}], result["x"])
        for name in EVIL_TABLE_NAMES:
            # each crafted name is read as the (empty) table it really is, nothing more
            self.assertEqual([], result[name])


if __name__ == "__main__":
    unittest.main()
