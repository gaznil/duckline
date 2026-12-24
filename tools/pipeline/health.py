"""How each agent does across jobs, what each job cost, the results log line, and past winners for the critic.
Demo jobs never count in the numbers or as winners; they are still logged."""
from datetime import datetime, timezone

from tools.pipeline.job import parse_dt

DEMO = "demo"


def agent_health(jobs):
    """One row per agent, worst first. runs and keptBest include results a later reject dropped.
    overruleRate = owner rejects of a critic-passed round / critic-passed rounds (rounds dropped by a style
    switch do not count there)."""
    stats = {}
    for j in jobs:
        if j.get("workflow") == DEMO:
            continue
        for agent, h in j.get("history", {}).items():
            s = stats.setdefault(agent, {"runs": 0, "rounds": 0, "kept": 0, "scores": [], "rejects": 0,
                                         "overruled": 0, "critic_passes": 0})
            rounds = h.get("rounds", []) + h.get("rejected", [])
            s["runs"] += h.get("past_runs", 0) + ("result" in h)
            s["rounds"] += len(rounds)
            s["kept"] += h.get("past_kept", 0) + (h.get("result") == "kept_best")
            s["scores"] += [r["score"] for r in rounds if r.get("score") is not None]
            s["rejects"] += h.get("rejects", 0)
            s["overruled"] += h.get("overruled", 0)
            s["critic_passes"] += sum(1 for r in rounds if r.get("critic") is not None and r.get("passed")
                                      and not r.get("switched"))
    rows = [{"agent": a, "runs": s["runs"],
             "avgScore": round(sum(s["scores"]) / len(s["scores"]), 1) if s["scores"] else None,
             "roundsPerRun": round(s["rounds"] / s["runs"], 1) if s["runs"] else None,
             "keptBest": s["kept"], "rejects": s["rejects"],
             "overruleRate": round(s["overruled"] / s["critic_passes"], 2) if s["critic_passes"] else None}
            for a, s in stats.items()]
    return sorted(rows, key=lambda r: (-r["keptBest"], -(r["overruleRate"] or 0),
                                       r["avgScore"] if r["avgScore"] is not None else 99))


def job_costs(jobs):
    out = []
    for j in jobs:
        if j.get("workflow") == DEMO:
            continue
        tokens = [r.get("tokens") for h in j.get("history", {}).values()
                  for r in h.get("rounds", []) + h.get("rejected", []) if r.get("tokens")]
        out.append({"job": j["id"], "workflow": j["workflow"], "calls": j.get("calls", 0),
                    "maxCalls": j.get("max_calls"), "tokens": sum(tokens) if tokens else None})
    return out


def log_line(job, now_iso):
    d = job.get("data", {})
    winner = d.get("winner")
    return {"job": job["id"], "workflow": job["workflow"], "account": d.get("account"), "topic": d.get("topic"),
            "goal": d.get("goal"), "sent": d.get("sent"), "publishedAt": d.get("published_at"),
            "metrics": d.get("metrics"), "verdict": d.get("verdict"), "lessons": d.get("lessons"),
            "winner": winner if winner is None else str(winner), "calls": job.get("calls", 0),
            "outputs": {"script": d.get("script"), "storyboard": (d.get("storyboard") or {}).get("contact"),
                        "cover": (d.get("cover") or {}).get("png")},
            "loggedAt": now_iso}


def _logged(line):
    at = line.get("loggedAt")
    return parse_dt(at) if at else datetime.min.replace(tzinfo=timezone.utc)


def top_winners(lines, agent, account=None, n=1):
    """The account's best past output(s) for one agent, by verdict.score (mean of signal multiples vs own median).
    The critic's vs_top compares against the single best (n=1); `winners --n 3` lists more for the owner.
    Each job counts once, by its newest line. Equal scores: the newest loggedAt first."""
    newest = {}
    for ln in lines:
        if ln.get("job") not in newest or _logged(ln) >= _logged(newest[ln.get("job")]):
            newest[ln.get("job")] = ln
    scored = [ln for ln in newest.values() if ln.get("workflow") != DEMO and (ln.get("verdict") or {}).get("score") is not None
              and (ln.get("outputs") or {}).get(agent) and (account is None or ln.get("account") == account)]
    scored.sort(key=lambda ln: (ln["verdict"]["score"], _logged(ln)), reverse=True)
    return [{"job": ln["job"], "score": ln["verdict"]["score"], "output": ln["outputs"][agent]} for ln in scored[:n]]
