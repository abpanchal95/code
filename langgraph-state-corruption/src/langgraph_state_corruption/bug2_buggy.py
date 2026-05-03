# ============================================================
# BUG 2 — Mid-Step Checkpoint Corruption (BUGGY version)
# ============================================================
# LangGraph saves progress to a checkpointer after each node
# completes. But a node is all-or-nothing: if it crashes halfway
# through, the checkpointer has NO record of anything that node
# did — including side effects (like writing to a database).
#
# On retry, LangGraph re-runs the whole node from scratch.
# If the node charged a credit card before crashing, it charges
# again on retry → duplicate charge.
# ============================================================

from __future__ import annotations

from typing import Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict


# ── Fake database ─────────────────────────────────────────────────────────────


class FakeDB:
    def __init__(self) -> None:
        self.rows: list[dict[str, str]] = []

    def charge_user(self, user_id: str, amount: str) -> None:
        # Non-idempotent: always appends a new row, no matter how many times called.
        self.rows.append({"user_id": user_id, "amount": amount})

    def count(self) -> int:
        return len(self.rows)


# ── Exception used to simulate a crash ───────────────────────────────────────


class CrashAfterSideEffect(RuntimeError):
    # Raised inside a node to pretend the process died after a side effect.
    pass


# ── State schema ──────────────────────────────────────────────────────────────


class BuggyChargeState(TypedDict):
    charges: list[str]
    attempts: int


# ── Graph builder ─────────────────────────────────────────────────────────────


def build_charge_graph_buggy(db: FakeDB, *, crash_first_attempt: bool = True):
    _state: dict[str, bool] = {"crashed": False}

    def charge_node(s: BuggyChargeState) -> dict[str, Any]:
        # ① Side effect runs FIRST — money leaves the user's account.
        db.charge_user(user_id="u-1", amount="10.00")

        # ② Simulate a crash before the node returns.
        #    The checkpointer never sees a return value, so it has no record
        #    that this node ran at all.
        if crash_first_attempt and not _state["crashed"]:
            _state["crashed"] = True
            raise CrashAfterSideEffect("process died after charge, before state save")

        # ③ On retry: this line runs again, but the DB was already charged in ①.
        #    There is now a DUPLICATE row in the database.
        return {
            "charges": [*s.get("charges", []), "u-1:10.00"],
            "attempts": s.get("attempts", 0) + 1,
        }

    builder = StateGraph(BuggyChargeState)
    builder.add_node("charge", charge_node)
    builder.add_edge(START, "charge")
    builder.add_edge("charge", END)

    return builder.compile(checkpointer=InMemorySaver())


if __name__ == "__main__":
    from rich.console import Console
    from rich.panel import Panel
    from rich.rule import Rule

    console = Console(highlight=False)
    console.print(
        Rule(
            "[bold red]  BUG 2 — Mid-Step Checkpoint Corruption (buggy)  [/bold red]",
            style="red",
        )
    )
    console.print(
        "  [dim]A node charges the DB then crashes before returning. "
        "On resume LangGraph re-runs the whole node → duplicate charge.[/dim]\n"
    )

    db = FakeDB()
    graph = build_charge_graph_buggy(db, crash_first_attempt=True)
    config = {"configurable": {"thread_id": "demo"}}

    try:
        console.print(
            "  [dim]Attempt 1 — node runs, charges DB, then crashes ...[/dim]"
        )
        graph.invoke({"charges": [], "attempts": 0}, config=config)
    except CrashAfterSideEffect as exc:
        console.print(f"  [bold red]✗  CRASH:[/bold red] [red]{exc}[/red]")
        console.print(
            f"  [dim]DB rows after crash:[/dim] "
            f"[red bold]{db.count()}[/red bold] "
            f"[dim](already charged once even though node failed)[/dim]"
        )

    console.print("\n  [dim]Attempt 2 — resuming from checkpoint ...[/dim]")
    final = graph.invoke(None, config=config)
    console.print(
        Panel(
            f"  DB rows: [red bold]{db.rows}[/red bold]\n"
            f"  Total DB charges: [red bold]{db.count()}[/red bold]  "
            "[bold red]← DUPLICATE CHARGE[/bold red]",
            title="[red]Buggy outcome[/red]",
            border_style="red",
        )
    )
