import re

PASS_SCORE = 7
MAX_ATTEMPTS = 3
MAX_INGREDIENTS = 12
MIN_SERVINGS = 1
MAX_SERVINGS = 8
INGREDIENT_PATTERN = re.compile(r"[a-z][a-z' \-]{0,28}[a-z]")
BLOCKED_WORDS = {"ignore", "instruction", "score", "rating", "system", "prompt"}

ALLERGENS = {
    "peanut": ["peanut", "groundnut"],
    "dairy": ["milk", "butter", "cheese", "cream", "yogurt", "yoghurt", "ghee", "paneer"],
    "egg": ["egg", "mayonnaise", "meringue"],
    "gluten": ["wheat", "flour", "bread", "pasta", "noodle", "barley", "rye", "couscous", "soy sauce"],
    "shellfish": ["shrimp", "prawn", "crab", "lobster", "scallop", "mussel", "oyster", "clam"],
    "fish": ["fish", "salmon", "tuna", "cod", "anchovy", "sardine", "mackerel"],
    "soy": ["soy", "soya", "tofu", "edamame", "miso", "tempeh"],
    "tree nut": ["almond", "walnut", "cashew", "pecan", "pistachio", "hazelnut", "macadamia"],
    "sesame": ["sesame", "tahini"],
}

NOT_THIS_ALLERGEN = {
    "dairy": ["coconut milk", "coconut cream", "almond milk", "oat milk", "soy milk", "rice milk",
              "peanut butter", "almond butter", "cocoa butter", "cream of tartar"],
    "gluten": ["gluten-free", "gluten free", "rice noodle", "rice flour", "corn flour", "cornflour"],
    "egg": ["eggplant"],
}


KNOWN_FOODS = {
    "rice", "egg", "carrot", "spring onion", "soy sauce", "onion", "garlic", "ginger", "tomato", "potato",
    "chicken", "beef", "pork", "lamb", "fish", "salmon", "tuna", "prawn", "shrimp", "tofu", "bean", "lentil",
    "chickpea", "pea", "corn", "spinach", "cabbage", "broccoli", "cauliflower", "lettuce", "cucumber", "pepper",
    "bell pepper", "chilli", "chili", "mushroom", "zucchini", "eggplant", "pumpkin", "sweet potato", "celery",
    "leek", "kale", "bread", "pasta", "noodle", "flour", "oat", "milk", "butter", "cheese", "cream", "yogurt",
    "apple", "banana", "lemon", "lime", "orange", "mango", "pineapple", "coconut milk", "peanut", "almond",
    "cashew", "sesame", "honey", "sugar", "salt", "olive oil", "oil", "vinegar", "basil", "parsley",
    "coriander", "cilantro", "mint", "thyme", "rosemary", "curry powder", "paprika", "cumin", "turmeric",
    "sausage", "bacon", "ham", "anchovy", "sardine", "avocado", "quinoa", "couscous",
}


class BadOrder(ValueError):
    pass


def is_known_food(item):
    return any(item[: len(item) - len(end)] in KNOWN_FOODS for end in ("", "s", "es") if item.endswith(end))


def clean_ingredients(items):
    cleaned = []
    for item in items or []:
        text = " ".join(str(item).lower().split())
        if not INGREDIENT_PATTERN.fullmatch(text):
            continue
        if set(re.split(r"[ '\-]+", text)) & BLOCKED_WORDS:
            continue
        if text not in cleaned:
            cleaned.append(text)
    cleaned = cleaned[:MAX_INGREDIENTS]
    if not cleaned:
        raise BadOrder("None of those look like ingredients. Try simple names such as 'rice' or 'spring onion'.")
    return cleaned


def clean_allergies(allergies):
    chosen = []
    for allergy in allergies or []:
        name = " ".join(str(allergy).lower().split())
        if name not in ALLERGENS:
            raise BadOrder(f"Choose allergies from the list: {', '.join(sorted(ALLERGENS))}.")
        if name not in chosen:
            chosen.append(name)
    return chosen


def clean_servings(servings):
    if isinstance(servings, bool) or not isinstance(servings, int) or not MIN_SERVINGS <= servings <= MAX_SERVINGS:
        raise BadOrder(f"Servings must be a whole number from {MIN_SERVINGS} to {MAX_SERVINGS}.")
    return servings


def unsafe(text, allergies):
    found = []
    for allergy in allergies:
        checked = " ".join(text.lower().replace("-", " ").split())
        for phrase in NOT_THIS_ALLERGEN.get(allergy, []):
            checked = checked.replace(phrase.replace("-", " "), " ")
        for word in ALLERGENS[allergy]:
            if re.search(rf"\b{re.escape(word)}(?:s|es)?\b", checked):
                found.append(allergy)
                break
    return found
