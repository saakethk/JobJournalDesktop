""" For testing full pipeline """

from langchain_openai import ChatOpenAI
from pprint import pprint

from .pipeline.desc_parser import JobDescParser
from .pipeline.ranker import Ranker
from .memory import Memory, get_exp_types

if __name__ == "__main__":

    llm = ChatOpenAI(
        model="mtplx-qwen35-4b-optimized-speed",
        base_url="http://127.0.0.1:8000/v1",
        api_key="local",
        temperature=0,
        extra_body={"chat_template_kwargs": {"enable_thinking": False}}
    )

    # sample job description
    JOB_DESC_PATH = "data/example_job_desc.txt"
    with open(JOB_DESC_PATH, "r") as f:
        job_desc = f.read()

    parsed_desc = JobDescParser(llm).parse(job_desc)

    # print(parsed_desc)

    def generate_bullet_points():
        

    mem = Memory("experiences")
    print(mem.docs["cummins_cederberg"])
    for exp in mem.get_children("cummins_cederberg"):


    # ranker = Ranker()

    # ranked_cat_exps = {}
    # for cat in get_exp_types():
    #     exps = mem.get_category(cat)
    #     ranked_exps = ranker.rank(parsed_desc, exps)
    #     ranked_cat_exps[cat] = ranked_exps

    # print(ranked_cat_exps)
    # print(ranked_cat_exps["work"])

