"""Local workflow values, declarative predicates and weekly profile triggers."""

import json
import re
import time
from datetime import datetime
from pathlib import Path

NAME = r"[A-Za-z_][A-Za-z0-9_]{0,47}"
TOKEN = re.compile(r"{{(" + NAME + r")}}")
OBS = ("recording", "streaming", "not_recording", "not_streaming")
OPERATORS = ("equals", "differs", "above", "below", "exists", "missing")
OPERATIONS = ("set", "add", "toggle", "clear")


def validate_values(values):
    if not isinstance(values, dict) or len(values) > 256:
        raise ValueError("Studio supports up to 256 variables.")
    for name, value in values.items():
        if not isinstance(name, str) or not re.fullmatch(NAME, name):
            raise ValueError("Use 1-48 letters, digits or underscores. Start with a letter or underscore.")
        if not isinstance(value, str) or len(value) > 1024:
            raise ValueError("Use a text value of at most 1024 characters.")


def load_values(path: Path):
    if not path.exists():
        return {}, ""
    try:
        values = json.loads(path.read_text(encoding="utf-8"))
        validate_values(values)
        return values, ""
    except (ValueError, RecursionError):
        damaged = path.with_name(f"variables-invalid-{time.time_ns()}.json")
        path.replace(damaged)
        return {}, f"Invalid variables preserved as {damaged.name}."


def expand(text, values):
    return TOKEN.sub(lambda match: values.get(match[1], ""), text)


def integer(value):
    if not isinstance(value, str) or not re.fullmatch(r"[+-]?[0-9]{1,18}", value):
        raise ValueError("Use a whole number with at most 18 digits.")
    return int(value)


def changed(values, params):
    name = params.get("name", "")
    op = params.get("operation", "set")
    value = params.get("value", "1" if op == "add" else "")
    if not isinstance(name, str):
        raise ValueError("Invalid variable name.")
    validate_values({name: value})
    result = dict(values)
    if op == "set":
        result[name] = expand(value, values)
    elif op == "add":
        result[name] = str(integer(values.get(name, "0")) + integer(value))
        integer(result[name])
    elif op == "toggle":
        result[name] = "false" if values.get(name) == "true" else "true"
    elif op == "clear":
        result.pop(name, None)
    else:
        raise ValueError("Unknown variable operation.")
    validate_values(result)
    return result


def check_rule(rule):
    if rule.get("condition", "always") not in ("always", "variable", *OBS):
        raise ValueError("Unknown condition.")
    if rule.get("condition") == "variable":
        if rule.get("operator", "equals") not in OPERATORS:
            raise ValueError("Unknown variable comparison.")
        for field in ("variable", "compare"):
            if not isinstance(rule.get(field, ""), str):
                raise ValueError("Invalid variable comparison.")


def matches(rule, engine):
    """None means unavailable OBS state, so neither branch should execute."""
    check_rule(rule)
    kind = rule.get("condition", "always")
    if kind == "always":
        return True
    if kind in OBS:
        tally = engine.obs_tally.get_state()
        if not tally["connected"]:
            return None
        return bool(tally[kind.removeprefix("not_")]) != kind.startswith("not_")
    name = rule.get("variable", "")
    validate_values({name: ""})
    value = engine.variables.get(name)
    op = rule.get("operator", "equals")
    if op == "missing":
        return value is None
    if op == "exists":
        return value is not None
    if value is None:
        return False
    expected = rule.get("compare", "")
    if op in ("above", "below"):
        return integer(value) > integer(expected) if op == "above" else integer(value) < integer(expected)
    return (value == expected) == (op == "equals")


def preview_steps(params, engine, selected=0):
    """Simulate decisions and waits without dispatching actions or advancing cycles."""
    from types import SimpleNamespace

    mode = params.get("mode", "sequence")
    steps = params.get("steps", [])
    if mode not in ("sequence", "cycle", "random") or not steps:
        raise ValueError("Add a step and choose an execution mode.")
    if type(selected) is not int or not 0 <= selected < len(steps):
        raise ValueError("Choose a step to preview.")
    tally = engine.obs_tally.get_state()
    simulated = SimpleNamespace(variables=dict(engine.variables),
                                obs_tally=SimpleNamespace(get_state=lambda: tally))
    timeline = []
    elapsed = 0
    for i, step in enumerate(steps):
        if mode != "sequence" and i != selected:
            continue
        row = {"step": i + 1, "at": elapsed, "action": step["type"], "status": "Planned"}
        timeline.append(row)
        try:
            allowed = matches(step, simulated)
            if not allowed:
                row["status"] = "OBS disconnected" if allowed is None else "Skipped"
                continue
            action = step
            if step["type"] == "if_else":
                rule = step.get("params", {})
                matched = matches(rule, simulated)
                if rule.get("condition", "always") == "always" or matched is None:
                    row["status"] = "Choose a condition" if matched else "OBS disconnected"
                    action = {"type": "none"}
                else:
                    branch = "then" if matched else "else"
                    action = rule.get(branch) or {"type": "none"}
                    row["status"] = branch.title()
                row["action"] = action["type"]
            if action["type"] == "variable":
                simulated.variables = changed(simulated.variables, action.get("params", {}))
        except ValueError as exc:
            row["status"] = f"Error: {exc}"
            if mode != "sequence" or not step.get("continue_on_error"):
                break
        if mode == "sequence" or step["type"] == "delay":
            elapsed += step.get("delay_ms", 0)
    return {"timeline": timeline, "wait": elapsed}


def check_schedules(profiles):
    occupied = set()
    for profile in profiles:
        rules = profile.get("schedules", [])
        if not isinstance(rules, list) or len(rules) > 32:
            raise ValueError("Use at most 32 schedules per profile.")
        for rule in rules:
            if not isinstance(rule, dict) or not isinstance(rule.get("enabled", True), bool):
                raise ValueError("Invalid schedule.")
            at = rule.get("time")
            days = rule.get("days")
            if not isinstance(at, str) or not re.fullmatch(r"(?:[01][0-9]|2[0-3]):[0-5][0-9]", at):
                raise ValueError("Choose a valid local time.")
            if not isinstance(days, list) or not days or any(type(d) is not int or not 0 <= d <= 6 for d in days):
                raise ValueError("Select at least one weekday.")
            for day in days:
                if rule.get("enabled", True):
                    if (day, at) in occupied:
                        raise ValueError(f"Another schedule already uses {at} on that day.")
                    occupied.add((day, at))


def due_profile(profiles, now: datetime):
    at = now.strftime("%H:%M")
    for profile in profiles:
        for rule in profile.get("schedules", []):
            if rule.get("enabled", True) and at == rule["time"] and now.weekday() in rule["days"]:
                return profile["id"]
    return None
