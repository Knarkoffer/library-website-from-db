import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from library_website.db import (
    _connect_readonly,
    add_book_to_db,
    book_exists,
    is_culled_book,
    read_db_to_list,
)


class DbTests(unittest.TestCase):
    def test_is_culled_book_matches_supported_notes(self) -> None:
        self.assertTrue(is_culled_book("Culled 2026-07-13"))
        self.assertTrue(is_culled_book("Utgallrad 2026-07-13"))
        self.assertFalse(is_culled_book("Culled someday"))
        self.assertFalse(is_culled_book(None))

    def test_read_db_to_list_excludes_culled_books(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "library.sqlite")
            with sqlite3.connect(db_path) as connection:
                cursor = connection.cursor()
                cursor.execute("CREATE TABLE library (Title TEXT, Notes TEXT)")
                cursor.execute(
                    "INSERT INTO library (Title, Notes) VALUES (?, ?)",
                    ("Kept", None),
                )
                cursor.execute(
                    "INSERT INTO library (Title, Notes) VALUES (?, ?)",
                    ("Removed", "Culled 2026-07-13"),
                )

            field_names, books = read_db_to_list(db_path)

        self.assertEqual(field_names, ["Title", "Notes"])
        self.assertEqual(books, [{"Title": "Kept"}])

    def test_concurrent_imports_check_identifiers_inside_the_write_transaction(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            db_path = os.path.join(temp_dir, "library.sqlite")
            with sqlite3.connect(db_path) as connection:
                connection.execute(
                    "CREATE TABLE library "
                    "(Title TEXT, ISBN TEXT, IDLibris TEXT, Notes TEXT)"
                )
            start = Barrier(2)

            def insert(book):
                start.wait(timeout=5)
                return add_book_to_db(db_path, book)

            books = [
                {"Title": "First", "ISBN": "91-0-010498-1", "IDLibris": "one"},
                {"Title": "Second", "ISBN": "9789100104986", "IDLibris": "two"},
            ]
            with ThreadPoolExecutor(max_workers=2) as pool:
                self.assertCountEqual(pool.map(insert, books), [True, False])
            self.assertEqual(len(read_db_to_list(db_path)[1]), 1)

    def test_reload_after_each_addition(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "library.sqlite")
            with closing(sqlite3.connect(path)) as conn:
                conn.execute(
                    "CREATE TABLE library (Title TEXT, ISBN TEXT, IDLibris TEXT, Notes TEXT)"
                )
            for i in (1, 2):
                self.assertTrue(
                    add_book_to_db(path, {"Title": str(i), "IDLibris": str(i)})
                )
                self.assertEqual(len(read_db_to_list(path)[1]), i)
            with closing(_connect_readonly(path)) as reader:
                reader.execute("PRAGMA query_only = OFF")
                with self.assertRaises(sqlite3.OperationalError):
                    reader.execute("DELETE FROM library")

    def test_reads_do_not_create_missing_database(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "missing.sqlite")
            with self.assertRaises(sqlite3.OperationalError):
                read_db_to_list(path)
            with self.assertRaises(sqlite3.OperationalError):
                book_exists(path, libris_id="missing")
            self.assertFalse(os.path.exists(path))

    def test_import_and_lookup_treat_quoted_text_as_data(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = os.path.join(temp_dir, "catalog #1.sqlite")
            with sqlite3.connect(path) as connection:
                connection.execute(
                    "CREATE TABLE library "
                    "(Title TEXT, IDLibris TEXT, ISBN TEXT, Notes TEXT)"
                )
            book = {"Title": "The Printer's Art; A Reader", "IDLibris": "a'b"}
            self.assertTrue(add_book_to_db(path, book))
            self.assertTrue(book_exists(path, libris_id="a'b"))
            self.assertFalse(book_exists(path, libris_id="a"))
            self.assertEqual(read_db_to_list(path)[1], [book])
            with self.assertRaises(ValueError):
                add_book_to_db(path, {"Title": "Second", "Notes": "unexpected"})
            self.assertEqual(read_db_to_list(path)[1], [book])


if __name__ == "__main__":
    unittest.main()
