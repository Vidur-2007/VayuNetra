"""Verification (B14): did the approved actions work?

Method       difference-in-differences (DiD) against the best-matched control ward:
             effect = (mean_post_T − mean_pre_T) − (mean_post_C − mean_pre_C), PM2.5 µg/m³ (negative = improvement)
Control      the candidate ward whose hourly PM2.5 correlates best with the treated ward in the pre-period
             (needs ≥ 12 overlapping hours and r ≥ 0.3); otherwise a plain before/after comparison, with a warning.
CI           95 % moving-block bootstrap (3 h blocks, 1000 resamples, fixed seed) — hourly air data are autocorrelated.
Curves       before/after as ForecastPoint[]: `observed` = treated ward; p50 = counterfactual (treated pre-mean plus
             the control's change); p10/p90 = p50 ± 1.28 × pre-period residual SD.
Weather      the weather-normalised trend (A's port) is compared when available; disagreement becomes a warning.
Warnings     no/weak control, < 24 h of post data, replay or simulated inputs, CI including zero.
"""
from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

import numpy as np

PRE_H, POST_H = 48, 24
MIN_OVERLAP = 12
MIN_CORR = 0.3
WEAK_CORR = 0.6
BLOCK = 3
N_BOOT = 1000
SEED = 20251020


def _hourly(rows) -> dict[datetime, float]:
    """{hour → mean value}: hourly means of Reading-like rows (several stations per hour are averaged)."""
    acc: dict[datetime, list[float]] = {}
    for r in rows:
        t = r["t"].replace(minute=0, second=0, microsecond=0)
        acc.setdefault(t, []).append(float(r["value"]))
    return {t: sum(v) / len(v) for t, v in acc.items()}


def _split(series: dict[datetime, float], t0: datetime) -> tuple[dict, dict]:
    pre = {t: v for t, v in series.items() if t0 - timedelta(hours=PRE_H) <= t < t0}
    post = {t: v for t, v in series.items() if t0 <= t < t0 + timedelta(hours=POST_H)}
    return pre, post


def correlation(a: dict, b: dict) -> tuple[float | None, int]:
    common = sorted(set(a) & set(b))
    if len(common) < MIN_OVERLAP:
        return None, len(common)
    x, y = np.array([a[t] for t in common]), np.array([b[t] for t in common])
    if x.std() == 0 or y.std() == 0:
        return None, len(common)
    return float(np.corrcoef(x, y)[0, 1]), len(common)


def _block_resample(vals: np.ndarray, rng: np.random.Generator) -> np.ndarray:
    n = len(vals)
    if n <= BLOCK:
        return vals[rng.integers(0, n, n)]
    starts = rng.integers(0, n - BLOCK + 1, math.ceil(n / BLOCK))
    return np.concatenate([vals[s:s + BLOCK] for s in starts])[:n]


def bootstrap_ci(groups: list[np.ndarray], stat, n: int = N_BOOT) -> tuple[float, float]:
    rng = np.random.default_rng(SEED)
    sims = [stat(*[_block_resample(g, rng) for g in groups]) for _ in range(n)]
    return float(np.percentile(sims, 2.5)), float(np.percentile(sims, 97.5))


def _r1(x):
    return round(float(x), 1)


