""" Abstract prompt retrieval from prompts directory """

from pathlib import Path

class Prompt:

    _prompts_dir = Path("prompts")
    _mapping: dict[str, str] | None = None

    @classmethod
    def __load_mapping(self):
        # loads the mapping from path to prompt

        mapping: dict = {}
        for path in Prompt._prompts_dir.rglob("*"):
            mapping[path.name] = path

        Prompt._mapping = mapping

    def get(prompt_name: str) -> str:

        if Prompt._mapping is None:
            Prompt.__load_mapping()

        if f"{prompt_name}.prompt" in Prompt._mapping:
            with open(Prompt._mapping[f"{prompt_name}.prompt"], "r") as file:
                return file.read()

        raise Exception(f"Prompt file for {prompt_name} not found")
        