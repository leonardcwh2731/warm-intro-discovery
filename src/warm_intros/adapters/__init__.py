"""Real adapters, one module per tool. Mocks in `providers.py` / `llm.py` stay the default.

Every adapter reads its key from the environment and accepts an injectable `transport`
so tests can exercise request building and response parsing without the network.
"""
