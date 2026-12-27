#!/usr/bin/env python3
"""Shared transcript helpers for the context-management skill (stdlib only).

Understands the three native transcript shapes Freehand can have:
- openai-chat: assistant tool_calls / role=tool with tool_call_id;
- anthropic: content blocks tool_use / tool_result (and thinking blocks);
- openai-responses: items type function_call / function_call_output (call_id).
"""
from __future__ import annotations

import json

HARNESS_PREFIX = "[harness]"
REASONING_KEYS = ("reasoning_content", "reasoning", "reasoning_details")
THINKING_TYPES = ("thinking", "redacted_thinking")


def load_transcript(path):
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    items = data.get("items", []) if isinstance(data, dict) else data
    if not isinstance(items, list):
        raise ValueError("transcript is not a list of items")
    return data, items


def text_of(item) -> str:
    if not isinstance(item, dict):
        return ""
    parts: list[str] = []

    def add(value):
        if isinstance(value, str):
            parts.append(value)
        elif isinstance(value, list):
            for v in value:
                add(v)
        elif isinstance(value, dict):
            t = value.get("type")
            if t in ("text", "input_text", "output_text") and isinstance(value.get("text"), str):
                parts.append(value["text"])
            elif t is None and isinstance(value.get("text"), str):
                parts.append(value["text"])
            elif isinstance(value.get("content"), (str, list)):
                add(value["content"])

    add(item.get("content"))
    if not parts:
        add(item.get("output"))
    return "".join(parts)


def calls_and_results(item):
    """(call ids, result ids) carried by one item, across the three formats."""
    calls: list = []
    results: list = []
    if not isinstance(item, dict):
        return calls, results
    t = item.get("type")
    if t == "function_call":
        calls.append(item.get("call_id"))
    if t == "function_call_output":
        results.append(item.get("call_id"))
    if item.get("role") == "tool":
        results.append(item.get("tool_call_id"))
    for call in item.get("tool_calls") or []:
        if isinstance(call, dict):
            calls.append(call.get("id"))
    content = item.get("content")
    if isinstance(content, list):
        for block in content:
            if not isinstance(block, dict):
                continue
            if block.get("type") == "tool_use":
                calls.append(block.get("id"))
            elif block.get("type") == "tool_result":
                results.append(block.get("tool_use_id"))
    return [c for c in calls if c is not None], [r for r in results if r is not None]


def is_real_user(item) -> bool:
    """A user/role message that is not a tool result and not a [harness] note."""
    if not isinstance(item, dict) or item.get("role") != "user":
        return False
    _, results = calls_and_results(item)
    if results:
        return False
    return not text_of(item).lstrip().startswith(HARNESS_PREFIX)


def is_final_answer(item) -> bool:
    """An assistant message with text and no tool call (a final answer)."""
    if not isinstance(item, dict) or item.get("role") != "assistant":
        return False
    calls, _ = calls_and_results(item)
    return not calls and text_of(item).strip() != ""


def detect_format(items) -> str:
    seen = set()
    for it in items:
        if not isinstance(it, dict):
            continue
        t = it.get("type")
        if t in ("function_call", "function_call_output"):
            seen.add("openai-responses")
        content = it.get("content")
        if isinstance(content, list):
            for block in content:
                if isinstance(block, dict) and block.get("type") in ("tool_use", "tool_result"):
                    seen.add("anthropic")
        if it.get("role") == "tool" or it.get("tool_calls"):
            seen.add("openai-chat")
    if not seen:
        return "unknown"
    return "+".join(sorted(seen))


def validate_pairs(items) -> list[str]:
    """Return a list of pairing/schema errors (empty when clean)."""
    errors: list[str] = []
    calls: dict = {}
    results: dict = {}

    def collect():
        for i, item in enumerate(items):
            yield i, item

    for i, item in collect():
        if not isinstance(item, dict):
            errors.append(f"item {i}: not an object")
            continue
        if item.get("role") == "tool" and not item.get("tool_call_id"):
            errors.append(f"item {i}: role=tool without tool_call_id")
        if item.get("type") == "function_call" and not item.get("call_id"):
            errors.append(f"item {i}: function_call without call_id")
        if item.get("type") == "function_call_output" and not item.get("call_id"):
            errors.append(f"item {i}: function_call_output without call_id")
        for call in item.get("tool_calls") or []:
            if isinstance(call, dict) and not call.get("id"):
                errors.append(f"item {i}: tool_call without id")
        content = item.get("content")
        if isinstance(content, list):
            for block in content:
                if not isinstance(block, dict):
                    continue
                if block.get("type") == "tool_use" and not block.get("id"):
                    errors.append(f"item {i}: tool_use without id")
                if block.get("type") == "tool_result" and not block.get("tool_use_id"):
                    errors.append(f"item {i}: tool_result without tool_use_id")
        cs, rs = calls_and_results(item)
        for c in cs:
            if c in calls:
                errors.append(f"item {i}: duplicate call id {c!r} (first at item {calls[c]})")
            else:
                calls[c] = i
        for r in rs:
            if r in results:
                errors.append(f"item {i}: duplicate result id {r!r} (first at item {results[r]})")
            else:
                results[r] = i
    for c, i in calls.items():
        if c not in results:
            errors.append(f"item {i}: call {c!r} has no result")
    for r, i in results.items():
        if r not in calls:
            errors.append(f"item {i}: result {r!r} has no call")
    return errors
