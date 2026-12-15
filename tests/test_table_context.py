from dataclasses import replace
from unittest import TestCase
from unittest.mock import patch

from generation import GenerationRequest, LocalExtractive
from generation_context import select_local_context
from local_rag import Chunk, render_evidence_prompt, answer
from table_context import (HEADER, ROW, LEGACY, individual_row_spans, header_map,
                           linked_header, append_linked_headers, validate_table_chunks)


TEXT = "| نمونه | مقدار |\n| --- | --- |\n| الف | 12 |\n| ب | 43 |\n"


def make():
    return tuple(Chunk(str(i), "table.csv", "a"*64, 1, lo, hi, TEXT[lo:hi],
                       "csv:derived-markdown"+suffix, "df-native.v4:csv.v1")
                 for i,(lo,hi,suffix) in enumerate(individual_row_spans(TEXT)))


class Budget:
    def __init__(self, limit):
        self.limit = limit

    def n_ctx(self):
        return self.limit

    def tokenize(self, raw, special=True):
        return raw.split()


class TableContextTests(TestCase):
    def test_exact_ranges_and_ambiguous_grid(self):
        chunks = make()
        self.assertEqual("".join(c.quote for c in chunks), TEXT)
        validate_table_chunks(chunks)
        for changed in (TEXT.replace("| ب | 43 |", "| ب |"),
                        TEXT.replace("| --- | --- |", "| --- | بد |")):
            with self.assertRaises(ValueError):
                individual_row_spans(changed)
        self.assertEqual(len(individual_row_spans("| x | y |\n| --- | --- |\n| a\\|b | 2 |")), 2)
        with self.assertRaisesRegex(ValueError, "invalid_table_header_link"):
            validate_table_chunks((replace(chunks[0], sha256="b"*64), *chunks[1:]))
        with self.assertRaisesRegex(ValueError, "noncontiguous_table_rows"):
            validate_table_chunks((chunks[0], chunks[2]))

    def test_atomic_fit_no_orphan_and_two_original_citations(self):
        header, first, second = make()
        q = "مقدار ب چیست؟"
        hits = append_linked_headers([(second, 1), (first, .5)], (header, first, second))
        self.assertEqual(hits[-1], (header, 0.0))
        pair_tokens = len(render_evidence_prompt(q, [(header, 0), (second, 0)]).encode().split())
        fit = select_local_context(Budget(pair_tokens+8), q, (c for c,_ in hits))
        self.assertEqual(fit.request.evidence, (header, second))
        self.assertEqual(fit.dropped_ids, (first.id,))
        result = LocalExtractive("fixture", lambda _: second.id).generate(fit.request)
        self.assertEqual(result.claims[0].citations, (second, header))
        self.assertEqual(result.claims[0].text, second.quote)
        self.assertEqual(LocalExtractive("fixture", lambda _: header.id).generate(fit.request).status, "no_evidence")
        self.assertIsNone(select_local_context(Budget(pair_tokens+7), q, (second, header)).request)
        self.assertIsNone(select_local_context(Budget(1024), q, (second,)).request)
        self.assertIsNone(select_local_context(Budget(1024), q, (replace(second, part="csv"+LEGACY),)).request)
        with patch("local_rag.select_evidence", return_value="2"):
            got = answer(Budget(pair_tokens+8), q, hits)
        self.assertEqual([c["chunk_id"] for c in got["citations"]], [second.id, header.id])

    def test_header_never_crosses_table_or_source(self):
        header, first, second = make()
        other = replace(header, id="other", line=2)
        self.assertIsNone(linked_header(second, header_map([other])))
        self.assertIsNone(select_local_context(Budget(1024), "مقدار", (second, other)).request)
        self.assertEqual(append_linked_headers([(first,1)], [other]), [(first,1)])
