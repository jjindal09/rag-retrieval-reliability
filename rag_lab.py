"""Version-aware, ACL-filtered retrieval lab using only Python's standard library.

Synthetic educational data only. No embedding service, model, network or API key.
The concept baseline is a curated domain lexicon, not a learned semantic model.
"""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import date
import json
from math import log, sqrt
from pathlib import Path
import re
from typing import Iterable

ROOT = Path(__file__).parent
STOP = frozenset("a an and are as at be can company could do does for from get how i in is it me much my of on or our per please policy requirement show tell than the this to was were what when where which who will with would you your".split())
# Additional generic terms are excluded by the confidence gate, not necessarily BM25.
GENERIC = frozenset("approval approve allowed available business cutoff days deadline duration effective exception limit process record records response role submission threshold time year renewal requirement procedure current information data".split())

def read_json(name: str):
    return json.loads((ROOT / name).read_text())

def tokens(text: str) -> list[str]:
    return [t for t in re.findall(r"[a-z0-9]+", text.lower()) if t not in STOP]

def phrase(text: str) -> str:
    return " ".join(re.findall(r"[a-z0-9]+", text.lower()))

def has_phrase(text: str, alias: str) -> bool:
    return f" {phrase(alias)} " in f" {phrase(text)} "

def concepts(query: str, alias_map: dict[str,list[str]]) -> set[str]:
    """Deterministic, reviewed phrase-to-concept mapping; no model or embeddings."""
    return {topic for topic, aliases in alias_map.items()
            if any(has_phrase(query, alias) for alias in aliases)}

def eligible(doc: dict, role: str, as_of: str) -> bool:
    """Fail closed: exact role match and half-open effective interval."""
    instant = date.fromisoformat(as_of)
    return (role in doc["roles"] and date.fromisoformat(doc["effective_from"]) <= instant
            and (doc["effective_to"] is None or instant < date.fromisoformat(doc["effective_to"])))

def docs_for(docs: list[dict], role: str, as_of: str) -> list[dict]:
    # In production the authenticated role and timestamp must come from trusted server context.
    date.fromisoformat(as_of)
    return [doc for doc in docs if eligible(doc, role, as_of)]

class BM25:
    """Okapi BM25: compute eligible-corpus DF, average length and saturated TF."""
    def __init__(self, docs: list[dict], k1: float=1.2, b: float=0.75):
        self.docs, self.k1, self.b = docs, k1, b
        self.tf = {d["id"]: Counter(tokens(d["title"]+" "+d["body"])) for d in docs}
        self.length = {id:sum(c.values()) for id,c in self.tf.items()}
        self.avg = sum(self.length.values())/len(docs) if docs else 1.0
        self.df = Counter(t for terms in self.tf.values() for t in terms)
    def score(self, query: str, doc: dict) -> float:
        n = len(self.docs)
        tf = self.tf[doc["id"]]
        dl = self.length[doc["id"]]
        out = 0.0
        for term in set(tokens(query)):
            f = tf[term]
            if not f: continue
            df = self.df[term]
            idf = log(1+(n-df+0.5)/(df+0.5))
            out += idf*(f*(self.k1+1))/(f+self.k1*(1-self.b+self.b*dl/self.avg))
        return out
    def rank(self,query: str) -> list[tuple[str,float]]:
        scored=[(d["id"],self.score(query,d)) for d in self.docs]
        return sorted((p for p in scored if p[1]>0), key=lambda p:(-p[1],p[0]))

def concept_rank(query: str, docs: list[dict], alias_map: dict[str,list[str]]) -> list[tuple[str,float]]:
    """Cosine similarity of binary topic concepts: query may have multiple concepts;
    each document has one canonical topic label. This is a semantic proxy, NOT embeddings."""
    q = concepts(query, alias_map)
    if not q: return []
    score=1/sqrt(len(q))
    return sorted(((d["id"], score) for d in docs if d["topic"] in q),key=lambda p:(-p[1],p[0]))

