# ============================================================
# BUG 3 — Parallel Last-Write-Wins / Fanout (BUGGY version)
# ============================================================
# LangGraph lets you run nodes in parallel by adding edges from
# one node to multiple nodes at the same time (a "fanout").
# All branches run concurrently and their outputs are merged
# back into a single state (a "fanin").
#
# The merge step is where the bug lives.
# If two or more branches write to the SAME field and there is
# NO reducer on that field, LangGraph 1.1+ raises:
#   InvalidUpdateError: "findings"
# (Older versions silently kept only one branch's output.)
# ============================================================

from __future__ import annotations

from typing import Any

from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict


# ── State schema ──────────────────────────────────────────────────────────────


class BuggyFanoutState(TypedDict):
    topic: str  # read by every researcher node
    findings: list[str]  # NO reducer → parallel writes conflict → crash / data loss


# ── Nodes ─────────────────────────────────────────────────────────────────────


def _researcher(branch_id: str):
    """Factory: returns a node function pre-loaded with this branch's ID."""

    def node(s: BuggyFanoutState) -> dict[str, Any]:
        return {"findings": [f"{branch_id}:fact-about-{s['topic']}"]}

    return node


def _fanout_entry(_: BuggyFanoutState) -> dict[str, Any]:
    # No-op entry node — gives us a single node to fan out FROM.
    return {}


# ── Graph builder ─────────────────────────────────────────────────────────────


def build_fanout_graph_buggy():
    builder = StateGraph(BuggyFanoutState)

    builder.add_node("entry", _fanout_entry)
    builder.add_node("r1", _researcher("r1"))
    builder.add_node("r2", _researcher("r2"))
    builder.add_node("r3", _researcher("r3"))

    # START → entry (single path in)
    builder.add_edge(START, "entry")

    # entry → r1, r2, r3  (fanout: all three run at the same time)
    builder.add_edge("entry", "r1")
    builder.add_edge("entry", "r2")
    builder.add_edge("entry", "r3")

    # r1, r2, r3 → END  (fanin: all three write back — no reducer → conflict)
    builder.add_edge("r1", END)
    builder.add_edge("r2", END)
    builder.add_edge("r3", END)

    return builder.compile()


if __name__ == "__main__":
    from rich.console import Console
    from rich.rule import Rule

    console = Console(highlight=False)
    console.print(
        Rule("[bold red]  BUG 3 — Parallel Fanout (buggy)  [/bold red]", style="red")
    )
    console.print(
        "  [dim]Three researcher nodes run in parallel and each writes to [bold]findings[/bold]. "
        "Without a reducer LangGraph 1.1+ raises InvalidUpdateError.[/dim]\n"
    )

    graph = build_fanout_graph_buggy()
    try:
        graph.invoke({"topic": "agents", "findings": []})
        console.print(
            "  [dim](no error — pre-1.1 LangGraph? Data was silently dropped)[/dim]"
        )
    except Exception as exc:
        console.print(
            f"  [bold red]✗  {type(exc).__name__}:[/bold red]\n" f"  [red]{exc}[/red]\n"
        )
        console.print(
            "  [dim]LangGraph refuses to guess which branch wins → hard crash.[/dim]"
        )
