import json
from collections.abc import Callable
from typing import Any

import isbnlib
import requests

BROWSER_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/126.0.0.0 Safari/537.36"
)


def get_libris_headers(accept: str | None = None) -> dict[str, str]:
    """
    Build request headers for Libris calls.

    Libris is queried as a normal browser client. The optional Accept header
    lets each caller request the response format it can parse.
    """
    headers = {"User-Agent": BROWSER_USER_AGENT}
    if accept:
        headers["Accept"] = accept
    return headers


def validate_isbn(isbn: str) -> bool:
    """Return True when an input string is a valid ISBN-10 or ISBN-13 value."""
    isbn = isbnlib.canonical(isbn)

    return isbnlib.is_isbn10(isbn) or isbnlib.is_isbn13(isbn)


def libris_isbn_search(
    isbn: str, debug: Callable[[str], None] = lambda _: None
) -> dict[str, Any]:
    """
    Search Libris for a single ISBN and return the decoded JSON response.

    Network errors and invalid JSON are logged in debug mode and represented as
    an empty dictionary so callers can handle "no usable result" uniformly.
    """
    built_url = "https://libris.kb.se/xsearch?query=numm%3a" + isbn + "&format=json"
    try:
        libris_request = requests.get(
            built_url,
            headers=get_libris_headers("application/json,*/*;q=0.8"),
            timeout=30,
        )
        libris_request.raise_for_status()
        return json.loads(libris_request.text)
    except (requests.RequestException, json.JSONDecodeError) as error:
        debug(f"Libris ISBN search failed for {isbn}: {error}")
        return {}


def isbn_to_librisid(
    isbn: str, debug: Callable[[str], None] = lambda _: None
) -> tuple[bool, str | None]:
    """
    Resolve an ISBN to an identifier, or return (False, None).

    For multiple records, require that exactly one lists the submitted ISBN.
    """
    search_results = libris_isbn_search(isbn, debug)
    if not search_results:
        print("No matches for ISBN")
        return False, None

    source = search_results.get("xsearch", {})
    records = source.get("records")
    matches = source.get("list", [])
    if records != len(matches):
        # An ISBN may also be listed on a record outside this page.
        matches = []
    elif records > 1:
        isbn_code = isbnlib.to_isbn13(isbn)
        exact_matches = []
        for record in matches:
            values = record.get("isbn")
            if not isinstance(values, list):
                values = [values]
            if isbn_code and any(
                isinstance(value, str) and isbnlib.to_isbn13(value) == isbn_code
                for value in values
            ):
                exact_matches.append(record)
        matches = exact_matches

    if len(matches) == 1 and matches[0].get("identifier"):
        libris_id = matches[0]["identifier"].split("/")[-1]
        print(f"Found matching Libris entry ({libris_id}) for isbn {isbn}")
        return True, libris_id

    if records == 0:
        debug(f"No Libris matches for ISBN {isbn}: {search_results}")
    else:
        debug(
            f"Too many Libris matches for ISBN {isbn}: "
            f"{search_results.get('xsearch')}"
        )

    return False, None


def download_jsonld_object(libris_id, jsonld_path):
    """Fetch a Libris record and cache only usable JSON-LD."""
    from .jsonld import interpret_jsonld
    from pathlib import Path

    identifier = str(libris_id)
    if not identifier.isalnum():
        return None
    path = Path(jsonld_path) / f"{identifier}.jsonld"
    if path.is_file():
        try:
            book = interpret_jsonld(json.loads(path.read_text(encoding="utf-8")))
            if book:
                return book
        except (ValueError, OSError):
            pass
    base = "https://libris.kb.se/"
    url = base + (
        f"bib/{identifier}" if identifier.isdigit() else f"{identifier}/data.jsonld"
    )
    try:
        response = requests.get(
            url,
            params={"embellished": "true"},
            headers=get_libris_headers("application/ld+json"),
            timeout=30,
        )
        response.raise_for_status()
        data = response.json()
        book = interpret_jsonld(data)
    except (requests.RequestException, ValueError):
        return None
    if book:
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        except OSError as exc:
            print(f"Cannot cache Libris record {identifier}: {exc}")
    return book
