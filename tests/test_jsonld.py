import unittest
from library_website.jsonld import interpret_jsonld


class JsonLdTests(unittest.TestCase):
    def test_book(self):
        data = {
            "@graph": [
                {"@type": "Record", "mainEntity": {"@id": "book"}},
                {
                    "@id": "book",
                    "@type": "PhysicalResource",
                    "extent": [{"label": ["224 s."]}],
                    "hasTitle": [
                        {
                            "@type": "Title",
                            "subtitle": "[lär dig bygga egna datorspel steg för steg]",
                            "mainTitle": "Spelprogrammering för barn",
                        }
                    ],
                    "instanceOf": {
                        "@type": "Monograph",
                        "contribution": [
                            {
                                "role": [
                                    {"@id": "https://id.kb.se/relator/translator"}
                                ],
                                "agent": {
                                    "givenName": "Caroline",
                                    "familyName": "Sturman",
                                },
                            },
                            {
                                "@type": "PrimaryContribution",
                                "agent": {"@id": "person"},
                            },
                        ],
                        "classification": [
                            {"code": "794.81083", "@type": "ClassificationDdc"},
                            {"code": "Pubb", "@type": "Classification"},
                        ],
                    },
                    "identifiedBy": [{"@type": "ISBN", "value": "9789176174906"}],
                },
                {
                    "@graph": [
                        {
                            "@id": "person",
                            "@type": "Person",
                            "givenName": "Jon",
                            "familyName": "Woodcock",
                        }
                    ]
                },
            ]
        }
        book = interpret_jsonld(data)
        self.assertEqual(
            book["Title"],
            "Spelprogrammering för barn: [lär dig bygga egna datorspel steg för steg]",
        )
        self.assertEqual(book["Author"], "Woodcock, Jon")
        self.assertEqual(book["Pages"], 224)
        self.assertEqual(book["ISBN"], "9789176174906")
        self.assertEqual(book["DDC"], "794.81083")
        self.assertEqual(book["DDCMaster"], "700")

    def test_invalid(self):
        for data in (None, {}, {"@graph": []}):
            self.assertIsNone(interpret_jsonld(data))
