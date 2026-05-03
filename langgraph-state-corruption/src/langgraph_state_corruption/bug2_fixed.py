# ============================================================
# BUG 2 — Mid-Step Checkpoint Corruption (FIX: idempotency token)
# ============================================================
# Split the single risky node into TWO nodes:
#
#   issue_token → charge
#
# Node 1 (issue_token): generates a UUID and saves it to state.
#   The checkpointer snapshots this token before any DB write happens.
#   Even if node 2 crashes, the token is already persisted.
#
# Node 2 (charge): uses the token to do a dedup-safe DB insert.
#   If it crashes and retries, the DB sees the same token and
#   refuses to insert a duplicate row → exactly one charge.
# ============================================================

from __future__ import annotations

import operator
import uuid
from typing import Annotated, Any

from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from typing_extensions import TypedDict


# ── Fake database ─────────────────────────────────────────────────────────────


class FakeDB:
    def __init__(self) -> None:
        self.rows: list[dict[str, str]] = []
        self._tokens: set[str] = set()

    def charge_user_idempotent(self, user_id: str, amount: str, token: str) -> bool:
        # Returns True → row was written (first call for this token).
        # Returns False → token already used, row was NOT written (safe retry).
        if token in self._tokens:
            return False
        self._tokens.add(token)
        self.rows.append({"user_id": user_id, "amount": amount, "token": token})
        return True

    def count(self) -> int:
        return len(self.rows)


# ── Exception used to simulate a crash ───────────────────────────────────────


class CrashAfterSideEffect(RuntimeError):
    pass


# ── State schema ──────────────────────────────────────────────────────────────


class FixedChargeState(TypedDict):
    # The idempotency key — set by issue_token before any DB write.
    # Once checkpointed it survives crashes and prevents duplicate charges.
    issued_token: str | None

    # operator.add on a list = append new items instead of replacing.
    charges: Annotated[list[str], operator.add]

    # operator.add on int = accumulate the total across retries.
    attempts: Annotated[int, operator.add]


# ── Graph builder ─────────────────────────────────────────────────────────────


def build_charge_graph_fixed(db: FakeDB, *, crash_first_attempt: bool = True):
    _state: dict[str, bool] = {"crashed": False}

    def issue_token(s: FixedChargeState) -> dict[str, Any]:
        # Runs before any DB write.
        # Generates a UUID and saves it to state immediately (checkpointed on return).
        if s.get("issued_token"):
            return {}  # already issued — don't overwrite on a resumed run
        return {"issued_token": uuid.uuid4().hex}

    def charge_node(s: FixedChargeState) -> dict[str, Any]:
        token = s["issued_token"]  # guaranteed to exist: issue_token ran first

        # charge_user_idempotent returns True only the very first time this
        # token is seen. On retry the token is already in the seen-set → False.
        wrote = db.charge_user_idempotent("u-1", "10.00", token=token)

        if crash_first_attempt and not _state["crashed"]:
            _state["crashed"] = True
            raise CrashAfterSideEffect("simulated crash after first charge attempt")

        # Only record the charge if this call actually wrote the row.
        return {
            "charges": ["u-1:10.00"] if wrote else [],
            "attempts": 1,
        }

    # Two-node graph: START → issue_token → charge → END
    # The checkpoint BETWEEN the two nodes is what makes crash recovery safe.
    builder = StateGraph(FixedChargeState)
    builder.add_node("issue_token", issue_token)
    builder.add_node("charge", charge_node)
    builder.add_edge(START, "issue_token")
    builder.add_edge("issue_token", "charge")
    builder.add_edge("charge", END)

    return builder.compile(checkpointer=InMemorySaver())


if __name__ == "__main__":
    from rich.console import Console
    from rich.panel import Panel
    from rich.rule import Rule

    console = Console(highlight=False)
    console.print(
        Rule(
            "[bold green]  BUG 2 — Mid-Step Checkpoint Corruption (fix: idempotency token)  [/bold green]",
            style="green",
        )
    )
    console.print(
        "  [dim]issue_token saves a UUID to state before any DB write. "
        "On retry the DB sees the same token and refuses to insert a duplicate.[/dim]\n"
    )

    db = FakeDB()
    graph = build_charge_graph_fixed(db, crash_first_attempt=True)
    config = {"configurable": {"thread_id": "demo"}}

    try:
        console.print(
            "  [dim]Attempt 1 — issue_token saves UUID to state, "
            "charge node crashes ...[/dim]"
        )
        graph.invoke(
            {"issued_token": None, "charges": [], "attempts": 0}, config=config
        )
    except CrashAfterSideEffect as exc:
        console.print(
            f"  [bold yellow]↯  simulated crash:[/bold yellow] [yellow]{exc}[/yellow]"
        )
        console.print(
            f"  [dim]DB rows after crash:[/dim] "
            f"[yellow]{db.count()}[/yellow] "
            f"[dim](token already saved in checkpoint)[/dim]"
        )

    console.print(
        "\n  [dim]Attempt 2 — resuming; DB rejects the duplicate token ...[/dim]"
    )
    final = graph.invoke(None, config=config)
    console.print(
        Panel(
            f"  DB rows: [green]{db.rows}[/green]\n"
            f"  Total DB charges: [green bold]{db.count()}[/green bold]  "
            "[bold green]← exactly once[/bold green]",
            title="[green]Fixed outcome[/green]",
            border_style="green",
        )
    )
