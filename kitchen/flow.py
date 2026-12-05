import llm
from crewai.flow.flow import Flow, listen, or_, router, start
from pydantic import BaseModel, Field
import crew
import logs
import rules
from arcade import setting


class CookState(BaseModel):
    ingredients: list[str] = Field(default_factory=list)
    allergies: list[str] = Field(default_factory=list)
    servings: int = 2
    usable: list[str] = Field(default_factory=list)
    set_aside: list[str] = Field(default_factory=list)
    feedback: str = ""
    attempt: int = 0
    rounds: list[dict] = Field(default_factory=list)
    outcome: str = ""
    reason: str = ""
    served: dict | None = None


def pantry_shortcut():
    return setting("PANTRY_SHORTCUT", "true").lower() != "false"


def dish_text(dish):
    recipe = dish["recipe"]
    return " ".join([recipe.title, *recipe.ingredients, *recipe.steps, dish["nutrition"].tip])


class CookingFlow(Flow[CookState]):
    progress_hook = None

    def note(self, text):
        if self.progress_hook:
            self.progress_hook(text)

    @start()
    def inspect_pantry(self):
        if pantry_shortcut() and all(rules.is_known_food(item) for item in self.state.ingredients):
            self.note("Every item is a familiar food, so the pantry inspector waves them through.")
            named = set(self.state.ingredients)
        else:
            self.note("The pantry inspector is checking your fridge.")
            report = crew.inspect_pantry(self.state.ingredients)
            named = {item.strip().lower() for item in report.usable}
        usable = [item for item in self.state.ingredients if item in named]
        self.state.usable = [item for item in usable if not rules.unsafe(item, self.state.allergies)]
        self.state.set_aside = [item for item in usable if item not in self.state.usable]
        if self.state.set_aside:
            self.note(f"Set aside because of allergies: {', '.join(self.state.set_aside)}.")
        rejected = [item for item in self.state.ingredients if item not in named]
        if rejected:
            self.note(f"Not food, thrown out: {', '.join(rejected)}.")

    @listen(or_(inspect_pantry, "redo"))
    def cook(self):
        if not self.state.usable:
            return None
        self.state.attempt += 1
        self.note(f"The chef is cooking (attempt {self.state.attempt} of {rules.MAX_ATTEMPTS}).")
        dish = crew.cook(self.state.usable, self.state.allergies, self.state.servings, self.state.feedback)
        self.note("The nutritionist is reviewing the recipe.")
        return dish

    @router(cook)
    def check_and_judge(self, dish):
        if dish is None:
            self.state.reason = "The pantry inspector found nothing safe to cook with."
            return "refuse"
        clashes = rules.unsafe(dish_text(dish), self.state.allergies)
        attempt = {"attempt": self.state.attempt, "recipe": dish["recipe"].model_dump(),
                   "nutrition": dish["nutrition"].model_dump(), "allergy_problem": clashes,
                   "score": None, "comment": "", "improvement": ""}
        if clashes:
            logs.log_event("WARNING", "allergy_check_failed", game="kitchen", allergies=",".join(clashes),
                           attempt=self.state.attempt)
            self.state.rounds.append(attempt)
            self.state.reason = f"Stopped at the pass: the dish contains {', '.join(clashes)}, which a diner is allergic to."
            self.note("Allergy check failed. The dish never leaves the kitchen.")
            return "refuse"
        self.note("The food critic is tasting the dish.")
        verdict = crew.judge(dish["recipe"])
        attempt.update(score=verdict.score, comment=verdict.comment, improvement=verdict.improvement)
        self.state.rounds.append(attempt)
        if verdict.score >= rules.PASS_SCORE:
            return "serve"
        if self.state.attempt < rules.MAX_ATTEMPTS:
            self.state.feedback = verdict.improvement
            self.note(f"The critic gave {verdict.score}/10. Back to the stove!")
            return "redo"
        self.state.reason = f"The critic was still unhappy after {rules.MAX_ATTEMPTS - 1} redos."
        return "refuse"

    @listen("serve")
    def serve_dish(self):
        self.state.outcome = "served"
        self.state.served = self.state.rounds[-1]
        self.note(f"Order up! Served with a score of {self.state.served['score']}/10.")

    @listen("refuse")
    def refuse_dish(self):
        self.state.outcome = "refused"
        self.note("Nothing was served.")
