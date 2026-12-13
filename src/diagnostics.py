"""Allowlisted diagnostics: never publish provider bodies or arbitrary exception text."""


class JudgeContractError(ValueError):
    MESSAGES = {
        "context_count": "Judge context relevance count mismatch.",
        "missing_evidence": "Supported claims need evidence.",
        "absent_evidence": "Judge cited evidence absent from the supplied context.",
        "claim_not_in_answer": "Judge claim text was not quoted from the candidate answer.",
        "invalid_structure": "Judge did not return a valid structured result.",
    }

    def __init__(self, code):
        self.code = code if code in self.MESSAGES else "invalid_structure"
        super().__init__(self.MESSAGES[self.code])


def safe_diagnostic(error, stage):
    if isinstance(error, JudgeContractError):
        return f"{stage}: {error.code}: {JudgeContractError.MESSAGES[error.code]}"
    # Never echo arbitrary messages, provider response bodies, or Pydantic input values.
    status = getattr(error, "status_code", None)
    suffix = f" (HTTP {status})" if isinstance(status, int) and 100 <= status <= 599 else ""
    return f"{stage}: {type(error).__name__}{suffix}: evaluation could not complete."
