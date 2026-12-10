""" Make prompt retrieval from prompts directory more efficient """

class Prompt:

    def get(prompt_name: str) -> str:

        with open(f"prompts/{prompt_name}.prompt", "r") as file:
            return file.read()

        raise Exception(f"Prompt file for {prompt_name} not found")
        