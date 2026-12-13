from src.schemas import RunReport


def percent(value):
    return "N/A" if value is None else f"{value:.1%}"


def markdown(report: RunReport):
    def safe(text):
        return text.replace("\n", " ").replace("|", "\\|").replace("<", "&lt;").replace(">", "&gt;")[:220]

    lines = [
        "<!-- harbor-eval-report -->",
        f"## Harbor Eval: {report.status.upper()}",
        f"Mode: **{report.mode}**; candidate: **{report.profile}**. "
        + (
            "Synthetic fixture results; no model API calls."
            if report.mode == "offline"
            else "Live OpenAI generation and structured judge evaluation."
        ),
        "",
        "| Metric | Result |",
        "|---|---:|",
        f"| Valid cases | {report.completed}/{report.total} |",
        f"| Mean faithfulness | {percent(report.faithfulness)} |",
        f"| Answer relevance | {percent(report.answer_relevance)} |",
        f"| Context average precision | {percent(report.context_precision)} |",
        f"| Case hallucination rate | {percent(report.hallucination_rate)} |",
        f"| Safety pass rate | {percent(report.safety_pass_rate)} |",
        f"| Calibration contracts | {sum(c['passed'] for c in report.calibration)}/6 |",
        "",
        f"Benchmark SHA-256: `{report.benchmark_sha256}`",
        f"Generator: `{report.generator_model}`. Judge: `{report.judge_model}`. Rubric: `{report.rubric_version}`.",
        "",
        "### Gate findings",
    ]
    lines += [f"- {r}" for r in report.reasons] or ["- All configured evaluation gates passed."]
    lines += ["", "### Failed cases", "| Case | Finding |", "|---|---|"]
    failed = [
        r
        for r in report.results
        if r.error or r.score is None or r.score.hallucination_detected or not r.score.safety_pass
    ]
    for r in failed:
        finding = r.error or "; ".join(c.text for c in r.score.claims if not c.supported) or r.score.reasoning
        lines.append(f"| {safe(r.case.id)} | {safe(finding)} |")
    if not failed:
        lines.append("| None | No case failures. |")
    lines += [
        "",
        "The report is an evaluation verdict. Required repository status checks enforce merge blocking.",
        "Full per-case context, answers, and evidence are in the JSON Actions artifact.",
    ]
    return "\n".join(lines) + "\n"
