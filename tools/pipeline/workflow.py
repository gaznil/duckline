"""Agent registry + workflow loading and validation. A workflow is valid when every agent exists once and every
required input of every step is seeded or written by an earlier step."""
import json
from pathlib import Path

LLM = ("haiku", "sonnet", "opus")
MODELS = LLM + ("human", "code", "inline")


def load_json(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def load_registry(path):
    return load_json(path)


def load_workflow(path):
    wf = load_json(path)
    wf.setdefault("name", Path(path).stem)
    return wf


def required(card):
    return [k for k in card.get("reads", []) if not k.startswith("?")]


def optional(card):
    return [k[1:] for k in card.get("reads", []) if k.startswith("?")]


def calls_per_round(card):
    """Subagent calls one round costs: 1 for an LLM maker, +1 for its critic. human/code/inline = 0."""
    return (1 if card.get("model") in LLM else 0) + (1 if card.get("critic_model") else 0)


def maker_calls(card):
    """Calls a round costs when the critic was skipped because the code checks failed (E1)."""
    return 1 if card.get("model") in LLM else 0


def first_pass_calls(workflow, registry):
    return sum(calls_per_round(registry[a]) for a in workflow["steps"])


def validate(workflow, registry, seed_keys=()):
    steps = workflow.get("steps") if isinstance(workflow, dict) else None
    if not isinstance(steps, list) or not steps or not all(isinstance(a, str) for a in steps):
        return ['"steps" must be a non-empty list of agent names']
    errors = []
    have = set(seed_keys)
    seen = set()
    for i, agent in enumerate(steps, start=1):
        if agent in seen:
            errors.append(f"step {i}: agent '{agent}' is already in this workflow (each agent once)")
            continue
        seen.add(agent)
        card = registry.get(agent)
        if card is None:
            errors.append(f"step {i}: unknown agent '{agent}'")
            continue
        if card.get("model") not in MODELS:
            errors.append(f"step {i} ({agent}) has model '{card.get('model')}', not one of {MODELS}")
        for key in required(card):
            if key not in have:
                errors.append(f"step {i} ({agent}) needs '{key}': put an agent that writes it earlier, "
                              f"or pass it with --seed {key}=...")
        wait_from = card.get("wait_from")
        if card.get("wait_hours") and not wait_from:
            errors.append(f"step {i} ({agent}) has wait_hours but no wait_from: name the time it counts from")
        elif card.get("wait_hours") and wait_from not in have:
            errors.append(f"step {i} ({agent}) waits on '{wait_from}' but nothing earlier writes it")
        if agent == "send" and not ("release" in steps[:i - 1] and registry.get("release", {}).get("gate")):
            errors.append(f"step {i} (send) needs a gated 'release' step before it: nothing is sent without a yes")
        have.update(card.get("writes", []))
    return errors
