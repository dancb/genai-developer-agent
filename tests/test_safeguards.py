"""The iteration budget, checked on the counter alone and inside a real Strands agent (no AWS)."""

from types import SimpleNamespace

import pytest
from strands import Agent, tool
from strands.models import Model

from safeguards import IterationLimiter


class LoopingModel(Model):
    """Scripted model that asks for the same tool forever, or answers after `stop_after` calls."""

    def __init__(self, stop_after=None):
        self.stop_after = stop_after
        self.calls = 0

    def update_config(self, **config):
        pass

    def get_config(self):
        return {}

    async def structured_output(self, *args, **kwargs):
        raise NotImplementedError
        yield

    async def stream(self, *args, **kwargs):
        self.calls += 1
        yield {"messageStart": {"role": "assistant"}}
        if self.stop_after and self.calls >= self.stop_after:
            yield {"contentBlockDelta": {"delta": {"text": "done"}}}
            yield {"contentBlockStop": {}}
            yield {"messageStop": {"stopReason": "end_turn"}}
            return
        yield {"contentBlockStart": {"start": {"toolUse": {"name": "ping", "toolUseId": f"t{self.calls}"}}}}
        yield {"contentBlockDelta": {"delta": {"toolUse": {"input": "{}"}}}}
        yield {"contentBlockStop": {}}
        yield {"messageStop": {"stopReason": "tool_use"}}


@tool
def ping() -> str:
    """Return pong."""
    return "pong"


def build_agent(model, limiter):
    agent = Agent(model=model, tools=[ping], callback_handler=None)
    agent.add_hook(limiter.on_before_model_call)
    return agent


def test_cancels_once_when_the_budget_is_exceeded():
    cancelled = []
    event = SimpleNamespace(agent=SimpleNamespace(cancel=lambda: cancelled.append(True)))
    limiter = IterationLimiter(max_iterations=2)
    for _ in range(4):
        limiter.on_before_model_call(event)
    assert cancelled == [True]

    limiter.reset()
    limiter.on_before_model_call(event)
    assert limiter.count == 1
    assert cancelled == [True]


@pytest.mark.parametrize("budget", [1, 3])
def test_runaway_agent_is_stopped(budget):
    limiter = IterationLimiter(max_iterations=budget)
    model = LoopingModel()
    result = build_agent(model, limiter)("loop forever")
    assert result.stop_reason == "cancelled"
    assert model.calls == budget


def test_agent_within_budget_finishes_normally():
    limiter = IterationLimiter(max_iterations=5)
    result = build_agent(LoopingModel(stop_after=3), limiter)("finish")
    assert result.stop_reason == "end_turn"
    assert limiter.count == 3
