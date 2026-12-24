import os
import unittest
from unittest.mock import Mock, patch

from evaluation.fixtures import case, render
from lens.checks import check, normalize, Order
from lens.extract import DocumentError, gemini, inspect, local, preview, parse
from tests.test_checks import example


class Readers(unittest.TestCase):
    def test_pdf_png_and_jpeg_bytes(self):
        for kind in ("pdf", "png", "jpg"):
            po, expected = case(0, ["price", "qty"])
            raw = render(expected, 2, kind)
            mime = inspect(raw)
            invoice = normalize(local(raw, mime))
            self.assertEqual(invoice.model_dump(exclude={"uncertain"}), expected)
            self.assertEqual([x["code"] for x in check(invoice, Order(**po))], ["price", "qty"])
            image, pages = preview(raw, mime, 1)
            self.assertEqual((pages, inspect(image)), (1, "image/jpeg"))

    def test_broken_files_and_repeated_fields(self):
        for data in (b"", b"%PDF-not a PDF", b"hello", b"\0" * (8 * 1024 * 1024 + 1)):
            with self.assertRaises(DocumentError):
                inspect(data)
        raw = parse("Date: 23/11/2026\nSupplier: A\nTotal: 90\nTotal: 60")
        self.assertIn("Repeated total", raw.uncertain)

    @patch.dict(os.environ, GEMINI_API_KEY="unit-test-only")
    @patch("lens.extract.httpx.post")
    def test_model_contract(self, send):
        invoice, _ = example()
        candidate = {"finishReason": "STOP", "content": {"parts": [{"text": invoice.model_dump_json()}]}}
        send.return_value.json.return_value = {"candidates": [candidate]}
        self.assertEqual(gemini(b"input", "image/png"), invoice)
        self.assertNotIn("unit-test-only", send.call_args.args[0])
        body = send.call_args.kwargs["json"]
        self.assertIn("uncertain", body["generationConfig"]["responseJsonSchema"]["required"])
        for response in [{}, {"candidates": [dict(candidate, finishReason="MAX_TOKENS")]},
                         {"candidates": [dict(candidate, content={"parts": [{"text": "{}"}]})]}]:
            send.return_value.json.return_value = response
            with self.assertRaises(DocumentError):
                gemini(b"input", "image/png")
        candidate["content"]["parts"][0]["text"] = invoice.model_dump_json(exclude={"uncertain"})
        send.return_value.json.return_value = {"candidates": [candidate]}
        with self.assertRaisesRegex(DocumentError, "uncertainty"):
            gemini(b"input", "image/png")
        send.return_value = Mock(status_code=429)
        with self.assertRaisesRegex(DocumentError, "quota"):
            gemini(b"input", "image/png")
