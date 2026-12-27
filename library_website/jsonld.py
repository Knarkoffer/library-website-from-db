"""Extract the book fields used by the website from Libris JSON-LD."""

import re
import isbnlib

from .libris import validate_isbn


def _values(value):
    return value if isinstance(value, list) else [value] if value is not None else []


def _objects(value):
    return [obj for obj in _values(value) if isinstance(obj, dict)]


def _nodes(graph):
    for node in _objects(graph):
        if isinstance(node.get("@id"), str):
            yield node
        yield from _nodes(node.get("@graph"))


def _text(value):
    return next(
        (
            " ".join(s.split())
            for s in _values(value)
            if isinstance(s, str) and s.strip()
        ),
        "",
    )


def _pages(resource):
    for extent in _objects(resource.get("extent")):
        for label in _values(extent.get("label")):
            match = re.search(
                r"\[?(\d+)\]?(?:,\s*\[\d+\])?\s*(?:sidor|s|pages|p)\b",
                _text(label),
                re.I,
            )
            if match:
                return int(match[1])
    return 0


def _author(work, resolve):
    candidates = []
    for entry in _objects(work.get("contribution")):
        contribution = resolve(entry)
        roles = _objects(contribution.get("role"))
        if roles and not any(
            role.get("@id") == "https://id.kb.se/relator/author"
            or role.get("code") == "aut"
            for role in roles
        ):
            continue
        for agent in _objects(contribution.get("agent")):
            person = resolve(agent)
            name = ", ".join(
                filter(
                    None,
                    (_text(person.get("familyName")), _text(person.get("givenName"))),
                )
            ) or _text(person.get("name"))
            if name:
                if contribution.get("@type") == "PrimaryContribution":
                    return name
                candidates.append(name)
    return candidates[0] if candidates else "N/A"


def interpret_jsonld(data):
    """Follow the bibliographic record, keeping linked authorities separate."""
    if not isinstance(data, dict):
        return None
    graph = _objects(data.get("@graph"))
    nodes = {node["@id"]: node for node in _nodes(graph)}

    def resolve(obj):
        key = obj.get("@id")
        return nodes.get(key, obj) if isinstance(key, str) else obj

    record = next((node for node in graph if node.get("@type") == "Record"), {})
    resource = resolve(next(iter(_objects(record.get("mainEntity"))), {}))
    work = resolve(next(iter(_objects(resource.get("instanceOf"))), {}))
    titles = _objects(resource.get("hasTitle"))
    title = next(
        (t for t in titles if t.get("@type") == "Title"), titles[0] if titles else {}
    )
    main = _text(title.get("mainTitle"))
    if not main:
        return None
    subtitle = _text(title.get("subtitle"))
    book = {
        "Title": main + (": " + subtitle if subtitle else ""),
        "Author": _author(work, resolve),
        "Pages": _pages(resource),
    }
    for identifier in _objects(resource.get("identifiedBy")):
        if identifier.get("@type") == "ISBN":
            isbn = isbnlib.canonical(_text(identifier.get("value")))
            if isbn and validate_isbn(isbn):
                book["ISBN"] = isbn
                break
    for classification in _objects(work.get("classification")):
        code = _text(classification.get("code"))
        if (
            classification.get("@type") == "ClassificationDdc"
            and code
            and code[0].isdigit()
        ):
            book.update(DDC=code, DDCMaster=code[0] + "00")
            break
    return book
