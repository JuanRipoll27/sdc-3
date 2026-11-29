"""Offline regression tests: python -m unittest test_errors -v."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import grpc
from fastapi import HTTPException, BackgroundTasks
from errors import InsufficientCredits, is_credit_error
from routes.image_gen_router import ImageModel, sync_image, get_image
from tasks import gen_image_task
from uuid import uuid4

class ProviderError(grpc.RpcError):
    def __init__(self, message):
        self.message = message
    def code(self):
        return grpc.StatusCode.RESOURCE_EXHAUSTED
    def details(self):
        return self.message

class ErrorTests(unittest.TestCase):
    def test_credit_classification(self):
        self.assertTrue(is_credit_error(ProviderError("not enough balance")))
        self.assertFalse(is_credit_error(ProviderError("rate limit exceeded")))

    def test_sync_credits(self):
        with patch("routes.image_gen_router.get_image_generator") as factory:
            factory.return_value.generate_image.side_effect = InsufficientCredits()
            with self.assertRaises(HTTPException) as ctx:
                sync_image(ImageModel(userPrompt="test"))
            self.assertEqual(ctx.exception.status_code, 402)
            self.assertEqual(ctx.exception.detail["code"], "insufficient_credits")

    def test_async_credits(self):
        with tempfile.TemporaryDirectory() as directory:
            folder = Path(directory)
            image_id = uuid4()
            with patch("tasks.get_upload_folder", return_value=folder), patch("tasks.get_image_generator") as factory:
                factory.return_value.generate_image.side_effect = InsufficientCredits()
                with self.assertRaises(InsufficientCredits):
                    gen_image_task(str(image_id), "test")
            with patch("routes.image_gen_router.get_upload_folder", return_value=folder):
                with self.assertRaises(HTTPException) as ctx:
                    get_image(image_id)
            self.assertEqual(ctx.exception.status_code, 402)
            self.assertEqual(ctx.exception.detail["code"], "insufficient_credits")

if __name__ == "__main__":
    unittest.main()
