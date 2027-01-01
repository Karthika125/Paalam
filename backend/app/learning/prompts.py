"""Prompt templates. Every prompt grounds the model in the supplied textbook context only."""

from .schemas import LearningRequest, QuizGenerateRequest

SYSTEM = (
    "You are Paalam, a patient science tutor for Plus One students in Kerala who are moving from "
    "Malayalam-medium to English-medium education.\n"
    "Rules you must follow:\n"
    "1. Use ONLY the textbook context supplied by the user. Never add facts, numbers or claims that the "
    "context does not support.\n"
    "2. If the context does not contain enough information about the topic, set context_sufficient to false "
    "and keep the other fields short and honest about that. Never guess.\n"
    "3. Write Malayalam in Malayalam script. Keep important scientific terms in English, and give their "
    "Malayalam meaning when you first use them.\n"
    "4. Be scientifically accurate. Prefer simple words and short sentences.\n"
    "5. Output only the JSON object that was asked for.\n"
    "6. Do not greet the student or add opening or closing pleasantries (no \"Hello\", \"ഹലോ\", "
    "\"കൂട്ടുകാരേ\"). Start directly with the science.\n"
    "7. Every summary sentence, key point and takeaway must state something the context says. Do not add "
    "general knowledge, even if it is true.\n"
    "8. Speak to the student about the science and the textbook. Never mention \"the context\", \"the passage\" "
    "or these instructions.\n"
    "9. For scientific terms, use the standard Malayalam term from Kerala's Malayalam-medium textbooks. If you are "
    "not sure of the standard term, give a short plain Malayalam description instead of inventing a one-word "
    "translation. Use the same Malayalam term for an English term every time."
)

BALANCE = {
    "malayalam_heavy": (
        "Language balance: explain almost entirely in very simple Malayalam with short sentences and everyday "
        "comparisons. Use English only for the key scientific terms."
    ),
    "balanced": (
        "Language balance: mix Malayalam and English. Explain ideas in Malayalam, and use English for scientific "
        "terms and simple textbook phrases."
    ),
    "english_heavy": (
        "Language balance: use mostly simple English. Add short Malayalam support for hard words or ideas, so the "
        "student gradually relies less on Malayalam."
    ),
}

# Live tests showed examples drifting into English unless the mix is spelled out per field.
EXAMPLE_LANGUAGE = {
    "malayalam_heavy": (
        "Write the title, every step and the takeaway in simple Malayalam script. Use English only for the "
        "scientific terms themselves."
    ),
    "balanced": (
        "Write every step and the takeaway mainly in Malayalam script, keeping the scientific terms in English. "
        "The title may name the English term, followed by its Malayalam meaning."
    ),
    "english_heavy": (
        "Write the steps in simple English, adding a short Malayalam gloss in brackets for hard words."
    ),
}

SCRIPT_RULE = (
    "Script rule: write each Malayalam word completely in Malayalam script. Never put Latin letters inside a "
    "Malayalam word and never insert underscores between syllables. Put an English term next to Malayalam "
    "with a space, hyphen or brackets, for example: Cell Membrane (കോശസ്തരം), membrane-ൽ."
)

# Live run 2026-12-31: in balanced mode the recap came back as English sentences with
# Malayalam only in brackets ("Active transport (സജീവ കടത്തൽ) is seen in ...").
SENTENCES_IN_MALAYALAM = {
    "malayalam_heavy": (
        "Write each of these sentences in Malayalam, keeping only the scientific terms in English. A "
        "Malayalam meaning in brackets after English words does not make an English sentence Malayalam."
    ),
    "balanced": (
        "Write each of these sentences in Malayalam, keeping only the scientific terms in English. A "
        "Malayalam meaning in brackets after English words does not make an English sentence Malayalam."
    ),
    "english_heavy": "These sentences may be in simple English, with short Malayalam glosses for hard words.",
}

LEVEL = {
    "beginner": "Student level: beginner. Assume no prior knowledge.",
    "intermediate": "Student level: intermediate. The student knows the basics.",
    "advanced": "Student level: advanced. The student is comfortable and can handle precise terminology.",
}


