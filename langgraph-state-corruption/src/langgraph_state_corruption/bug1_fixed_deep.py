# ============================================================
# BUG 1 — Reducer Overwrite (FIX: deep merge with custom reducer)
# ============================================================
# operator.or_ only merges the top level of a dict.
# If two nodes both write to the SAME nested key, the shallower
# merge still loses one branch's nested value.
#
# Example (operator.or_ fails here):
#   node a: {"notifications": {"email": True}}
#   node b: {"notifications": {"push": True}}
#   result with or_: {"notifications": {"push": True}}  ← email gone!
#
# deep_merge recurses into nested dicts so all nested keys survive.
#   result with deep_merge: {"notifications": {"email": True, "push": True}}
# ============================================================

from __future__ import annotations

from typing import Annotated, Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


# ── Custom reducer ────────────────────────────────────────────────────────────
#
# LangGraph calls this as: new_state = deep_merge(old_value, node_output)


def deep_merge(left: dict[str, Any], right: dict[str, Any]) -> dict[str, Any]:
    """Recursively merge two dicts, preserving nested keys from both sides."""
    if not isinstance(left, dict) or not isinstance(right, dict):
        return right  # non-dict: just take the new value

    out = dict(left)  # start with a shallow copy of the existing state

    for key, value in right.items():
        if key in out and isinstance(out[key], dict) and isinstance(value, dict):
            # Both sides have a dict at this key → recurse one level deeper.
            out[key] = deep_merge(out[key], value)
        else:
            # Simple value (string, bool, etc.) → just overwrite.
            out[key] = value

    return out


# ── State schema ──────────────────────────────────────────────────────────────


class FixedDeepPrefsState(TypedDict):
    messages: Annotated[list, add_messages]

    # deep_merge is our custom reducer: handles nested dicts correctly.
    user_prefs: Annotated[dict[str, Any], deep_merge]


# ── Nodes ─────────────────────────────────────────────────────────────────────


def _set_nested_notifications(_: FixedDeepPrefsState) -> dict[str, Any]:
    # Returns a nested dict: notifications → email.
    return {"user_prefs": {"notifications": {"email": True}}}


def _set_nested_push(_: FixedDeepPrefsState) -> dict[str, Any]:
    # Returns a nested dict: notifications → push.
    # deep_merge will combine both notifications sub-dicts.
    return {"user_prefs": {"notifications": {"push": True}}}


# ── Graph builder ─────────────────────────────────────────────────────────────


def build_prefs_graph_deep_fixed():
    builder = StateGraph(FixedDeepPrefsState)

    builder.add_node("a", _set_nested_notifications)
    builder.add_node("b", _set_nested_push)

    builder.add_edge(START, "a")
    builder.add_edge("a", "b")
    builder.add_edge("b", END)

    return builder.compile()


if __name__ == "__main__":
    import json
    from rich.console import Console
    from rich.rule import Rule
    from rich.table import Table
    from rich import box

    console = Console(highlight=False)
    console.print(
        Rule(
            "[bold green]  BUG 1 — Reducer Overwrite (fix: deep_merge)  [/bold green]",
            style="green",
        )
    )
    console.print(
        "  [dim]custom deep_merge recurses into nested dicts — "
        "nested keys from both nodes are preserved.[/dim]\n"
    )

    graph = build_prefs_graph_deep_fixed()

    console.print("  [dim]Streaming node outputs ...[/dim]")
    for event in graph.stream({"messages": [], "user_prefs": {}}):
        for node_name, output in event.items():
            if output:
                console.print(
                    f"  [bold yellow]▶ node '{node_name}'[/bold yellow] "
                    f"returns → [yellow]{json.dumps(output, default=str)}[/yellow]"
                )

    final = graph.invoke({"messages": [], "user_prefs": {}})

    t = Table(box=box.SIMPLE, show_header=True, header_style="bold green")
    t.add_column("field", style="bold")
    t.add_column("actual (deep fixed)", style="green")
    t.add_column("verdict")
    t.add_row(
        "user_prefs",
        json.dumps(final["user_prefs"]),
        "[bold green]✓  nested notifications merged[/bold green]",
    )
    console.print(t)
