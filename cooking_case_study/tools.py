import json
import os
import time
import uuid
from typing import Any, Dict, List, Optional

from strands import tool  # Strands tool decorator :contentReference[oaicite:2]{index=2}

_HERE = os.path.dirname(__file__)
_RECIPES_PATH = os.path.join(_HERE, "recipes.json")

# In-memory cook sessions: session_id -> {"recipe_id": str, "step_idx": int, "servings": int, "notes": []}
_SESSIONS: Dict[str, Dict[str, Any]] = {}

# In-memory timers: label -> {"start": float, "duration_sec": int}
_TIMERS: Dict[str, Dict[str, Any]] = {}


def _load_recipes() -> List[Dict[str, Any]]:
    with open(_RECIPES_PATH, "r", encoding="utf-8") as f:
        return json.load(f)


def _norm(s: str) -> str:
    return (s or "").strip().lower()


@tool
def search_recipes(
    query: str,
    ingredients_include: Optional[List[str]] = None,
    max_time_min: Optional[int] = None,
    diet: Optional[str] = None,
    top_k: int = 5,
) -> List[Dict[str, Any]]:
    """
    Search recipes by a free-text query and optional constraints.

    Args:
      query: What the user wants (e.g., "chicken rice quick", "vegan curry").
      ingredients_include: List of ingredients the user has and wants to use.
      max_time_min: Maximum cooking time in minutes.
      diet: Optional diet tag filter ("vegan", "vegetarian", etc.).
      top_k: Number of results to return.

    Returns:
      A ranked list of recipes: [{id,title,time_min,tags,match_score}]
    """
    recipes = _load_recipes()
    q = _norm(query)

    inc = [_norm(x) for x in (ingredients_include or [])]
    diet_n = _norm(diet) if diet else ""

    results = []
    for r in recipes:
        title = _norm(r["title"])
        tags = [_norm(t) for t in r.get("tags", [])]
        ings = [_norm(i["name"]) for i in r.get("ingredients", [])]

        if max_time_min is not None and r.get("time_min", 10**9) > max_time_min:
            continue
        if diet_n and diet_n not in tags:
            continue

        score = 0
        for token in q.split():
            if token in title or token in " ".join(tags) or token in " ".join(ings):
                score += 2

        for i in inc:
            if i in ings:
                score += 3

        results.append(
            {
                "id": r["id"],
                "title": r["title"],
                "time_min": r.get("time_min"),
                "tags": r.get("tags", []),
                "match_score": score,
            }
        )

    results.sort(key=lambda x: x["match_score"], reverse=True)
    return results[: max(1, min(top_k, 10))]


@tool
def get_recipe(recipe_id: str) -> Dict[str, Any]:
    """
    Fetch a full recipe (ingredients + steps) by id.
    """
    for r in _load_recipes():
        if r["id"] == recipe_id:
            return r
    raise ValueError(f"Unknown recipe_id: {recipe_id}")


@tool
def substitute_ingredient(ingredient: str, constraint: str) -> Dict[str, str]:
    """
    Suggest a substitution for an ingredient under a constraint.
    Examples:
      ingredient="butter", constraint="dairy_free"
      ingredient="egg", constraint="vegan"
    """
    ing = _norm(ingredient)
    c = _norm(constraint)

    mapping = {
        ("butter", "dairy_free"): ("olive oil", "Use olive oil (1:1) for sautéing; for baking use plant butter."),
        ("milk", "dairy_free"): ("oat milk", "Oat milk works in most recipes 1:1."),
        ("egg", "vegan"): ("flax egg", "1 tbsp ground flax + 3 tbsp water per egg, rest 10 min."),
        ("yogurt", "dairy_free"): ("coconut yogurt", "Choose unsweetened coconut yogurt 1:1."),
    }

    sub = mapping.get((ing, c))
    if sub:
        return {"substitute": sub[0], "note": sub[1]}
    return {"substitute": "—", "note": "No confident substitution found; ask what you’re using it for (binding / moisture / flavor)."}
    

@tool
def start_cook_mode(recipe_id: str, servings: int = 2) -> Dict[str, Any]:
    """
    Start a guided cooking session for a recipe.
    Returns session_id + the first step.
    """
    _ = get_recipe(recipe_id)  # validate exists
    session_id = str(uuid.uuid4())[:8]
    _SESSIONS[session_id] = {"recipe_id": recipe_id, "step_idx": 0, "servings": max(1, int(servings)), "notes": []}
    recipe = get_recipe(recipe_id)
    return {"session_id": session_id, "step_idx": 0, "step": recipe["steps"][0], "total_steps": len(recipe["steps"])}


@tool
def next_step(session_id: str) -> Dict[str, Any]:
    """
    Advance to the next step in a cooking session.
    """
    s = _SESSIONS.get(session_id)
    if not s:
        raise ValueError("Unknown session_id")

    recipe = get_recipe(s["recipe_id"])
    s["step_idx"] += 1
    if s["step_idx"] >= len(recipe["steps"]):
        return {"session_id": session_id, "done": True, "message": "All steps complete. Enjoy your meal!"}

    return {
        "session_id": session_id,
        "step_idx": s["step_idx"],
        "step": recipe["steps"][s["step_idx"]],
        "total_steps": len(recipe["steps"]),
    }


@tool
def set_timer(minutes: int, label: str) -> Dict[str, Any]:
    """
    Set a cooking timer. Stores the start time so remaining time can be checked later.
    """
    m = max(1, int(minutes))
    key = label.strip().lower()
    _TIMERS[key] = {"start": time.time(), "duration_sec": m * 60, "label": label.strip()}
    return {"timer_set": True, "minutes": m, "label": label.strip()}


@tool
def check_timer(label: str) -> Dict[str, Any]:
    """
    Check how much time is remaining on a timer by its label.
    Returns remaining minutes and seconds, or a message if the timer is done or not found.
    """
    key = label.strip().lower()
    timer = _TIMERS.get(key)
    if not timer:
        return {"found": False, "message": f"No timer found for '{label}'."}
    elapsed = time.time() - timer["start"]
    remaining = timer["duration_sec"] - elapsed
    if remaining <= 0:
        return {"found": True, "done": True, "label": timer["label"], "message": f"Timer for '{timer['label']}' is done!"}
    mins = int(remaining // 60)
    secs = int(remaining % 60)
    return {"found": True, "done": False, "label": timer["label"], "remaining_minutes": mins, "remaining_seconds": secs}