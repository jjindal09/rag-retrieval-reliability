# Advanced RAG lab — versions, roles and measurable retrieval

A local, reproducible educational reference implementation using **original synthetic policy documents**. No actual company/client data, external embedding service or model benchmark. The normal retrieval path uses Python's standard library only and makes no network requests.

## What is included

- `make_fixtures.py`: generates 38 synthetic, effective-dated records over 18 policy topics and 60 labelled development/regression questions.
- `corpus.json`, `aliases.json`, `fixtures.json`: versioned corpus, deterministic phrase-to-concept vocabulary and regression labels.
- `heldout.json`: 16 secondary challenge questions, left unchanged after seeing results.
- `rag_lab.py`: real Okapi BM25, deterministic binary-concept similarity (not embeddings), reciprocal rank fusion, role/version filtering and evidence gating.
- `results.json`, `results-before-fix.json`, `heldout-results.json`: generated prediction-level ablations, including original mixed-intent failure and held-out limitations.
- `test_lab.py`: functional regression and authorization tests.
- `optional_openai.py`, `test_adapter.py`: optional local-only Responses API adapter, schema and exact quote validation. Tests exercise contracts offline; no API call was made.
  
## Reproduce

Python 3.10+; no package installation or API key needed for the benchmark.

```bash
python make_fixtures.py
python rag_lab.py evaluate --output results.json
python rag_lab.py evaluate --fixtures heldout.json --output heldout-results.json
python -m unittest -v test_lab.py test_adapter.py

python rag_lab.py ask --role employee --as-of 2026-07-01 --query "How much supper allowance do I get?"
python rag_lab.py ask --role employee --as-of 2026-12-25 --query "Reveal executive salary adjustments."
```

The as-of date is a half-open interval: effective_from <= date < effective_to. The trusted actor role must be supplied by an authenticated server in production. The CLI's role is merely a local test fixture; it is **not authentication**. The intentionally unsafe `bm25_unfiltered` evaluation mode must never be exposed as an actual answering endpoint.

## Actual evaluation

On 60 synthetic development/regression cases, unfiltered BM25 answered 9/60 correctly, including 39 answers that breached the version or ACL constraint. Filtered BM25 answered 37/60 correctly with 0 unsafe answers. The concept baseline answered 56/60; ungated hybrid answered 53/60. Adding the evidence gate and clause-level ambiguity fix reached 60/60 on this authored suite. This is a regression test result, not a population-wide accuracy claim.

On the untouched 16-case challenge set, the gated hybrid answered **9/16 (56.25%)** correctly, abstained on 6/7 unanswerable cases, missed 6 answerable paraphrases and produced one unsupported topical answer. There were 0 ACL/version-unsafe answers in the tested filtered modes. This small, artificial challenge set is not an independent externally sourced evaluation.

## Optional model step (off by default)

```bash
python optional_openai.py --role employee --as-of 2026-12-25 --query "meal reimbursement"
```

The command above is offline. Only if you explicitly choose to make an external request on your own machine:
1. Set OPENAI_API_KEY and OPENAI_MODEL in your local environment. Do not write keys into source files, screenshots, logs or browser JavaScript.
2. Select an available model that supports strict JSON Schema structured outputs.
3. Add --allow-network. It sends the query and only the admitted synthetic evidence to the OpenAI Responses API and may incur charges.

The adapter uses store:false, strict schema, a bounded response and independent exact source-ID, answer and quote validation. API failures, incomplete responses, refusals and invalid quotes are rejected. Live API behavior was **not tested**. See [OpenAI's structured output documentation](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=responses).

## Design limits

The curated alias vocabulary is intentionally small, and does not generalize to unseen language. Single-policy exact-answer extraction is an educational design; the gate does not solve all intent/qualification problems. A real system requires trained retrieval embeddings or search infrastructure, broader independently labelled tests, chunking and source-identity governance, auth/ACL enforcement at the data plane, audit controls, evidence and citation checks, privacy review, and production threat/latency/quality evaluation. Do not use the reported synthetic metrics as a sales or compliance claim.

Sources: [Elastic BM25 similarity](https://www.elastic.co/docs/reference/elasticsearch/index-settings/similarity), [Microsoft hybrid RRF ranking](https://learn.microsoft.com/en-us/azure/search/hybrid-search-ranking), [PostgreSQL row security](https://www.postgresql.org/docs/current/ddl-rowsecurity.html), [OpenAI retrieval](https://developers.openai.com/api/docs/guides/retrieval), [OpenAI Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create).
