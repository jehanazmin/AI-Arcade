FAKE_ANSWERS = {
    "mystery": "I was in the library all evening, reading by the fire. Ask the butler if you doubt me.",
    "kitchen": '{"usable": ["rice", "eggs", "egg", "carrot", "carrots", "spring onion", "spring onions", "soy sauce", "chicken", "tomato", "tomatoes", "onion", "garlic", "pasta", "cheese", "spinach", "potato", "potatoes", "peas", "mushrooms", "milk", "butter", "bread", "beans"], "rejected": [], "title": "Golden Fried Rice", "ingredients": ["2 cups cooked rice", "2 eggs", "1 carrot, diced", "2 spring onions", "1 tbsp soy sauce"], "steps": ["Heat a pan with a little oil.", "Scramble the eggs and set them aside.", "Fry the carrot for two minutes.", "Add the rice and soy sauce and stir-fry for three minutes.", "Return the eggs, add the spring onions and serve."], "calories_per_serving": 420, "tip": "Add a handful of frozen peas for extra fibre.", "score": 8, "comment": "Simple, comforting and well balanced.", "improvement": "A squeeze of lime at the end would lift the flavours."}',
    "quiz": '{"question": "Which planet is the largest in our solar system?", "options": ["Mars", "Venus", "Jupiter", "Mercury"], "correct": 2, "choice": 2, "reason": "I remember this one from school.", "line": "Big planets, big brains: let us see who got it!"}',
}


def fake_reply(game):
    return FAKE_ANSWERS[game]
