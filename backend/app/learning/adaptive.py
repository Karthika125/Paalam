"""Rule-based adaptive learning (team document, section 4.2).

These are initial prototype rules, not validated educational thresholds.
Change the constants below to adjust them during testing.
"""

from .schemas import AdaptResponse

LOW_BELOW = 40.0  # below this: more Malayalam
HIGH_ABOVE = 70.0  # above this: more English


def adapt(score_percent: float) -> AdaptResponse:
    if score_percent < LOW_BELOW:
        return AdaptResponse(
            score_percent=score_percent,
            language_balance="malayalam_heavy",
            learning_level="beginner",
            extra_examples=True,
            rule=f"Below {LOW_BELOW:g}%: more Malayalam, simpler explanations and additional examples.",
        )
    if score_percent > HIGH_ABOVE:
        return AdaptResponse(
            score_percent=score_percent,
            language_balance="english_heavy",
            learning_level="advanced",
            extra_examples=False,
            rule=f"Above {HIGH_ABOVE:g}%: more English, keeping Malayalam support where needed.",
        )
    return AdaptResponse(
        score_percent=score_percent,
        language_balance="balanced",
        learning_level="intermediate",
        extra_examples=False,
        rule=f"{LOW_BELOW:g} to {HIGH_ABOVE:g}%: balanced Malayalam and English explanation.",
    )
