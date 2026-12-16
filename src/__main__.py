""" For testing full pipeline """

from langchain_openai import ChatOpenAI
from sentence_transformers import CrossEncoder
from pprint import pprint
import os
from dotenv import load_dotenv

from .pipeline import Pipeline

load_dotenv()

if __name__ == "__main__":

    # llm = ChatOpenAI(
    #     model="mtplx-qwen35-4b-optimized-speed",
    #     base_url="http://127.0.0.1:8000/v1",
    #     api_key="local",
    #     temperature=0,
    #     extra_body={"chat_template_kwargs": {"enable_thinking": False}}
    # )

    llm = ChatOpenAI(
        model="gemini-2.5-flash",  # or another Gemini model available on the free tier
        base_url="https://generativelanguage.googleapis.com/v1beta/openai/",
        api_key=os.environ["GEMINI_API_KEY"],
        temperature=0,
    )

    cross_encoder = CrossEncoder("Qwen/Qwen3-Reranker-0.6B")

    # sample job description
    JOB_DESC_PATH = "data/example_job_desc.txt"
    with open(JOB_DESC_PATH, "r") as f:
        job_desc = f.read()

    pipe = Pipeline(llm, cross_encoder)
    pipe.gen_resume(job_desc)