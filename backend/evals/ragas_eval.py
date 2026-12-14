"""End-to-end answer quality with RAGAS (needs an LLM key).

Faithfulness: is every claim in the answer supported by the retrieved chunks?
Response relevancy: does the answer address the question?
Context recall: did retrieval bring back what the reference answer needs?

    LLM_PROVIDER=openai EMBED_PROVIDER=openai OPENAI_API_KEY=... python -m evals.ragas_eval
"""

import json
from pathlib import Path

from ragas import EvaluationDataset, SingleTurnSample, evaluate
from ragas.embeddings import LangchainEmbeddingsWrapper
from ragas.llms import LangchainLLMWrapper
from ragas.metrics import Faithfulness, LLMContextRecall, ResponseRelevancy

from app.rag import answer, retrieve

SET = Path(__file__).with_name("eval_set.json")


def build_dataset() -> EvaluationDataset:
    samples = []
    for r in json.loads(SET.read_text()):
        res = answer(r["question"])
        samples.append(
            SingleTurnSample(
                user_input=r["question"],
                response=res["answer"],
                retrieved_contexts=[h.text for h in retrieve(r["question"])],
                reference=r["reference"],
            )
        )
    return EvaluationDataset(samples=samples)


def main() -> None:
    from langchain_openai import ChatOpenAI, OpenAIEmbeddings

    judge = LangchainLLMWrapper(ChatOpenAI(model="gpt-4o-mini", temperature=0))
    emb = LangchainEmbeddingsWrapper(OpenAIEmbeddings(model="text-embedding-3-small"))
    result = evaluate(
        build_dataset(),
        metrics=[Faithfulness(), ResponseRelevancy(), LLMContextRecall()],
        llm=judge,
        embeddings=emb,
    )
    print(result)
    result.to_pandas().to_csv(Path(__file__).with_name("ragas_results.csv"), index=False)


if __name__ == "__main__":
    main()
