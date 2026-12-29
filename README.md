# RAG over SQL Server documentation

A small retrieval-augmented generation (RAG) system that answers SQL Server questions from three Microsoft Learn guides. Every sentence of an answer cites the passage it comes from, and when the guides don't cover a question, the system says so instead of guessing.

## Problem

An LLM answers from what it learned in training. That knowledge is frozen, it doesn't include your own documents, and the model can make things up. A team that relies on internal or vendor documentation needs answers that come from those documents, point to the exact passage, and refuse when the documents don't have the answer.

## Data

Three guides from Microsoft Learn, downloaded as Markdown from the `MicrosoftDocs/sql-docs` repository, in `docs/`:

- Index architecture and design guide
- Query processing architecture guide
- Transaction locking and row versioning guide

## Architecture

```
INDEXING (once)
  Markdown guides ──> clean ──> chunk by heading ──> embed ──> Chroma (HNSW, cosine)
                                                                  │  + metadata: guide, heading path
QUERY (each question)                                             │
  question ──> embed ──> top-k search (k=4) <──────────────────────┘
                              │
                              v
          prompt: rules + chunks tagged [id, source] + question
                              │
                              v
          Claude ──> answer with [n] citations + Sources list
                     or "The provided documents don't cover this."
```

**Indexing**

1. Clean the Markdown: remove the frontmatter, image and moniker lines, and replace `[!INCLUDE]` marks with the words they stand for.
2. Chunk by `##` and `###` headings. Pack whole paragraphs up to about 300 words (about 400 tokens) with a 50-word overlap, and put the heading path (guide > section > subsection) at the top of each chunk. Result: 300 chunks, about 230 words on average.
3. Embed each chunk with `BAAI/bge-small-en-v1.5` (384 dimensions, reads up to 512 tokens), normalized so cosine similarity equals the dot product.
4. Store the vectors in Chroma with an HNSW index and cosine distance. The guide and heading path are stored as metadata, so a search can be filtered to one guide.

**Query**

1. Embed the question with the same model.
2. Retrieve the top 4 chunks (optionally filtered by guide).
3. Build the prompt: a system prompt with the rules, the chunks tagged with an id and their source, and the question last.
4. Claude Haiku 5.5 (`claude-haiku-5-5`, low effort) answers using only the chunks. It cites `[n]` after each sentence and ends with a Sources list. If the chunks don't contain the answer, it replies with one fixed sentence, which makes refusals easy to count. If they answer only part of the question, it says which part is missing.

## How to run

1. Open `rag_sql_server_guides.ipynb` in Google Colab and pick a GPU runtime (Runtime > Change runtime type > T4 GPU). Embedding the 300 chunks takes seconds on a GPU and about 4.5 minutes on a CPU.
2. Add your Anthropic API key in Colab Secrets (the key icon on the left) with the name `ANTHROPIC_API_KEY`, and turn on notebook access. Never paste the key into a cell.
3. Run the cells in order: setup and chunking, embed and store, prompt template, search and answer, evaluation.

Packages: `chromadb`, `sentence-transformers`, `anthropic`, `pandas`. The Chroma database lives in the Colab session, so it has to be rebuilt in each new session. With Claude Haiku 5.5, each question costs well under one US cent in API usage.

## Results

I wrote 10 test questions, and for each one I wrote down beforehand the chunk ids that hold the answer. Seven are answerable from the guides, including one with an exact error code (error 1222). Three are not covered by the guides: error 1205 (the locking guide only links to a separate deadlocks guide), setting up an Always On availability group, and backing up to Azure Blob Storage.

| Metric | Result |
|---|---|
| Retrieval hit rate@4 (an expected chunk in the top 4) | 7/7 (100%) |
| Mean recall@4 | 93% |
| Answers with citations (answerable questions) | 7/7 (100%) |
| Correct refusals (questions not covered) | 3/3 (100%) |
| Passed | 10/10 |

Recall is lower only for the lock escalation question: its answer spans nine chunks, and four slots can't hold them all.

Example: asked "How do I avoid deadlocks?", the system answered with the "select a row with UPDLOCK, then update the row" pattern and the short-transaction advice, cited three of the four retrieved chunks, and said that the guides don't cover a complete deadlock procedure. I checked each claim against its cited chunk.

## Limitations and next steps

- **Small, easy test set:** 10 questions that I wrote, worded close to the guides. Next: paraphrased and harder questions, and questions that need two guides.
- **Exact terms:** vector search captures meaning but can miss rare exact tokens like error codes in a larger corpus. Next: hybrid search, BM25 plus vectors, merged with reciprocal rank fusion.
- **Close scores:** the top chunks often score within 0.01 of each other (for example 0.72 to 0.73), so ranking is fragile. A reranker could help.
- **Chunk boundaries:** the overlap is counted in words, so a chunk can start mid-sentence. Next: sentence-aware overlap, and contextual retrieval (an LLM writes a short context line for each chunk before embedding).
- **Answer checks:** citations and refusals are checked automatically, faithfulness by hand. Next: an LLM-as-judge check that each sentence is supported by its cited chunk.
- **Storage:** the vector store is rebuilt each session. Next: a persistent store such as pgvector.
