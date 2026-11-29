#!/usr/bin/env python3
"""Browser-based visual + interaction check for the FreeCell UI.

This is *not* a unit test. It boots the real app in headless Chromium, measures
real layout geometry, drives real mouse/keyboard input, and saves screenshots
so a human (or an agent) can look at the result.

Why it exists
-------------
The old frontend tests only grepped source files. That cannot catch the class
of bugs that actually hurt this project: cards rendered off-screen, columns
overlapping, drag-and-drop that silently does nothing, animations that never
run. This script can.

Usage
-----
    uv run --with playwright python scripts/visual_check.py
    uv run --with playwright python scripts/visual_check.py --url http://localhost:8000
    uv run --with playwright python scripts/visual_check.py --out .artifacts/ux

Exit code is 0 only if every *hard* assertion passes. Aesthetic review is still
a human job: open the PNGs in the output directory.

Requires a Chromium binary. Resolution order:
    1. $CHROMIUM_PATH
    2. `playwright install chromium` cache
    3. chromium / chromium-browser / google-chrome on $PATH
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from dataclasses import dataclass, field
from math import hypot
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

JS_GEOMETRY = """
async () => {
  // The fan minimum lives with the card face; import it instead of copying it.
  const { CORNER_INDEX_H } = await import('/js/core/cards.js');
  const rect = (el) => {
    const r = el.getBoundingClientRect();
    return { x: Math.round(r.x), y: Math.round(r.y), w: Math.round(r.width), h: Math.round(r.height) };
  };
  const table = document.getElementById('table');
  const piles = [...table.querySelectorAll('.pile')];
  const byType = (type) => piles.filter((p) => p.dataset.type === type)
    .sort((a, b) => Number(a.dataset.index) - Number(b.dataset.index));
  const cardsIn = (pile) => [...pile.querySelectorAll('.card')];
  const cards = piles.flatMap(cardsIn);
  const columns = byType('tableau').map((p) => {
    const own = cardsIn(p).map(rect);
    return {
      ...rect(p),
      n: own.length,
      cardLeft: own.length ? Math.min(...own.map((r) => r.x)) : null,
      cardRight: own.length ? Math.max(...own.map((r) => r.x + r.w)) : null,
      cardTop: own.length ? Math.min(...own.map((r) => r.y)) : null,
      cardBottom: own.length ? Math.max(...own.map((r) => r.y + r.h)) : null,
      // Fan pitch between consecutive cards: how much of a covered card is
      // actually visible to the player.
      strides: own.slice(1).map((r, i) => r.y - own[i].y),
    };
  });
  return {
    viewport: [innerWidth, innerHeight],
    scroll: [document.documentElement.scrollWidth, document.documentElement.scrollHeight],
    cards: cards.map(rect),
    columns,
    freeCells: byType('freecell').map(rect),
    foundations: byType('foundation').map(rect),
    selectedCount: table.querySelectorAll('.card.selected').length,
    legalCount: table.querySelectorAll('.pile.legal').length,
    cardCount: cards.length,
    svgCount: table.querySelectorAll('.card svg').length,
    cardW: cards.length ? Math.round(cards[0].getBoundingClientRect().width) : 0,
    cardH: cards.length ? Math.round(cards[0].getBoundingClientRect().height) : 0,
    animations: document.getAnimations().length,
    cornerIndexH: CORNER_INDEX_H,
  };
}
"""

JS_LEGAL_PILES = """
() => [...document.querySelectorAll('#table .pile.legal')].map((p) => ({
  type: p.dataset.type, index: Number(p.dataset.index),
}))
"""

JS_LEGAL_GLOW = """
() => {
  const piles = [...document.querySelectorAll('#table .pile.legal')];
  const mismatched = piles.filter((p) => {
    const cards = p.querySelectorAll('.card');
    if (!cards.length) return false;
    return !cards[cards.length - 1].classList.contains('legal-target');
  }).length;
  return {
    legal: piles.length,
    mismatched,
    marked: document.querySelectorAll('#table .card.legal-target').length,
  };
}
"""

JS_PILE_CENTRE = """
(pile) => {
  const el = document.querySelector(`#table .pile[data-type="${pile.type}"][data-index="${pile.index}"]`);
  if (!el) return null;
  const r = el.getBoundingClientRect();
  return [r.x + r.width / 2, r.y + Math.min(22, r.height / 2)];
}
"""


@dataclass
class Report:
    checks: list[tuple[str, bool, str]] = field(default_factory=list)
    shots: list[Path] = field(default_factory=list)

    def check(self, name: str, ok: bool, detail: str = "") -> bool:
        self.checks.append((name, bool(ok), detail))
        print(f"  [{'PASS' if ok else 'FAIL'}] {name}{' — ' + detail if detail else ''}")
        return ok

    def failed(self) -> list[tuple[str, bool, str]]:
        return [c for c in self.checks if not c[1]]


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def menu_labels(page, menu: str = "Game") -> list[str]:
    """Open one top-level menu, read its item labels, and close it again."""
    page.get_by_role("button", name=menu, exact=True).click()
    labels = page.eval_on_selector_all(".menu.open .menu-item .label", "(els) => els.map((el) => el.textContent)")
    page.keyboard.press("Escape")
    return [str(label) for label in labels]


def page_state(page) -> dict:
    """The position as the browser holds it.

    The server keeps no game any more, so the audit reads the store the UI is
    actually rendering instead of asking the backend what it thinks.
    """
    return page.evaluate("() => globalThis.freecell.store.state")


def wait_ready(page, timeout: int = 5000) -> None:
    page.wait_for_function("() => Boolean(globalThis.freecell?.store?.state)", timeout=timeout)


def shape(state: dict) -> tuple:
    return (
        tuple(len(c) for c in state["tableau"]),
        tuple(len(c) for c in state["foundations"]),
        sum(1 for c in state["freeCells"] if c),
    )


def layout_shape(state: dict) -> tuple:
    return (
        state.get("gameNumber"),
        tuple(tuple(c["id"] for c in col) for col in state["tableau"]),
    )


def locate_chromium() -> str | None:
    env = os.environ.get("CHROMIUM_PATH")
    if env and Path(env).exists():
        return env
    for name in ("chromium", "chromium-browser", "google-chrome", "google-chrome-stable"):
        found = shutil.which(name)
        if found:
            return found
    cache = Path.home() / ".cache" / "ms-playwright"
    if cache.exists():
        for p in sorted(cache.glob("chromium-*/chrome-linux*/chrome")):
            return str(p)
    return None


def start_server(env_extra: dict[str, str] | None = None) -> tuple[subprocess.Popen, str]:
    port = free_port()
    base = f"http://127.0.0.1:{port}"
    proc = subprocess.Popen(
        ["uv", "run", "uvicorn", "main:app", "--port", str(port), "--log-level", "warning"],
        cwd=ROOT,
        env={**os.environ, **(env_extra or {})},
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    for _ in range(100):
        try:
            urllib.request.urlopen(base + "/", timeout=0.5).read(1)
            return proc, base
        except Exception:
            if proc.poll() is not None:
                raise SystemExit("uvicorn exited before the app became reachable")
            time.sleep(0.1)
    proc.terminate()
    raise SystemExit("timed out waiting for uvicorn")


def settle(page, timeout: int = 3000) -> None:
    """Wait until CSS/WAAPI card animations have finished.

    Hit-testing follows transforms, so clicking a card mid-animation can land
    on a neighbour. Real users can too; the app blocks input during the deal
    animation, and the harness waits for it to end.
    """
    try:
        page.wait_for_function(
            "() => document.getAnimations().length === 0 "
            "&& !document.getElementById('table').classList.contains('animating')",
            timeout=timeout,
        )
    except Exception:
        pass
    page.wait_for_timeout(60)


def card_point(page, column: int, from_bottom: int = 0):
    """Viewport point inside the visible strip of a tableau card."""
    return page.evaluate(
        """([col, fromBottom]) => {
          const pile = document.querySelector(`#table .pile[data-type="tableau"][data-index="${col}"]`);
          if (!pile) return null;
          const cards = [...pile.querySelectorAll('.card')];
          const target = cards[cards.length - 1 - fromBottom];
          if (!target) return null;
          const r = target.getBoundingClientRect();
          return [r.x + r.width * 0.35, r.y + Math.min(7, r.height / 2)];
        }""",
        [column, from_bottom],
    )


def find_occupied_target(page, seeds=(2024, 777, 12345, 4242, 99, 31337)):
    """Deal until a card can land on an occupied column; select it.

    Needed to prove the destination *card* glows, not just the dashed slot of
    an empty pile (which is what the first legal target usually is).
    """
    for seed in seeds:
        page.evaluate("(s) => window.freecell.store.deal(s)", seed)
        settle(page)
        info = page.evaluate(
            """() => {
              const s = window.freecell.store;
              for (let ci = 0; ci < 8; ci += 1) {
                const col = s.state.tableau[ci];
                if (!col.length) continue;
                const cardIndex = col.length - 1;
                s.setSelection({ pile: { type: 'tableau', index: ci }, cardIndex, numCards: 1 });
                const legal = s.legalTargets();
                const target = legal.find((t) => t.type === 'tableau' && s.state.tableau[t.index].length);
                if (target) return { column: ci, cardIndex, target, legal: legal.length };
                s.deselect();
              }
              return null;
            }"""
        )
        if info:
            return info
    return None


def find_legal_click_move(page):
    """Select cards until one exposes a legal destination; return the pair.

    Deliberately done through the UI (click + inspect `.pile.legal`) so the
    check exercises the same code path a player does.
    """
    for col in range(8):
        point = card_point(page, col)
        if not point:
            continue
        page.mouse.click(*point)
        page.wait_for_timeout(120)
        legal = page.evaluate(JS_LEGAL_PILES)
        if legal:
            dest = page.evaluate(JS_PILE_CENTRE, legal[0])
            return {"source": point, "dest": dest, "target": legal[0], "column": col}
        page.keyboard.press("Escape")
        page.wait_for_timeout(60)
    return None


def audit_layout(report: Report, geo: dict, label: str) -> None:
    vw, vh = geo["viewport"]
    report.check(
        f"{label}: no page overflow",
        geo["scroll"][0] <= vw and geo["scroll"][1] <= vh,
        f"scroll={geo['scroll']} viewport={geo['viewport']}",
    )
    off = [c for c in geo["cards"] if c["x"] < 0 or c["y"] < 0 or c["x"] + c["w"] > vw or c["y"] + c["h"] > vh]
    report.check(f"{label}: all cards fully inside viewport", not off, f"{len(off)} clipped")
    cols = [c for c in geo["columns"] if c["cardLeft"] is not None]
    overlaps = sum(1 for a, b in zip(cols, cols[1:]) if a["cardRight"] > b["cardLeft"] + 1)
    report.check(f"{label}: no column overlap", overlaps == 0, f"{overlaps} pair(s)")
    report.check(f"{label}: 52 cards rendered", geo["cardCount"] == 52, f"got {geo['cardCount']}")
    report.check(f"{label}: every card has a vector face", geo["svgCount"] == 52, f"{geo['svgCount']} svg")
    tall = max((c["n"] for c in geo["columns"]), default=0)
    report.check(
        f"{label}: cards are legible (>= 40px wide)",
        geo["cardW"] >= 40,
        f"card {geo['cardW']}x{geo['cardH']}px, tallest column {tall}",
    )
    # The face-up row is two groups, not eight even slots: the free cells and the
    # foundations have to be visibly separated.
    fc, fo = geo["freeCells"], geo["foundations"]
    inner = fc[1]["x"] - (fc[0]["x"] + fc[0]["w"])
    between = fo[0]["x"] - (fc[3]["x"] + fc[3]["w"])
    report.check(
        f"{label}: free cells and foundations read as two groups",
        inner >= 3 and between >= inner * 3,
        f"inner gap {inner}px, group gap {between}px",
    )
    # A covered card must show rank *and* suit, not a clipped rank: the fan
    # pitch has to clear the corner index of the face.
    need = geo["cardH"] * geo["cornerIndexH"]
    strides = [s for c in geo["columns"] for s in c["strides"]]
    worst = min(strides) if strides else need
    report.check(
        f"{label}: covered cards expose rank and suit",
        worst >= need - 1,
        f"fan {worst:.0f}px of {geo['cardH']}px card, need {need:.0f}px",
    )


def run(args: argparse.Namespace) -> int:
    from playwright.sync_api import sync_playwright

    outdir = Path(args.out)
    outdir.mkdir(parents=True, exist_ok=True)
    proc, base = (None, args.url)
    if not args.url:
        proc, base = start_server()
    print(f"serving {base}")

    exe = locate_chromium()
    report = Report()
    viewports = []
    for spec in args.viewports.split(","):
        spec = spec.strip()
        if not spec:
            continue
        width, _, height = spec.partition("x")
        viewports.append((int(width), int(height)))
    if not viewports:
        viewports = [(args.width, args.height)]

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(executable_path=exe, headless=True, args=["--no-sandbox"])
            console_errors: list[str] = []

            # ---- 1. layout across viewports ----
            print("\nlayout:")
            geo = None
            for width, height in viewports:
                page = browser.new_page(viewport={"width": width, "height": height})
                page.on(
                    "console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None
                )
                page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
                page.goto(base, wait_until="networkidle")
                wait_ready(page)
                page.wait_for_timeout(args.settle)
                geo = page.evaluate(JS_GEOMETRY)
                audit_layout(report, geo, f"{width}x{height}")
                if (width, height) == viewports[-1]:
                    path = outdir / f"01-layout-{width}x{height}.png"
                    page.screenshot(path=str(path))
                    report.shots.append(path)
                else:
                    path = outdir / f"01-layout-{width}x{height}.png"
                    page.screenshot(path=str(path))
                    report.shots.append(path)
                page.close()

            # ---- 2. interactions (default viewport) ----
            page = browser.new_page(viewport={"width": args.width, "height": args.height})
            page.on("console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None)
            page.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
            page.goto(base, wait_until="networkidle")
            wait_ready(page)
            page.wait_for_timeout(args.settle)
            page.evaluate("() => window.freecell.store.deal(12345)")
            settle(page)

            def shot(name: str) -> None:
                path = outdir / f"{name}.png"
                page.screenshot(path=str(path))
                report.shots.append(path)

            shot("02-initial")

            print("\nselection + click-to-move:")
            found = find_legal_click_move(page)
            report.check("clicking a card selects it and marks legal targets", bool(found))
            shot("03-selected")
            if found:
                # Every legal landing must be visible, including occupied piles
                # where the dashed slot is hidden behind the cards.
                glow = page.evaluate(JS_LEGAL_GLOW)
                report.check(
                    "occupied legal piles glow on their top card",
                    glow["mismatched"] == 0,
                    f"{glow['legal']} legal pile(s), {glow['marked']} card(s) marked",
                )
                shot("03b-legal-targets")
                before = shape(page_state(page))
                page.mouse.click(*found["dest"])
                page.wait_for_timeout(500)
                moved = shape(page_state(page)) != before
                report.check("click source then click destination moves the card", moved)
                shot("04-click-move")
                if moved:
                    page.keyboard.press("Control+z")
                    page.wait_for_timeout(400)
                    report.check("Ctrl+Z undoes the click-move", shape(page_state(page)) == before)

                # A slow second click on the same card cancels instead of moving.
                page.mouse.click(*found["source"])
                page.wait_for_timeout(450)
                page.mouse.click(*found["source"])
                page.wait_for_timeout(250)
                selected = page.evaluate("() => document.querySelectorAll('#table .card.selected').length")
                report.check("clicking the selected card again deselects it", selected == 0)
                report.check("the second click does not move anything", shape(page_state(page)) == before)

            print("\nlegal target preview:")
            occupied = find_occupied_target(page)
            if occupied:
                glow = page.evaluate(JS_LEGAL_GLOW)
                report.check(
                    "a card that can land on a pile glows on the destination card",
                    glow["marked"] > 0 and glow["mismatched"] == 0,
                    f"{glow['legal']} legal pile(s), {glow['marked']} card(s) marked",
                )
                shot("03c-occupied-target")
                page.keyboard.press("Escape")
            else:
                report.check("a card that can land on a pile glows on the destination card", False, "no scenario")

            print("\nkeyboard:")
            before = layout_shape(page_state(page))
            page.keyboard.press("F2")
            page.wait_for_timeout(700)
            settle(page)
            report.check("F2 deals a new game", layout_shape(page_state(page)) != before)
            before = layout_shape(page_state(page))
            page.keyboard.press("F3")
            page.wait_for_timeout(700)
            settle(page)
            report.check("F3 restarts the same deal", layout_shape(page_state(page)) == before)
            shot("05-after-keys")

            print("\nkeyboard-only play:")
            page.evaluate("() => window.freecell.store.deal(5150)")
            settle(page)
            before = shape(page_state(page))
            page.keyboard.press("1")  # focus column 1
            page.keyboard.press("Enter")  # select its top card
            selected = page.evaluate("() => document.querySelectorAll('#table .card.selected').length")
            report.check("keyboard selects a card", selected > 0)
            page.keyboard.press("Enter")  # second Enter: deselect
            page.wait_for_timeout(120)
            selected = page.evaluate("() => document.querySelectorAll('#table .card.selected').length")
            report.check("a second Enter deselects", selected == 0)
            page.keyboard.press("Enter")  # select again
            page.keyboard.press(" ")  # Space: smart move
            page.wait_for_timeout(600)
            settle(page)
            report.check("Space sends the selected card home", shape(page_state(page)) != before)
            page.keyboard.press("Escape")
            report.check(
                "Escape clears the selection",
                page.evaluate("() => document.querySelectorAll('#table .card.selected').length") == 0,
            )

            print("\nhint:")
            page.keyboard.press("h")
            page.wait_for_timeout(400)
            hint_cards = page.evaluate("() => document.querySelectorAll('#table .card.hinted').length")
            report.check("H highlights a concrete move", hint_cards > 0, f"{hint_cards} card(s)")
            shot("06-hint")

            print("\ndouble-click:")
            page.evaluate("() => window.freecell.store.deal(777)")
            settle(page)
            before = shape(page_state(page))
            point = card_point(page, 0)
            if point:
                page.mouse.dblclick(*point)
                page.wait_for_timeout(700)
                report.check("double-click moves a card", shape(page_state(page)) != before)
            shot("07-dblclick")

            print("\ndrag:")
            page.evaluate("() => window.freecell.store.deal(2024)")
            settle(page)
            found = find_legal_click_move(page)
            if found:
                page.keyboard.press("Escape")
                page.wait_for_timeout(100)
                before = shape(page_state(page))
                src = found["source"]
                dst = found["dest"]
                page.mouse.move(*src)
                page.mouse.down()
                page.wait_for_timeout(60)
                steps = 14
                for i in range(1, steps + 1):
                    page.mouse.move(
                        src[0] + (dst[0] - src[0]) * i / steps,
                        src[1] + (dst[1] - src[1]) * i / steps,
                    )
                    page.wait_for_timeout(20)
                    if i == steps // 2:
                        lifted = page.evaluate(
                            "() => document.querySelectorAll('#table .drag-layer.visible .card').length"
                        )
                        report.check("drag lifts the card(s) into a floating layer", lifted > 0, f"{lifted} lifted")
                        shot("08-dragging")
                moving = page.evaluate(
                    "() => { const d = window.freecell.board.drag; return d?.stack?.[0]?.id || null; }"
                )
                origin = page.evaluate(
                    """(id) => {
                      const el = document.querySelector(`#table .card[data-id="${id}"]`);
                      const r = el.getBoundingClientRect();
                      return [r.left + r.width / 2, r.top + r.height / 2];
                    }""",
                    moving,
                )
                target = page.evaluate(JS_PILE_CENTRE, found["target"])
                page.mouse.up()
                # Wait for the first animated frame and see where the card is.
                start = page.evaluate(
                    """async (id) => {
                      const el = document.querySelector(`#table .card[data-id="${id}"]`);
                      // Only WAAPI transform animations count; a CSS box-shadow
                      // transition must not be mistaken for the card flight.
                      const flights = () => (el ? el.getAnimations() : []).filter(
                        (a) => (a.effect?.getKeyframes?.() || []).some((k) => k.transform),
                      );
                      const t0 = performance.now();
                      while (performance.now() - t0 < 600) {
                        if (flights().length) {
                          const r = el.getBoundingClientRect();
                          return [r.left + r.width / 2, r.top + r.height / 2];
                        }
                        await new Promise((resolve) => requestAnimationFrame(resolve));
                      }
                      return null;
                    }""",
                    moving,
                )
                if start and origin and target:
                    to_target = hypot(start[0] - target[0], start[1] - target[1])
                    to_origin = hypot(start[0] - origin[0], start[1] - origin[1])
                    report.check(
                        "drop animates from where the card was released",
                        to_target < to_origin * 0.6,
                        f"release->target {to_target:.0f}px vs release->origin {to_origin:.0f}px",
                    )
                else:
                    report.check("drop animates from where the card was released", False, "no animated frame")
                page.wait_for_timeout(600)
                report.check(
                    "pointer drag moves the card",
                    shape(page_state(page)) != before,
                    f"{before} -> {shape(page_state(page))}",
                )
                shot("09-after-drag")
            else:
                report.check("drag scenario available", False)

            print("\nresume after reload:")
            page.evaluate("() => window.freecell.store.deal(4242)")
            settle(page)
            saved = layout_shape(page_state(page))
            page.reload(wait_until="networkidle")
            settle(page)
            restored = layout_shape(page_state(page))
            report.check("reload resumes the saved position", restored == saved, str(restored[0]))
            shot("10-resumed")

            print("\nanimation:")
            page.evaluate("() => window.freecell.store.deal(31337)")
            settle(page)
            before = shape(page_state(page))
            point = card_point(page, 0)
            if point:
                page.mouse.dblclick(*point)
                anims = 0
                for _ in range(12):
                    page.wait_for_timeout(25)
                    anims = max(anims, page.evaluate("() => document.getAnimations().length"))
                report.check("a move animates (cards in flight)", anims > 0, f"max {anims} animation(s)")
            shot("11-final")

            print("\nrecords (off by default):")
            labels = menu_labels(page, "Game")
            report.check(
                "no Records item when the server keeps no records",
                not any("Records" in label for label in labels),
                ", ".join(labels),
            )
            report.check(
                "no seed-history chip when records are disabled",
                page.evaluate("() => document.getElementById('chip-seed')?.hidden !== false"),
            )

            # ---- records enabled: a throwaway database, the real server -------
            # The rows are written straight through the store, not through
            # /api/results: a genuine 52-card win is a solver problem (ROADMAP
            # A4). Verification has its own pytest coverage; this audits the UI
            # that reads and renders the rows, and stubs the one submit call.
            print("\nrecords (enabled):")
            sys.path.insert(0, str(ROOT))
            from records import Records  # noqa: PLC0415 - audit-only import

            def audit_action(index: int) -> dict:
                return {
                    "move": {
                        "source_type": "tableau",
                        "source_idx": index % 8,
                        "target_type": "freecell",
                        "target_idx": 0,
                        "num_cards": 1,
                    },
                    "auto": [],
                }

            db_dir = Path(tempfile.mkdtemp(prefix="freecell-audit-"))
            db_path = db_dir / "freecell.db"
            seeded = Records(db_path)
            for name, seed, moves, elapsed in (
                ("Ada", 617, 88, 192_000),
                ("Ada", 5150, 102, 260_000),
                ("Bob", 617, 140, 400_000),
            ):
                seeded.record(
                    name=name,
                    seed=seed,
                    steps=[audit_action(i) for i in range(moves)],
                    elapsed_ms=elapsed,
                )
            seeded.close()

            proc2, base2 = start_server({"FREECELL_DB": str(db_path)})
            try:
                page2 = browser.new_page(viewport={"width": args.width, "height": args.height})
                page2.on(
                    "console", lambda m: console_errors.append(f"{m.type}: {m.text}") if m.type == "error" else None
                )
                page2.on("pageerror", lambda e: console_errors.append(f"pageerror: {e}"))
                page2.goto(base2, wait_until="networkidle")
                wait_ready(page2)
                page2.wait_for_timeout(args.settle)

                report.check(
                    "Records is offered when the server keeps records",
                    any("Records" in label for label in menu_labels(page2, "Game")),
                )

                page2.evaluate("() => window.freecell.store.deal(617)")
                settle(page2)
                page2.wait_for_function("() => !document.getElementById('chip-seed')?.hidden", timeout=4000)
                chip = page2.inner_text("#chip-seed")
                report.check("the seed chip summarises the recorded deal", "88 moves" in chip, chip)

                page2.get_by_role("button", name="Game", exact=True).click()
                page2.locator(".menu.open .menu-item", has_text="Records").click()
                page2.wait_for_selector("#records-body table tbody tr")
                rows = page2.eval_on_selector_all(
                    "#records-body table tbody tr",
                    "(els) => els.map((tr) => [...tr.children].map((td) => td.textContent))",
                )
                report.check(
                    "the moves board lists one best game per player",
                    rows and rows[0][:3] == ["#1", "Ada", "88 moves"],
                    " | ".join(" ".join(row) for row in rows[:2]),
                )
                page2.set_viewport_size({"width": 390, "height": 844})
                page2.wait_for_timeout(200)
                fits = page2.evaluate(
                    "() => { const d = document.getElementById('dlg-records');"
                    " const r = d.getBoundingClientRect();"
                    " return r.left >= 0 && r.right <= innerWidth"
                    " && document.documentElement.scrollWidth <= innerWidth; }"
                )
                report.check("the records dialog fits a portrait phone", fits)
                page2.set_viewport_size({"width": args.width, "height": args.height})
                page2.get_by_role("tab", name="Most games").click()
                page2.wait_for_timeout(300)
                games = page2.eval_on_selector_all(
                    "#records-body table tbody tr",
                    "(els) => els.map((tr) => [...tr.children].map((td) => td.textContent))",
                )
                report.check(
                    "the games board orders by games solved",
                    games and games[0][:3] == ["#1", "Ada", "2"],
                    " | ".join(" ".join(row) for row in games[:2]),
                )
                shot_path = outdir / "12-records.png"
                page2.screenshot(path=str(shot_path))
                report.shots.append(shot_path)
                page2.keyboard.press("Escape")

                # Win the game on paper and check the offer, with the submit
                # call stubbed: the dialog must work when the server says yes.
                page2.route(
                    "**/api/results",
                    lambda route: route.fulfill(
                        status=200,
                        content_type="application/json",
                        body=json.dumps(
                            {
                                "player": {"id": 1, "name": "Ada"},
                                "result": {
                                    "id": 9,
                                    "seed": 617,
                                    "moves": 88,
                                    "timeMs": 192_000,
                                    "createdAt": 1_700_000_000,
                                },
                                "duplicate": False,
                                "rank": 1,
                                "seedBest": {"player": "Ada", "moves": 88, "timeMs": 192_000},
                            }
                        ),
                    ),
                )
                page2.evaluate(
                    "() => { const s = globalThis.freecell.store; s.hasWon = false;"
                    " s._setState({ ...s.state, win: true }, 'audit'); }"
                )
                page2.wait_for_selector("#dlg-win[open]")
                offered = page2.eval_on_selector("#win-record", "(el) => !el.hidden")
                report.check("the win dialog offers to record the game", offered)
                page2.fill("#record-name", "Ada")
                page2.click("#record-save")
                page2.wait_for_function(
                    "() => (document.getElementById('record-status')?.textContent || '').startsWith('You are')",
                    timeout=4000,
                )
                status = page2.inner_text("#record-status")
                report.check("a recorded result shows the player's placement", "1st" in status, status)
                shot_path = outdir / "13-recorded.png"
                page2.screenshot(path=str(shot_path))
                report.shots.append(shot_path)
                page2.close()
            finally:
                proc2.terminate()
                proc2.wait(timeout=10)

            print("\nconsole:")
            hard = [e for e in console_errors if "favicon" not in e and "404" not in e]
            report.check("no JS console errors", not hard, "; ".join(hard[:3]))

            browser.close()
    finally:
        if proc:
            proc.terminate()
            proc.wait(timeout=10)

    print(f"\n{len(report.shots)} screenshot(s) in {outdir}")
    print(json.dumps({"checks": len(report.checks), "failed": len(report.failed())}, indent=1))
    return 1 if report.failed() else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--url", help="check an already-running server instead of booting one")
    ap.add_argument("--out", default=str(ROOT / ".artifacts" / "ux"))
    ap.add_argument("--width", type=int, default=1440)
    ap.add_argument("--height", type=int, default=900)
    ap.add_argument("--viewports", default="1280x720,1440x900,1920x1080,390x844")
    ap.add_argument("--settle", type=int, default=700, help="ms to wait after load")
    return run(ap.parse_args())


if __name__ == "__main__":
    sys.exit(main())
