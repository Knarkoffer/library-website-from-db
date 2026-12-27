import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import requests
from library_website.libris import download_jsonld_object, isbn_to_librisid


class LibrisTests(unittest.TestCase):
    @patch("library_website.libris.libris_isbn_search")
    def test_disambiguates_only_when_exactly_one_record_lists_the_isbn(self, search):
        isbn = "9780306406157"
        matching = {"identifier": "/a", "isbn": ["9780306406164", "0-306-40615-2"]}
        other = {"identifier": "/b", "isbn": "9780306406164"}
        for records, rows, expected in [
            (2, [matching, other], (True, "a")),
            (2, [matching, {"identifier": "/b", "isbn": isbn}], (False, None)),
            (2, [other, {"identifier": "/c"}], (False, None)),
            (3, [matching, other], (False, None)),
        ]:
            with self.subTest(records=records, rows=rows):
                search.return_value = {"xsearch": {"records": records, "list": rows}}
                self.assertEqual(isbn_to_librisid(isbn), expected)

    @patch("library_website.libris.requests.get")
    def test_download_and_cache(self, get):
        with tempfile.TemporaryDirectory() as folder:
            get.return_value.json.return_value = {
                "@graph": [
                    {"@type": "Record", "mainEntity": {"@id": "book"}},
                    {"@id": "book", "hasTitle": [{"mainTitle": "Test"}]},
                ]
            }
            book = download_jsonld_object("19111511", Path(folder))
            self.assertEqual(book["Title"], "Test")
            self.assertEqual(download_jsonld_object("19111511", Path(folder)), book)
            get.assert_called_once()
            self.assertIn("/bib/19111511", get.call_args.args[0])

    @patch("library_website.libris.requests.get")
    def test_failed_response_not_cached(self, get):
        with tempfile.TemporaryDirectory() as folder:
            get.return_value.raise_for_status.side_effect = requests.HTTPError()
            self.assertIsNone(download_jsonld_object("1kcpl6cc0vmz2qs", Path(folder)))
            self.assertFalse(list(Path(folder).glob("*.jsonld")))
