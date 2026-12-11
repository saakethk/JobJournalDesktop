""" For testing full pipeline """

from langchain_openai import ChatOpenAI
from pprint import pprint

from .pipeline.desc_parser import JobDescParser
from .pipeline.ranker import Ranker
from .memory import Memory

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

    mem = Memory("experiences")
    exps = mem.read_all(metadata={"type": "project"})

    # for exp in exps:
        # print(exp.metadata.title)

    # print(exps)
    # print(len(exps))

    ranker = Ranker()
    res = ranker.rank(parsed_desc, exps)
    for r in res:
        print(r.exp.metadata.title)

    pass