def verify(treated: str, t0: datetime, treated_rows: list[dict], candidates: dict[str, list[dict]],
           normalised: list[dict] | None = None, origins: set[str] | None = None, simulated: bool = False,
           providers: list[str] | None = None, now: datetime | None = None) -> dict:
    """Rows are {"t": datetime, "value": float}. Returns a contract Verification dict."""
    t0 = t0.replace(minute=0, second=0, microsecond=0)
    T = _hourly(treated_rows)
    T_pre, T_post = _split(T, t0)
    warnings: list[str] = []
    if len(T_pre) < MIN_OVERLAP:
        warnings.append(f"Only {len(T_pre)} h of pre-action data for the treated ward; the comparison is weak.")
    if len(T_post) < POST_H:
        warnings.append(f"Only {len(T_post)} h of post-action data (24 h needed for a full comparison).")

    best, best_r = None, None
    for ward, rows in candidates.items():
        if ward == treated:
            continue
        C = _hourly(rows)
        C_pre, C_post = _split(C, t0)
        r, _ = correlation(T_pre, C_pre)
        if r is not None and r >= MIN_CORR and len(C_post) >= 3 and (best_r is None or r > best_r):
            best, best_r = ward, r
    method = "did" if best else "before_after"
    if not best:
        warnings.append("No comparison ward with a matching pre-period pattern: raw before/after only, which "
                        "cannot separate the actions from weather or other changes.")
    elif best_r < WEAK_CORR:
        warnings.append(f"The best comparison ward ({best}) matches only weakly before the actions (r = {best_r:.2f}).")

    pre_T, post_T = np.array(list(T_pre.values())), np.array(list(T_post.values()))
    if len(pre_T) == 0 or len(post_T) == 0:
        raise ValueError("not enough treated-ward data before and after the actions")
    if best:
        C_pre, C_post = _split(_hourly(candidates[best]), t0)
        pre_C, post_C = np.array(list(C_pre.values())), np.array(list(C_post.values()))
        effect = (post_T.mean() - pre_T.mean()) - (post_C.mean() - pre_C.mean())
        lo, hi = bootstrap_ci([pre_T, post_T, pre_C, post_C],
                              lambda a, b, c, d: (b.mean() - a.mean()) - (d.mean() - c.mean()))
        shift = {t: v - pre_C.mean() for t, v in {**C_pre, **C_post}.items()}
        common = sorted(set(T_pre) & set(C_pre))
        resid = np.array([T_pre[t] - (pre_T.mean() + shift[t]) for t in common]) if common else np.array([0.0])
    else:
        effect = post_T.mean() - pre_T.mean()
        lo, hi = bootstrap_ci([pre_T, post_T], lambda a, b: b.mean() - a.mean())
        shift = {}
        resid = pre_T - pre_T.mean()
    sd = float(resid.std()) if len(resid) > 1 else 0.0

    def point(t, v):
        cf = pre_T.mean() + shift.get(t, 0.0)
        return {"valid_at": t.strftime("%Y-%m-%dT%H:%M:%SZ"), "horizon_h": round((t - t0).total_seconds() / 3600, 1),
                "p10": _r1(cf - 1.2816 * sd), "p50": _r1(cf), "p90": _r1(cf + 1.2816 * sd), "observed": _r1(v)}

    before = [point(t, T_pre[t]) for t in sorted(T_pre)]
    after = [point(t, T_post[t]) for t in sorted(T_post)]

    if lo <= 0 <= hi:
        warnings.append("The 95 % interval includes zero: the change cannot be distinguished from no change.")
    if normalised:
        N = {r["t"].replace(minute=0, second=0, microsecond=0): float(r["value"]) for r in normalised}
        N_pre, N_post = _split(N, t0)
        if N_pre and N_post:
            wn = np.mean(list(N_post.values())) - np.mean(list(N_pre.values()))
            if np.sign(wn) != np.sign(effect) and abs(wn) > 1:
                warnings.append(f"The weather-normalised trend moves the other way ({wn:+.1f} µg/m³), so weather "
                                "may explain part of the change.")
    else:
        warnings.append("Weather-normalised trend not available for this ward.")
    if origins and "replay" in origins:
        warnings.append("Post-action data come from a replayed episode, not live readings.")
    if simulated:
        warnings.append("Some inputs come from simulated sensors.")

    now = now or datetime.now(timezone.utc)
    origin = "replay" if origins and "replay" in origins else "modelled"
    return {
        "method": method, "treated_ward": treated, **({"control_ward": best} if best else {}),
        "effect": _r1(effect), "ci_low": _r1(lo), "ci_high": _r1(hi), "before": before, "after": after,
        "warnings": warnings,
        "provenance": {"origin": origin, "provider": "vayunetra-verification@v1", "is_simulated": simulated,
                       "generated_at": now.strftime("%Y-%m-%dT%H:%M:%SZ"), "resolution": "ward",
                       "averaging_period": "1h", "observed_at": t0.strftime("%Y-%m-%dT%H:%M:%SZ"),
                       "uncertainty": {"kind": "interval", "low": _r1(lo), "high": _r1(hi),
                                       "note": f"95 % moving-block bootstrap ({BLOCK} h blocks, {N_BOOT} resamples)"},
                       "lineage": sorted(set(providers or []))[:6] + ([f"control:{best} r={best_r:.2f}"] if best else [])},
    }
