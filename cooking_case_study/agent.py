import os
from strands import Agent
from strands.models.litellm import LiteLLMModel

from tools import (
    search_recipes,
    get_recipe,
    substitute_ingredient,
    start_cook_mode,
    next_step,
    set_timer,
    check_timer,
)

SYSTEM_PROMPT = """... your prompt ...""".strip()

# ✅ Use Gemini via LiteLLM instead of default Bedrock
model = LiteLLMModel(
    model_id="gemini/gemini-2.5-flash",
    client_args={"api_key": os.environ["GEMINI_API_KEY"]},
    params={"temperature": 0.2, "max_tokens": 800},
)

agent = Agent(
    model=model,  # ✅ this is the key line
    system_prompt=SYSTEM_PROMPT,
    tools=[search_recipes, get_recipe, substitute_ingredient, start_cook_mode, next_step, set_timer, check_timer],
)

if __name__ == "__main__":
    print("Cooking Agent ready! Type your message below (Ctrl+C to quit).\n")
    while True:
        try:
            user_input = input("You: ").strip()
            if not user_input:
                continue
            print("\nAgent: ", end="", flush=True)
            agent(user_input)
            print()
        except KeyboardInterrupt:
            print("\nGoodbye!")
            break