# ingest.py -- v2
# Phase 1 of the RAG system: read README.md, split it into chunks,
# embed each chunk with Pinecone's hosted embedding model, and store
# the embeddings in a Pinecone index.
# v2 change: embeddings come from Pinecone Inference
# (multilingual-e5-large, 1024 dimensions) instead of a local
# sentence-transformers model, because Windows Application Control
# blocks a DLL that the local model needs.
# Run once (or again whenever the README changes).
# Needs: PINECONE_API_KEY environment variable.
# English only.

import os
import re
import time

from pinecone import Pinecone, ServerlessSpec

INDEX_NAME = "newsflow-rag"
EMBED_MODEL = "multilingual-e5-large"  # Pinecone hosted, 1024 dimensions
README_FILE = "README.md"
MAX_CHUNK_CHARS = 1200
BATCH_SIZE = 50  # Pinecone allows up to 96 inputs per request


def chunk_readme(text):
    """Split the README into chunks at headings, then at paragraphs."""
    sections = re.split(r"\n(?=#{1,3} )", text)
    chunks = []
    for section in sections:
        section = section.strip()
        if not section:
            continue
        if len(section) <= MAX_CHUNK_CHARS:
            chunks.append(section)
            continue
        # Long section: pack paragraphs into pieces of ~MAX_CHUNK_CHARS.
        current = ""
        for para in section.split("\n\n"):
            para = para.strip()
            if not para:
                continue
            if current and len(current) + len(para) > MAX_CHUNK_CHARS:
                chunks.append(current)
                current = para
            else:
                current = (current + "\n\n" + para) if current else para
        if current:
            chunks.append(current)
    return chunks


def embed_texts(pc, texts, input_type):
    """Embed texts with Pinecone Inference; returns a list of vectors."""
    vectors = []
    for start in range(0, len(texts), BATCH_SIZE):
        batch = texts[start:start + BATCH_SIZE]
        result = pc.inference.embed(
            model=EMBED_MODEL,
            inputs=batch,
            parameters={"input_type": input_type, "truncate": "END"},
        )
        items = getattr(result, "data", result)
        for item in items:
            values = item.values if hasattr(item, "values") else item["values"]
            vectors.append(list(values))
    return vectors


def index_dimension(pc, name):
    desc = pc.describe_index(name)
    if isinstance(desc, dict):
        return desc.get("dimension")
    return getattr(desc, "dimension", None)


def index_ready(pc, name):
    status = pc.describe_index(name).status
    if isinstance(status, dict):
        return bool(status.get("ready"))
    return bool(getattr(status, "ready", False))


def main():
    api_key = os.environ.get("PINECONE_API_KEY")
    if not api_key:
        print("PINECONE_API_KEY is not set in this terminal.")
        print('Set it first:  $env:PINECONE_API_KEY = "your_key_here"')
        return

    print(f"Reading {README_FILE} ...")
    with open(README_FILE, "r", encoding="utf-8") as f:
        text = f.read()
    chunks = chunk_readme(text)
    print(f"README split into {len(chunks)} chunks.")

    pc = Pinecone(api_key=api_key)
    print(f"Embedding chunks with Pinecone model {EMBED_MODEL} ...")
    embeddings = embed_texts(pc, chunks, input_type="passage")
    dimension = len(embeddings[0])
    print(f"Embeddings done: {len(embeddings)} chunks x {dimension} numbers.")

    if INDEX_NAME not in pc.list_indexes().names():
        print(f"Creating Pinecone index '{INDEX_NAME}' "
              f"(dimension {dimension}, metric cosine) ...")
        pc.create_index(
            name=INDEX_NAME,
            dimension=dimension,
            metric="cosine",
            spec=ServerlessSpec(cloud="aws", region="us-east-1"),
        )
        while not index_ready(pc, INDEX_NAME):
            print("  waiting for the index to be ready ...")
            time.sleep(5)
        print("Index is ready.")
    else:
        existing_dim = index_dimension(pc, INDEX_NAME)
        if existing_dim != dimension:
            print(f"Index '{INDEX_NAME}' already exists with dimension "
                  f"{existing_dim}, but the embeddings have dimension "
                  f"{dimension}. Delete that index in the Pinecone "
                  "dashboard, then run this script again.")
            return
        print(f"Index '{INDEX_NAME}' already exists, reusing it.")

    index = pc.Index(INDEX_NAME)
    vectors = []
    for i, (chunk, emb) in enumerate(zip(chunks, embeddings)):
        heading = chunk.splitlines()[0][:120]
        vectors.append({
            "id": f"chunk-{i}",
            "values": emb,
            "metadata": {"text": chunk, "heading": heading},
        })

    print(f"Uploading {len(vectors)} chunks to Pinecone (upsert) ...")
    index.upsert(vectors=vectors)
    time.sleep(5)  # give Pinecone a moment to make the data searchable

    stats = index.describe_index_stats()
    count = (stats["total_vector_count"] if isinstance(stats, dict)
             else getattr(stats, "total_vector_count", "?"))
    print(f"Done. Index now holds {count} vectors.")
    print("Next step: run ask.py and ask a question about the project.")


if __name__ == "__main__":
    main()