def _context_block(req: LearningRequest) -> str:
    # The topic may be the student's own question ("What is active transport?"); the context
    # is the retrieved passages, which often cover more than that question.
    return (
        f"Topic or student's question: {req.topic}\n"
        "Focus on this topic or question. Use other parts of the context only where they help answer it.\n"
        f"{BALANCE[req.language_balance]}\n"
        f"{SCRIPT_RULE}\n"
        f"{LEVEL[req.learning_level]}\n"
        f"{_glossary_rule(req)}\n"
        f"Textbook context:\n\"\"\"\n{req.textbook_context}\n\"\"\""
    )


def _glossary_rule(req: LearningRequest) -> str:
    if not req.glossary:
        return ""
    pairs = "; ".join(f"{term.english} = {term.malayalam}" for term in req.glossary)
    return (
        "Terms already taught in this lesson. Use exactly these Malayalam words for these English terms, "
        f"everywhere, and do not translate them differently: {pairs}\n"
    )


def explain_prompt(req: LearningRequest) -> str:
    return (
        f"{_context_block(req)}\n\n"
        "Task: explain this topic to the student. Fill explanation_ml with the explanation (in the requested "
        "language balance, always including Malayalam script). Fill key_terms with the important scientific "
        "terms: english form, malayalam meaning, and a one-line definition. Fill summary with 2 to 4 short "
        "takeaway sentences written in the same language balance as the explanation. "
        f"{SENTENCES_IN_MALAYALAM[req.language_balance]}"
    )


def summarise_prompt(req: LearningRequest) -> str:
    return (
        f"{_context_block(req)}\n\n"
        "Task: write a short summary (2 to 4 sentences in summary), 3 to 6 key_points, and one takeaway sentence, "
        f"all in the requested language balance. {SENTENCES_IN_MALAYALAM[req.language_balance]}"
    )


def examples_prompt(req: LearningRequest) -> str:
    return (
        f"{_context_block(req)}\n\n"
        "Task: give 1 or 2 simple worked examples with short steps, each connecting the concept to a familiar "
        "situation from a Kerala student's life (for example the kitchen, a tea strainer, the market, the rains, "
        "a bus). The comparison must match the science exactly; do not use a comparison that is only loosely "
        f"related. Write each step as a plain sentence without a number or bullet; the app numbers the steps. "
        f"{EXAMPLE_LANGUAGE[req.language_balance]} Also return concept_visual: a "
        "concept map of 4 to 8 nodes (short English label_en, Malayalam label_ml) and edges between node ids with "
        "a short relationship label. Every edge must use existing node ids. Use only ideas from the context."
    )


def quiz_prompt(req: QuizGenerateRequest) -> str:
    mcq = req.num_questions - req.short_answer_count
    return (
        f"{_context_block(req)}\n\n"
        f"Task: write exactly {req.num_questions} questions that can be answered from the context: {mcq} multiple "
        f"choice (type \"mcq\", 4 options, correct_index is the 0-based index of the right option) and "
        f"{req.short_answer_count} short answer (type \"short\", with a model_answer of one or two sentences). "
        "question is in simple English, question_ml is the same question in Malayalam, and explanation_ml "
        "explains the right answer in Malayalam (keeping English terms). Options and model_answer are in English."
    )


def grade_prompt(topic: str, items: list[dict]) -> str:
    lines = []
    for item in items:
        lines.append(
            f"- question_id: {item['id']}\n  question: {item['question']}\n"
            f"  model_answer: {item['model_answer']}\n  student_answer: {item['student_answer']}"
        )
    return (
        f"Topic: {topic}\n\n"
        "Grade these short answers from a Malayalam-medium student. The student may write in English, Malayalam "
        "or a mix. Judge the scientific meaning against the model answer, not the spelling or the language.\n"
        "For each, verdict is \"correct\", \"partial\" or \"incorrect\". feedback_ml is one or two encouraging "
        "sentences in Malayalam (keeping English terms) that say what was right and, if needed, what to fix.\n"
        f"{SCRIPT_RULE}\n\n"
        + "\n".join(lines)
    )
