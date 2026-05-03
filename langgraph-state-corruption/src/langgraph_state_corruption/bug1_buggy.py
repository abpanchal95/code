# ============================================================
# BUG 1 — Reducer Overwrite (BUGGY version)
# ============================================================
# When two nodes both write to the same dict field, LangGraph
# needs to know HOW to combine the two values.
# If you don't tell it (no Annotated reducer), it just replaces
# the old value with the new one — last write wins.
# That silently drops data.
# ============================================================

from __future__ import annotations

from typing import Annotated, Any

from langgraph.graph import END, START, StateGraph
from langgraph.graph.message import add_messages
from typing_extensions import TypedDict


# ── State schema ──────────────────────────────────────────────────────────────
#
# `user_prefs` has NO reducer annotation.
# LangGraph will replace the whole dict whenever a node writes to it.
# → Bug: if node A writes {"language": "fr"} and node B writes
#   {"theme": "dark"}, the final state is {"theme": "dark"} only.


class BuggyPrefsState(TypedDict):
    messages: Annotated[list, add_messages]
    user_prefs: dict[str, Any]  # ← no reducer here — last write wins


# ── Nodes ─────────────────────────────────────────────────────────────────────


def _set_language(_: BuggyPrefsState) -> dict[str, Any]:
    # Writes only the language key.
    # Without a reducer this REPLACES user_prefs entirely with {"language": "fr"}.
    return {"user_prefs": {"language": "fr"}}


def _set_theme(_: BuggyPrefsState) -> dict[str, Any]:
    # Writes only the theme key.
    # Without a reducer this REPLACES user_prefs entirely with {"theme": "dark"}.
    # The language key set by the previous node is now GONE.
    return {"user_prefs": {"theme": "dark"}}


# ── Graph builder ─────────────────────────────────────────────────────────────


def build_prefs_graph_buggy():
    builder = StateGraph(BuggyPrefsState)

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
        Rule("[bold red]  BUG 1 — Reducer Overwrite (buggy)  [/bold red]", style="red")
    )
    console.print(
        "  [dim]Two nodes write to [bold]user_prefs[/bold]. "
        "Without a reducer, the second write silently drops the first.[/dim]\n"
    )

    graph = build_prefs_graph_buggy()

    console.print("  [dim]Streaming node outputs ...[/dim]")
    for event in graph.stream({"messages": [], "user_prefs": {}}):
        for node_name, output in event.items():
            if output:
                console.print(
                    f"  [bold yellow]▶ node '{node_name}'[/bold yellow] "
                    f"returns → [yellow]{json.dumps(output, default=str)}[/yellow]"
                )

    final = graph.invoke({"messages": [], "user_prefs": {}})

    t = Table(box=box.SIMPLE, show_header=True, header_style="bold red")
    t.add_column("field", style="bold")
    t.add_column("expected", style="green")
    t.add_column("actual (buggy)", style="red")
    t.add_column("verdict")
    t.add_row(
        "user_prefs",
        '{"language": "fr", "theme": "dark"}',
        json.dumps(final["user_prefs"]),
        "[bold red]✗  language DROPPED[/bold red]",
    )
    console.print(t)
