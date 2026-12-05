from pydantic import BaseModel, Field


class PantryReport(BaseModel):
    usable: list[str]
    rejected: list[str] = Field(default_factory=list)


class Recipe(BaseModel):
    title: str
    ingredients: list[str]
    steps: list[str]


class Nutrition(BaseModel):
    calories_per_serving: int
    tip: str


class Verdict(BaseModel):
    score: int = Field(ge=1, le=10)
    comment: str
    improvement: str
