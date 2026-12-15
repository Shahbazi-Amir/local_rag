from unittest import TestCase
from unittest.mock import Mock
from pathlib import Path
from tempfile import TemporaryDirectory
from knowledge_rerank import rerank, load_reranker, score_local_pairs, table_passage_for
from test_table_context import make

class RerankerRuntimeTests(TestCase):
    def test_scoring_only_enriched_originals_unchanged(self):
        header, first, second = make()
        score = Mock(return_value=[0.1, 0.9])
        hits = [(first, 1), (second, .5)]
        result = rerank("مقدار", hits, score, 2, passage_for=table_passage_for((header,first,second)))
        self.assertEqual(result, [(second, .9),(first,.1)])
        self.assertEqual(score.call_args.args[0][1], ("مقدار",header.quote+"\n"+second.quote))
        with self.assertRaisesRegex(ValueError, "invalid_table_header_link"):
            rerank("مقدار", hits, score, 2, passage_for=table_passage_for(()))

    def test_pair_overflow_before_inference(self):
        tokenizer = Mock(return_value={"input_ids": list(range(513))})
        model, torch = Mock(), Mock()
        with self.assertRaisesRegex(ValueError, "reranker_pair_too_long"):
            score_local_pairs(tokenizer, model, [("q","row")], torch)
        self.assertFalse(tokenizer.call_args.kwargs["truncation"])
        model.assert_not_called()
        torch.inference_mode.assert_not_called()

    def test_missing_pins_fail_closed(self):
        with TemporaryDirectory() as temp:
            with self.assertRaisesRegex(ValueError, "reranker_pins_unavailable"):
                load_reranker(Path(temp), pins="")
