"""Unit tests for the DeepSeek client."""

import os
from unittest import mock

import pytest

from shared.llm import DeepSeekClient


def test_deepseek_client_raises_without_api_key() -> None:
    with mock.patch.dict(os.environ, {}, clear=True):
        with pytest.raises(RuntimeError, match="DeepSeek API key is required"):
            DeepSeekClient()


def test_deepseek_client_accepts_explicit_api_key() -> None:
    client = DeepSeekClient(api_key="sk-test")
    assert client.is_available()


def test_deepseek_client_cost_estimation() -> None:
    client = DeepSeekClient(api_key="sk-test")
    cost = client._estimate_cost("deepseek-v4-flash", 1_000_000, 1_000_000)
    # $0.14 input + $0.28 output = $0.42 per 1M tokens each.
    assert cost == 0.42

    pro_cost = client._estimate_cost("deepseek-v4-pro", 1_000_000, 1_000_000)
    # $0.435 input + $0.87 output = $1.305 per 1M tokens each.
    assert pro_cost == 1.305
