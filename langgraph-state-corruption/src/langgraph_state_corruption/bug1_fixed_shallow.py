# ============================================================
# BUG 1 — Reducer Overwrite (FIX: shallow merge with operator.or_)
# ============================================================
# `operator.or_` is Python's dict-merge operator (introduced in 3.9).
# LangGraph calls it as: new_state = old_dict | node_output_dict
#
# Result: {"language": "fr"} | {"theme": "dark"}
#       = {"language": "fr", "theme": "dark"}  ← both keys kept
#
# Limitation: if two nodes both write to the SAME nested key,
# the right-hand dict wins for that nested value entirely.
# Use deep_merge (bug1_fixed_deep.py) if you need nested merging.
# ============================================================

from __future__ import annotations

import operator
from typing import Annotated, Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


# ── State schema ──────────────────────────────────────────────────────────────


class FixedPrefsState(TypedDict):
    messages: Annotated[list, add_messages]

    # operator.or_ merges two dicts: {**old, **new}
    # Both nodes' writes are combined instead of the second replacing the first.
    user_prefs: Annotated[dict[str, Any], operator.or_]


# ── Nodes ─────────────────────────────────────────────────────────────────────


def _set_language(_: FixedPrefsState) -> dict[str, Any]:
    return {"user_prefs": {"language": "fr"}}


def _set_theme(_: FixedPrefsState) -> dict[str, Any]:
    return {"user_prefs": {"theme": "dark"}}


# ── Graph builder ─────────────────────────────────────────────────────────────


def build_prefs_graph_fixed():
    builder = StateGraph(FixedPrefsState)

    builder.add_node("set_language", _set_language)
    builder.add_node("set_theme", _set_theme)

    builder.add_edge(START, "set_language")
    builder.add_edge("set_language", "set_theme")
    builder.add_edge("set_theme", END)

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
            "[bold green]  BUG 1 — Reducer Overwrite (fix: operator.or_)  [/bold green]",
            style="green",
        )
    )
    console.print(
        "  [dim]operator.or_ merges top-level dict keys — "
        "both writes are combined instead of replaced.[/dim]\n"
    )

    graph = build_prefs_graph_fixed()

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
    t.add_column("actual (fixed)", style="green")
    t.add_column("verdict")
    t.add_row(
        "user_prefs",
        json.dumps(final["user_prefs"]),
        "[bold green]✓  both keys kept[/bold green]",
    )
    console.print(t)
