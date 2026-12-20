"""Translate a recipe for family members who don't read Hinglish (grandkids abroad).

Why the LLM and not Amazon Translate: our text is Hinglish in Roman script ("ghee garam karo").
Translate's Hindi source expects Devanagari, so it passes most of it through untouched. Nova reads
Hinglish fine. One structured call per (recipe, language), cached by the caller.

Only text is translated. Times, step numbers, labels and timers are copied from the original by
index in code, so a translation can never move a clip or change an amount's label.
"""
from __future__ import annotations

from typing import Callable, Optional

from pydantic import BaseModel, Field

from backend.app.models import Recipe

LANGS = {
    "en": "English",
    "hi": "Hindi in Devanagari script",
    "ta": "Tamil",
    "bn": "Bengali",
    "mr": "Marathi",
    "gu": "Gujarati",
}


class TStep(BaseModel):
    title: str
    dadi_quote: str = ""
    look_for: list[str] = Field(default_factory=list)


class TFlag(BaseModel):
    phrase: str
    value: Optional[str] = None
    reason: Optional[str] = None


class RecipeText(BaseModel):
    title: str
    steps: list[TStep]
    flags: list[TFlag] = Field(default_factory=list)
    ask_dadi: list[str] = Field(default_factory=list)


Translator = Callable[[str, str], RecipeText]  # (system_prompt, user_prompt) -> text

SYSTEM = """\
Translate a home recipe written in Hinglish (Roman script) into {lang}. Keep the same number of items,
in the same order. Keep numbers and units exactly (4-5 chammach -> 4-5 spoons). Keep dish names
(gajar ka halwa) as they are. Warm, simple words: a grandmother is talking to her grandchild.
"""


def recipe_text(recipe: Recipe) -> RecipeText:
    return RecipeText(
        title=recipe.title,
        steps=[TStep(title=s.title, dadi_quote=s.dadi_quote, look_for=s.look_for) for s in recipe.steps],
        flags=[TFlag(phrase=f.phrase, value=f.value, reason=f.reason) for f in recipe.flags],
        ask_dadi=recipe.ask_dadi,
    )


def bedrock_translator(system_prompt: str, user_prompt: str) -> RecipeText:
    from strands import Agent

    from backend.agent.config import get_model

    agent = Agent(model=get_model(temperature=0.0), system_prompt=system_prompt, callback_handler=None)
    return agent(user_prompt, structured_output_model=RecipeText).structured_output


def translate_recipe(recipe: Recipe, lang: str, translator: Optional[Translator] = None) -> Recipe:
    if lang not in LANGS:
        raise ValueError(f"unsupported language {lang!r}; use one of {', '.join(LANGS)}")
    translator = translator or bedrock_translator
    t = translator(SYSTEM.format(lang=LANGS[lang]), recipe_text(recipe).model_dump_json(indent=1))

    out = recipe.model_copy(deep=True)
    out.title = t.title.strip() or recipe.title
    for s, ts in zip(out.steps, t.steps):  # a shorter reply leaves the rest in Hinglish, never misaligned
        s.title = ts.title.strip() or s.title
        s.dadi_quote = ts.dadi_quote.strip() or s.dadi_quote
        if len(ts.look_for) == len(s.look_for):
            s.look_for = [c.strip() for c in ts.look_for]
    for f, tf in zip(out.flags, t.flags):
        f.phrase = tf.phrase.strip() or f.phrase
        if f.value and tf.value:
            f.value = tf.value.strip()
        if f.reason and tf.reason:
            f.reason = tf.reason.strip()
    if len(t.ask_dadi) == len(out.ask_dadi):
        out.ask_dadi = [q.strip() for q in t.ask_dadi]
    return out
