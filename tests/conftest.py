from __future__ import annotations

import pytest

from ecolens.api import limits as limit_registry


@pytest.fixture(autouse=True)
def _reset_rate_limits() -> None:
    """Give every test a fresh rate-limit and agent-budget counter.

    The counters are process-wide by design (that is the point of the default
    in-memory implementation), so without this a test that deliberately spends a
    budget would throttle the next one.
    """
    limit_registry.reset_limits()
    yield
    limit_registry.reset_limits()