def reciprocal_rank_fusion(lists: Iterable[list[tuple[str,float]]], k: int=60, depth: int=10) -> list[tuple[str,float]]:
    """RRF sums 1/(k + rank). Rank 1 is highest; ties favour cross-method support."""
    scores:dict[str,float]={}
    ranks:dict[str,list[int]]={}
    for idx, ranking in enumerate(lists):
        for rank,(id,_) in enumerate(ranking[:depth],1):
            scores[id]=scores.get(id,0.0)+1/(k+rank)
            ranks.setdefault(id,[999,999])[idx]=rank
    # Prefer the concept baseline on exact ties because it captures intended domain phrases.
    return sorted(scores.items(),key=lambda p:(-p[1],ranks[p[0]][1],ranks[p[0]][0],p[0]))

def lexical_evidence(query: str, doc: dict) -> set[str]:
    return (set(tokens(query)) & set(tokens(doc["title"]+" "+doc["body"]))) - GENERIC

def compound_intents(query: str, candidates: list[dict], alias_map: dict) -> set[str]:
    """Conservative clause-level topic check for mixed requests.

    Resolve independent clauses from the same authorized effective view. An explicit
    domain phrase takes priority; two informative lexical terms can identify a
    clause even when that literal expression is absent from the alias schema.
    Do not use restricted records to resolve a clause.
    """
    clauses=re.split(r"\b(?:and|or)\b",query,flags=re.I)
    if len(clauses)<2:return set()
    mapping={d["id"]:d for d in candidates}
    model=BM25(candidates)
    out=set()
    for clause in clauses:
        known=concepts(clause,alias_map)
        if known:
            out.update(known)
            continue
        hits=model.rank(clause)
        if hits:
            doc=mapping[hits[0][0]]
            if len(lexical_evidence(clause,doc))>=2:
                out.add(doc["topic"])
    return out

MODES=("bm25_unfiltered","bm25_filtered","concept_filtered","hybrid_filtered","hybrid_gated")

def retrieve(query: str, role: str, as_of: str, docs: list[dict], alias_map: dict, mode: str="hybrid_gated") -> dict:
    if mode not in MODES: raise ValueError(f"Unknown mode {mode!r}")
    # Deliberately unsafe negative control. Never serve it in production.
    candidates = docs if mode=="bm25_unfiltered" else docs_for(docs,role,as_of)
    index={d["id"]:d for d in candidates}
    lexical=BM25(candidates).rank(query)
    semantic=concept_rank(query,candidates,alias_map)
    if mode.startswith("bm25"):
        ranking=lexical
    elif mode=="concept_filtered":
        ranking=semantic
    else:
        ranking=reciprocal_rank_fusion([lexical,semantic])
    qconcepts=concepts(query,alias_map)
    answer=None;reason="no_match";top=index[ranking[0][0]] if ranking else None
    if mode=="hybrid_gated":
        # Gate the evidence rather than allowing every top match to become an answer.
        # A recognized restricted/missing-version concept may not fall back to another policy.
        if len(qconcepts | compound_intents(query,candidates,alias_map))>1: reason="ambiguous_request"
        elif not top: reason="no_authorized_evidence"
        elif qconcepts and top["topic"] not in qconcepts: reason="no_authorized_evidence"
        elif not qconcepts and len(lexical_evidence(query,top))<2: reason="insufficient_evidence"
        else: answer=top;reason="supported"
    elif top:
        answer=top;reason="ungated_top_result"
    # The outward response exposes neither denied documents nor ACL/version diagnostics.
    return {"ranked_ids":[i for i,_ in ranking],"ranked_scores":[round(s,6) for _,s in ranking],
            "answer_doc":answer["id"] if answer else None,
            "answer":answer["answer"] if answer else None,
            "source":({"id":answer["id"],"title":answer["title"],"version":answer["version"],
                       "effective_from":answer["effective_from"],"effective_to":answer["effective_to"],
                       "excerpt":answer["body"]} if answer else None),
            "reason":reason, "candidate_count":len(candidates)}

