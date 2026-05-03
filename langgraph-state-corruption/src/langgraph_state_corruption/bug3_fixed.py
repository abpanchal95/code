# ============================================================
# BUG 3 — Parallel Last-Write-Wins / Fanout (FIX: operator.add reducer)
# ============================================================
# Annotate the `findings` field with `operator.add`.
#
# operator.add on a list = concatenate:
#   ["r1:fact"] + ["r2:fact"] + ["r3:fact"] = ["r1:fact", "r2:fact", "r3:fact"]
#
# Now the fanin step combines all three branches' lists instead of
# raising InvalidUpdateError.
# ============================================================

from __future__ import annotations

import operator
from typing import Annotated, Any

from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict


# ── State schema ──────────────────────────────────────────────────────────────


class FixedFanoutState(TypedDict):
    topic: str

    # operator.add on a list means: concatenate incoming lists onto the existing list.
    # Each parallel branch returns ["branch_id:fact"], and operator.add
    # combines all three into one list with three items.
    findings: Annotated[list[str], operator.add]


# ── Nodes ─────────────────────────────────────────────────────────────────────


def _researcher(branch_id: str):
    """Factory: returns a node function pre-loaded with this branch's ID."""

    def node(s: FixedFanoutState) -> dict[str, Any]:
        return {"findings": [f"{branch_id}:fact-about-{s['topic']}"]}

    return node


def _fanout_entry(_: FixedFanoutState) -> dict[str, Any]:
    return {}


# ── Graph builder ─────────────────────────────────────────────────────────────


def build_fanout_graph_fixed():
    builder = StateGraph(FixedFanoutState)

    builder.add_node("entry", _fanout_entry)
    builder.add_node("r1", _researcher("r1"))
    builder.add_node("r2", _researcher("r2"))
    builder.add_node("r3", _researcher("r3"))

    builder.add_edge(START, "entry")
    builder.add_edge("entry", "r1")
    builder.add_edge("entry", "r2")
    builder.add_edge("entry", "r3")
    builder.add_edge("r1", END)
    builder.add_edge("r2", END)
    builder.add_edge("r3", END)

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
            "[bold green]  BUG 3 — Parallel Fanout (fix: operator.add)  [/bold green]",
            style="green",
        )
    )
    console.print(
        "  [dim]Annotated[list[str], operator.add] concatenates all branches' lists "
        "instead of conflicting.[/dim]\n"
    )

    graph = build_fanout_graph_fixed()

    console.print("  [dim]Streaming node outputs ...[/dim]")
    for event in graph.stream({"topic": "agents", "findings": []}):
        for node_name, output in event.items():
            if output:
                console.print(
                    f"  [bold yellow]▶ node '{node_name}'[/bold yellow] "
                    f"returns → [yellow]{json.dumps(output, default=str)}[/yellow]"
                )

    final = graph.invoke({"topic": "agents", "findings": []})

    t = Table(box=box.SIMPLE, show_header=True, header_style="bold green")
    t.add_column("field", style="bold")
    t.add_column("findings (all 3 branches)", style="green")
    t.add_column("verdict")
    t.add_row(
        "findings",
        json.dumps(final["findings"]),
        f"[bold green]✓  {len(final['findings'])}/3 results kept[/bold green]",
    )
    console.print(t)
