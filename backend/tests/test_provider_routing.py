from __future__ import annotations

import unittest

from backend.main import RoutedClient, provider_for_model


class FakeMessages:
    def __init__(self, name: str) -> None:
        self.name = name
        self.calls: list[tuple[str, str]] = []

    def create(self, **kwargs):
        self.calls.append(("create", kwargs["model"]))
        return self.name

    def stream(self, **kwargs):
        self.calls.append(("stream", kwargs["model"]))
        return self.name


class FakeClient:
    def __init__(self, name: str) -> None:
        self.messages = FakeMessages(name)


class ProviderRoutingTests(unittest.TestCase):
    def test_provider_for_model_detects_supported_providers(self) -> None:
        self.assertEqual(provider_for_model("claude-haiku-4-5"), "anthropic")
        self.assertEqual(provider_for_model("MiniMax-M2.5"), "minimax")

    def test_routed_client_dispatches_by_model_name(self) -> None:
        anthropic_client = FakeClient("anthropic")
        minimax_client = FakeClient("minimax")
        client = RoutedClient({"anthropic": anthropic_client, "minimax": minimax_client})

        self.assertEqual(client.messages.create(model="claude-haiku-4-5"), "anthropic")
        self.assertEqual(client.messages.stream(model="MiniMax-M2.5"), "minimax")
        self.assertEqual(anthropic_client.messages.calls, [("create", "claude-haiku-4-5")])
        self.assertEqual(minimax_client.messages.calls, [("stream", "MiniMax-M2.5")])


if __name__ == "__main__":
    unittest.main()
