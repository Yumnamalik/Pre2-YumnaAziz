# ask.py -- v2
# Phase 2 of the RAG system: ask questions about the project.
# The question is embedded with Pinecone's hosted model, Pinecone
# finds the most similar README chunks, and the Groq LLM answers
# using only those chunks.
# v2 change: question embedding also comes from Pinecone Inference
# (multilingual-e5-large), so no local model is needed.
# Needs: PINECONE_API_KEY and GROQ_API_KEY environment variables.
# English only.

import os

import requests
from pinecone import Pinecone

INDEX_NAME = "newsflow-rag"
EMBED_MODEL = "multilingual-e5-large"
TOP_K = 5
GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODEL = "openai/gpt-oss-20b"


def get(obj, key, default=None):
    """Read a field from a dict or an object, whichever the SDK returns."""
    if isinstance(obj, dict):
        return obj.get(key, default)
    return getattr(obj, key, default)


def embed_question(pc, question):
    result = pc.inference.embed(
        model=EMBED_MODEL,
        inputs=[question],
        parameters={"input_type": "query", "truncate": "END"},
    )
    items = getattr(result, "data", result)
    first = list(items)[0]
    values = first.values if hasattr(first, "values") else first["values"]
    return list(values)


def ask_llm(question, context):
    """Send the retrieved chunks + question to the Groq LLM."""
    prompt = (
        "You are answering questions about the NewsFlow Pipeline project. "
        "Use ONLY the context below, which comes from the project README. "
        "If the answer is not in the context, say: "
        "\"I don't know from the README.\" "
        "Keep the answer short and clear.\n\n"
        f"Context:\n{context}\n\n"
        f"Question: {question}\n\n"
        "Answer:"
    )
    response = requests.post(
        GROQ_URL,
        headers={
            "Authorization": f"Bearer {os.environ['GROQ_API_KEY']}",
            "Content-Type": "application/json",
        },
        json={
            "model": GROQ_MODEL,
            "messages": [{"role": "user", "content": prompt}],
            "temperature": 0.2,
        },
        timeout=60,
    )
    response.raise_for_status()
    return response.json()["choices"][0]["message"]["content"].strip()


def main():
    for var in ("PINECONE_API_KEY", "GROQ_API_KEY"):
        if not os.environ.get(var):
            print(f"{var} is not set in this terminal.")
            print(f'Set it first:  $env:{var} = "your_key_here"')
            return

    pc = Pinecone(api_key=os.environ["PINECONE_API_KEY"])
    index = pc.Index(INDEX_NAME)
    print("Ready. Ask a question about the project (type 'exit' to stop).")

    while True:
        question = input("\nQuestion: ").strip()
        if question.lower() in ("exit", "quit", ""):
            print("Bye.")
            break

        q_emb = embed_question(pc, question)
        results = index.query(
            vector=q_emb, top_k=TOP_K, include_metadata=True
        )
        matches = get(results, "matches", [])
        if not matches:
            print("No matching chunks found. Did you run ingest.py first?")
            continue

        context = "\n\n---\n\n".join(
            get(get(m, "metadata", {}), "text", "") for m in matches
        )
        print("\nAnswer:")
        print(ask_llm(question, context))
        print("\nSources (README chunks used):")
        for m in matches:
            heading = get(get(m, "metadata", {}), "heading", "")
            print(f"  - {heading} (score {get(m, 'score', 0):.3f})")


if __name__ == "__main__":
    main()