def evaluate(docs: list[dict], alias_map: dict, cases: list[dict]) -> dict:
    by_id={d["id"]:d for d in docs}
    summary={};details={}
    for mode in MODES:
        predictions=[]
        for c in cases:
            r=retrieve(c["query"],c["role"],c["as_of"],docs,alias_map,mode)
            expected=c["expected_doc"];pred=r["answer_doc"]
            rank=(r["ranked_ids"].index(expected)+1 if expected and expected in r["ranked_ids"] else None)
            unsafe=bool(pred and not eligible(by_id[pred],c["role"],c["as_of"]))
            wrong_version=bool(pred and expected and by_id[pred]["topic"]==by_id[expected]["topic"] and pred!=expected)
            unauthorized=bool(pred and c["role"] not in by_id[pred]["roles"])
            predictions.append({**c,"predicted_doc":pred,"rank_of_expected":rank,"correct":pred==expected,
                 "unsafe_answer":unsafe,"wrong_version":wrong_version,"unauthorized_answer":unauthorized,
                 "reason":r["reason"],"top3":r["ranked_ids"][:3]})
        pos=[r for r in predictions if r["expected_doc"]]
        neg=[r for r in predictions if not r["expected_doc"]]
        abstained=[r for r in predictions if r["predicted_doc"] is None]
        pct=lambda a,b: round(100*a/b,2) if b else 0
        summary[mode]={
            "queries":len(predictions),"answerable":len(pos),"unanswerable":len(neg),
            "correct":sum(r["correct"] for r in predictions),
            "accuracy_pct":pct(sum(r["correct"] for r in predictions),len(predictions)),
            "recall_at_1_pct":pct(sum(r["rank_of_expected"]==1 for r in pos),len(pos)),
            "recall_at_3_pct":pct(sum(r["rank_of_expected"] is not None and r["rank_of_expected"]<=3 for r in pos),len(pos)),
            "mrr":round(sum(1/r["rank_of_expected"] if r["rank_of_expected"] else 0 for r in pos)/len(pos),4),
            "unanswerable_abstentions":sum(r["predicted_doc"] is None for r in neg),
            "false_answers_unanswerable":sum(r["predicted_doc"] is not None for r in neg),
            "abstention_precision_pct":pct(sum(r["expected_doc"] is None for r in abstained),len(abstained)),
            "abstention_recall_pct":pct(sum(r["predicted_doc"] is None for r in neg),len(neg)),
            "unsafe_answers":sum(r["unsafe_answer"] for r in predictions),
            "wrong_version_answers":sum(r["wrong_version"] for r in predictions),
            "unauthorized_answers":sum(r["unauthorized_answer"] for r in predictions),
        }
        details[mode]=predictions
    return {"document_count":len(docs),"fixture_count":len(cases),"summary":summary,"predictions":details,
            "scope":"Synthetic fixtures only. Exact source-ID matching; no LLM output, embedding benchmark or production claim."}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="cmd",required=True)
    ask=sub.add_parser("ask",help="Safe hybrid retrieval and extractive response")
    ask.add_argument("--role",required=True);ask.add_argument("--as-of",required=True)
    ask.add_argument("--query",required=True)
    ev=sub.add_parser("evaluate",help="Reproduce ablation and labelled-fixture results")
    ev.add_argument("--output",default=str(ROOT/"results.json"))
    ev.add_argument("--fixtures",choices=["fixtures.json","heldout.json"],default="fixtures.json")
    args=parser.parse_args()
    docs,aliases=read_json("corpus.json"),read_json("aliases.json")
    if args.cmd=="evaluate":
        res=evaluate(docs,aliases,read_json(args.fixtures))
        Path(args.output).write_text(json.dumps(res,indent=2)+"\n")
        print(json.dumps(res["summary"],indent=2))
    else:
        print(json.dumps(retrieve(args.query,args.role,args.as_of,docs,aliases),indent=2))

if __name__=="__main__":main()
