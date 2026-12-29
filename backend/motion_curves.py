"""Cutaway Lab Motion Language — deterministic easing curves & timing helpers.

Derived from `iart-ai/motion-skills` (`animation-principles`, `motion-art-direction`,
`animated-infographic`, `chart-animation`, `explainer-video`).

Tone cell: Kinetic-Sharp (crisp launch, silky deceleration settle, physical overshoot on pops).
"""

from __future__ import annotations

import math


def clamp(v: float, lo: float = 0.0, hi: float = 1.0) -> float:
    return max(lo, min(hi, v))


def cubic_bezier(t: float, x1: float, y1: float, x2: float, y2: float) -> float:
    """Evaluate a CSS cubic-bezier(x1, y1, x2, y2) curve accurately for t in [0, 1]."""
    t = clamp(t)
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0

    # Solve B_x(u) = t using Newton-Raphson with bisection safeguard
    def bx(u: float) -> float:
        inv = 1.0 - u
        return 3 * inv * inv * u * x1 + 3 * inv * u * u * x2 + u * u * u

    def dbx(u: float) -> float:
        inv = 1.0 - u
        return 3 * inv * inv * x1 + 6 * inv * u * (x2 - x1) + 3 * u * u * (1.0 - x2)

    u = t
    lo, hi = 0.0, 1.0
    for _ in range(7):
        err = bx(u) - t
        if abs(err) < 1e-4:
            break
        if err < 0:
            lo = u
        else:
            hi = u
        deriv = dbx(u)
        if abs(deriv) > 1e-5:
            cand = u - err / deriv
            if lo < cand < hi:
                u = cand
                continue
        u = 0.5 * (lo + hi)

    inv = 1.0 - u
    return 3 * inv * inv * u * y1 + 3 * inv * u * u * y2 + u * u * u


def ease_enter(t: float) -> float:
    """Primary entrance curve: cubic-bezier(0.16, 1, 0.3, 1) — fast launch, silky settle."""
    return cubic_bezier(t, 0.16, 1.0, 0.3, 1.0)


def ease_exit(t: float) -> float:
    """Exit curve: cubic-bezier(0.7, 0, 0.84, 0) — crisp acceleration out."""
    return cubic_bezier(t, 0.7, 0.0, 0.84, 0.0)


def ease_move(t: float) -> float:
    """Reposition curve: cubic-bezier(0.65, 0, 0.35, 1) — balanced in-out."""
    return cubic_bezier(t, 0.65, 0.0, 0.35, 1.0)


def ease_pop(t: float) -> float:
    """Branded pop/overshoot: cubic-bezier(0.34, 1.56, 0.64, 1) — physical weight & settle."""
    return cubic_bezier(t, 0.34, 1.56, 0.64, 1.0)


def spring_settle(t: float, stiffness: float = 180.0, damping: float = 14.0) -> float:
    """Damped harmonic spring for icon pops and impact rebounds (normalized t in [0, 1])."""
    t = clamp(t)
    if t <= 0.0:
        return 0.0
    if t >= 1.0:
        return 1.0
    omega = math.sqrt(stiffness)
    zeta = damping / (2.0 * omega)
    sec = t * 1.1  # maps [0,1] across ~1.1s natural settle window
    if zeta < 1.0:
        wd = omega * math.sqrt(1.0 - zeta * zeta)
        env = math.exp(-zeta * omega * sec)
        return 1.0 - env * (math.cos(wd * sec) + (zeta * omega / wd) * math.sin(wd * sec))
    return 1.0 - math.exp(-omega * sec) * (1.0 + omega * sec)


def window(t: float, start: float, duration: float) -> float:
    """Normalized progress [0, 1] inside a sub-window [start, start + duration]."""
    if duration <= 0.0:
        return 1.0 if t >= start else 0.0
    return clamp((t - start) / duration)


def stagger_t(t: float, index: int, count: int, span: float = 0.72, item_dur: float = 0.24) -> float:
    """Staggered reveal progress for sibling index out of count (consistent rhythm, capped span)."""
    step = span / max(1, count)
    return ease_enter(window(t, index * step, item_dur))


def follow_through_t(t: float, start: float, lag: float = 0.06, duration: float = 0.26) -> float:
    """Delayed secondary motion so shadows, labels, and callouts settle after the hero."""
    return ease_enter(window(t, start + lag, duration))
