"""Hash-gated local Chemistry 11 retrieval benchmark; no test-page access."""
from __future__ import annotations
import csv
import hashlib
import json
import math
import os
import re
from collections import Counter
from pathlib import Path
import sys

import numpy as np
import pymupdf
import torch
from transformers import AutoModel, AutoTokenizer

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from chem11_chapter_classification import load_source_records, test_ids
from pdf_source_guard import verify_source_pdf

PROTOCOL=ROOT/'docs/final_protocol_v2.0.md'
PROTOCOL_HASH_FILE=ROOT/'reports/final_protocol_v2.0_retrieval.sha256'
QUERY_FILE=ROOT/'reports/chem11_retrieval_query_set_v1.csv'
CORPUS_FILE=ROOT/'reports/chem11_chapter_classification_v1/split_manifest.csv'
HEALTH_FILE=ROOT/'reports/text_health_v1.csv'
OCR_CACHE=ROOT/'data/processed/chem11_chapter_classification_v1/repaired_text_cache.jsonl'
OUT=ROOT/'reports/chem11_retrieval_v1'
EXPECTED_PROTOCOL_HASH='9004031bc8dc21c59246733bfe452007451c8dd956501ba298c0b5e6c02bdfd0'
EXPECTED_QUERY_HASH='ab6a5a64036e2f21e4eaa555e121677978ec941b05bc5168181d636e7855036a'
QUERY_BOOTSTRAPS=10000
QUERY_SEED=20261118
MIXED=re.compile(r'\b[a-z]+[A-Z][A-Za-z]*\b')
WORD=re.compile(r'[A-Za-z]{3,}')
TOKEN=re.compile(r'(?u)\b\w\w+\b')
MODEL_REPO='models--sentence-transformers--all-MiniLM-L6-v2'
HF_CACHE=Path(os.environ.get('HF_HUB_CACHE',Path.home()/'.cache/huggingface/hub'))
MODEL_SNAPSHOTS=HF_CACHE/MODEL_REPO/'snapshots'


def sha(path:Path)->str:
    h=hashlib.sha256()
    with path.open('rb') as f:
        for block in iter(lambda:f.read(1024*1024),b''):h.update(block)
    return h.hexdigest()


def require_frozen_inputs():
    current=sha(PROTOCOL)
    recorded=PROTOCOL_HASH_FILE.read_text(encoding='ascii').split()[0]
    if current!=EXPECTED_PROTOCOL_HASH or recorded!=current:
        raise RuntimeError('Protocol hash missing or changed; retrieval is blocked.')
    qhash=sha(QUERY_FILE)
    if qhash!=EXPECTED_QUERY_HASH:
        raise RuntimeError('Registered query set hash mismatch; retrieval is blocked.')
    return current,qhash


def read_csv(path:Path):
    with path.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))


def text_trigger_ratio(text:str)->float:
    n=len(WORD.findall(text))
    return len(MIXED.findall(text))/n if n else 0.0


def load_embedding_model():
    snapshots=sorted(MODEL_SNAPSHOTS.glob('*'),key=lambda p:p.name)
    model_path=next((p for p in reversed(snapshots) if (p/'config.json').is_file()),None)
    if model_path is None:raise RuntimeError(f'Cached MiniLM model unavailable at {MODEL_SNAPSHOTS}')
    tokenizer=AutoTokenizer.from_pretrained(str(model_path),local_files_only=True)
    model=AutoModel.from_pretrained(str(model_path),local_files_only=True)
    model.eval()
    return tokenizer,model,model_path.name


def embeddings(texts,tokenizer,model):
    vectors=[]
    with torch.no_grad():
        for start in range(0,len(texts),16):
            batch=tokenizer(texts[start:start+16],padding=True,truncation=True,
                            max_length=256,return_tensors='pt')
            hidden=model(**batch).last_hidden_state
            mask=batch['attention_mask'].unsqueeze(-1)
            pooled=(hidden*mask).sum(1)/mask.sum(1).clamp(min=1)
            pooled=torch.nn.functional.normalize(pooled,p=2,dim=1)
            vectors.append(pooled.cpu().numpy().astype(np.float32))
    return np.concatenate(vectors,axis=0)


def bm25_rank(texts,query,page_ids,k1=1.5,b=0.75):
    docs=[TOKEN.findall(t.casefold()) for t in texts]
    n=len(docs); lengths=np.asarray([len(x) for x in docs],dtype=float)
    avg=float(lengths.mean()) if n else 0.0
    postings={}
    doc_tf=[]
    for i,tokens in enumerate(docs):
        tf=Counter(tokens);doc_tf.append(tf)
        for term in tf:postings.setdefault(term,[]).append(i)
    qterms=TOKEN.findall(query.casefold())
    scores=np.zeros(n,dtype=np.float64)
    if avg==0:return list(range(n)),scores
    for term in qterms:
        hit=postings.get(term)
        if not hit:continue
        df=len(hit)
        idf=math.log(1+(n-df+0.5)/(df+0.5))
        for i in hit:
            tf=doc_tf[i][term]
            denom=tf+k1*(1-b+b*lengths[i]/avg)
            scores[i]+=idf*tf*(k1+1)/denom
    order=sorted(range(n),key=lambda i:(-scores[i],page_ids[i]))
    return order,scores


def query_scores(order,score_values,page_ids,relevant):
    ranks=[page_ids[i] for i in order]
    first=next((i+1 for i,pid in enumerate(ranks) if pid in relevant),None)
    recall=sum(pid in relevant for pid in ranks[:5])/len(relevant) if relevant else 0.0
    mrr=1/first if first else 0.0
    return recall,mrr,ranks[:5]


def bootstrap_mean(vals,rng):
    vals=np.asarray(vals,dtype=np.float64)
    samples=np.empty(QUERY_BOOTSTRAPS,dtype=np.float64)
    n=len(vals)
    for i in range(QUERY_BOOTSTRAPS):samples[i]=vals[rng.integers(0,n,size=n)].mean()
    return float(vals.mean()),[float(x) for x in np.quantile(samples,[0.025,0.975])]


def main():
    os.environ['HF_HUB_OFFLINE']='1';os.environ['TRANSFORMERS_OFFLINE']='1';os.environ['HF_HUB_DISABLE_TELEMETRY']='1'
    protocol_hash,query_hash=require_frozen_inputs()
    excluded=test_ids()
    corpus=read_csv(CORPUS_FILE)
    page_ids=[r['page_id'] for r in corpus]
    if len(page_ids)!=305 or len(set(page_ids))!=305:raise RuntimeError('Unexpected or duplicate retrieval corpus IDs')
    if set(page_ids)&excluded:raise RuntimeError('A frozen test ID is in the retrieval corpus')
    queries=read_csv(QUERY_FILE)
    if len(queries)!=72:raise RuntimeError('Query set count changed')
    for q in queries:
        relevant=set(q['relevant_page_ids'].split(';'))
        if not relevant or not relevant<=set(page_ids) or relevant&excluded:
            raise RuntimeError(f'Invalid relevant page set for {q["query_id"]}')

    sources=load_source_records(); source_hashes={}
    docs={}
    for part,row in sources.items():
        record=verify_source_pdf(row['pdf'],row['source_sha256'],('active',))
        source_hashes[part]=record['source_sha256']
        path=Path(row['pdf']);path=path if path.is_absolute() else ROOT/path
        docs[int(part)]=pymupdf.open(path)
    try:
        # Only IDs in the previously frozen non-test chapter corpus are read.
        native={}
        for pid in page_ids:
            m=re.fullmatch(r'11_Chemistry_(\d+)_p(\d+)',pid)
            if not m:raise RuntimeError(f'Unexpected page ID: {pid}')
            part,physical=map(int,m.groups())
            if pid in excluded:raise RuntimeError(f'Test-page guard tripped before text read: {pid}')
            native[pid]=docs[part][physical-1].get_text().strip()
    finally:
        for doc in docs.values():doc.close()

    # Use the Chapter-11 experiment's local OCR cache, but only for pages whose
    # exact unrounded native-text ratio exceeds the preregistered threshold.
    ratios={pid:text_trigger_ratio(t) for pid,t in native.items()}
    triggered={pid for pid,r in ratios.items() if r>0.03}
    cache={}
    with OCR_CACHE.open(encoding='utf-8') as f:
        for line in f:
            row=json.loads(line)
            if row['page_id'] in excluded:raise RuntimeError('Test ID found in local OCR cache')
            if row['page_id'] not in native:raise RuntimeError('OCR cache ID outside approved corpus')
            part=int(row['page_id'].split('_')[2])
            if row['source_sha256'].lower()!=source_hashes[str(part)].lower():
                raise RuntimeError(f'Stale OCR cache source hash for {row["page_id"]}')
            cache[row['page_id']]=row['repaired_text']
    missing=triggered-set(cache)
    if missing:raise RuntimeError(f'Missing local OCR cache for {len(missing)} threshold-triggered pages')
    repaired={pid:(cache[pid] if pid in triggered else text) for pid,text in native.items()}

    relevant=[set(q['relevant_page_ids'].split(';')) for q in queries]
    triggered_queries=[any(pid in triggered for pid in rel) for rel in relevant]
    groups={
        ('BM25','native'):native,
        ('BM25','repaired'):repaired,
    }
    page_ids_ordered=page_ids
    query_results=[]; rankings=[]
    tokenizer,model,model_revision=load_embedding_model()
    native_vectors=embeddings([native[p] for p in page_ids_ordered]+[q['query'] for q in queries],tokenizer,model)
    repaired_vectors=embeddings([repaired[p] for p in page_ids_ordered]+[q['query'] for q in queries],tokenizer,model)
    del model,tokenizer
    dense_groups={
        ('MiniLM','native'):native_vectors,
        ('MiniLM','repaired'):repaired_vectors,
    }
    full_metrics=[];triggered_metrics=[]
    systems=[('BM25','native'),('BM25','repaired'),('MiniLM','native'),('MiniLM','repaired')]
    for system,text_source in systems:
        if system=='BM25':
            texts=[groups[(system,text_source)][p] for p in page_ids_ordered]
            for qi,q in enumerate(queries):
                order,scores=bm25_rank(texts,q['query'],page_ids_ordered)
                rec,mrr,top=query_scores(order,scores,page_ids_ordered,relevant[qi])
                vec=dense_groups.get((system,text_source))
                is_triggered=triggered_queries[qi]
                query_results.append({'query_id':q['query_id'],'system':system,'text_source':text_source,
                                      'triggered_relevant':is_triggered,'recall_at_5':rec,'mrr':mrr,
                                      'relevant_count':len(relevant[qi]),'top5_page_ids':';'.join(top)})
                for rank,i in enumerate(order[:5],1):
                    rankings.append({'query_id':q['query_id'],'system':system,'text_source':text_source,
                                     'rank':rank,'page_id':page_ids_ordered[i],
                                     'score':float(scores[i]),'relevant':page_ids_ordered[i] in relevant[qi]})
        else:
            vectors=dense_groups[(system,text_source)]
            pv=vectors[:len(page_ids_ordered)];qv=vectors[len(page_ids_ordered):]
            similarities=qv@pv.T
            for qi,q in enumerate(queries):
                order=sorted(range(len(page_ids_ordered)),key=lambda i:(-float(similarities[qi,i]),page_ids_ordered[i]))
                rec,mrr,top=query_scores(order,similarities[qi],page_ids_ordered,relevant[qi])
                is_triggered=triggered_queries[qi]
                query_results.append({'query_id':q['query_id'],'system':system,'text_source':text_source,
                                      'triggered_relevant':is_triggered,'recall_at_5':rec,'mrr':mrr,
                                      'relevant_count':len(relevant[qi]),'top5_page_ids':';'.join(top)})
                for rank,i in enumerate(order[:5],1):
                    rankings.append({'query_id':q['query_id'],'system':system,'text_source':text_source,
                                     'rank':rank,'page_id':page_ids_ordered[i],
                                     'score':float(similarities[qi,i]),'relevant':page_ids_ordered[i] in relevant[qi]})
    OUT.mkdir(parents=True,exist_ok=True)
    rng=np.random.Generator(np.random.PCG64(QUERY_SEED))
    for system,text_source in systems:
        group=[r for r in query_results if r['system']==system and r['text_source']==text_source]
        for subset,items in [('all_queries',group),('triggered_relevant_queries',[r for r in group if r['triggered_relevant']])]:
            if not items:raise RuntimeError(f'Empty query subset: {subset}')
            recall,recall_ci=bootstrap_mean([r['recall_at_5'] for r in items],rng)
            mrr,mrr_ci=bootstrap_mean([r['mrr'] for r in items],rng)
            full_metrics.append({'system':system,'text_source':text_source,'subset':subset,'n_queries':len(items),
                                 'mean_recall_at_5':recall,'recall_ci_low':recall_ci[0],'recall_ci_high':recall_ci[1],
                                 'mean_mrr':mrr,'mrr_ci_low':mrr_ci[0],'mrr_ci_high':mrr_ci[1]})
    for fname,rows in [('query_metrics.csv',query_results),('top5_rankings.csv',rankings),('aggregate_metrics.csv',full_metrics)]:
        with (OUT/fname).open('x',encoding='utf-8-sig',newline='') as f:
            writer=csv.DictWriter(f,fieldnames=list(rows[0]));writer.writeheader();writer.writerows(rows)
    meta={'protocol_sha256':protocol_hash,'query_set_sha256':query_hash,
          'book_sha256':source_hashes,'corpus_pages':len(page_ids),'excluded_test_ids':sorted(excluded),
          'test_ids_in_corpus':0,'test_ids_read':0,'queries':len(queries),
          'unique_relevant_pages':len({pid for q in relevant for pid in q}),
          'threshold_triggered_pages':len(triggered),'triggered_relevant_queries':sum(triggered_queries),
          'repair_rule':'same MIXED/WORD regex as text_health_v1; unrounded mixed ratio strictly > 0.03',
          'tesseract_text_source':'local hash-guarded cache from 300 dpi OCR; only threshold-triggered OCR entries selected',
          'embedding_model':'sentence-transformers/all-MiniLM-L6-v2','embedding_snapshot':model_revision,
          'miniLM_max_length':256,'bm25_k1':1.5,'bm25_b':0.75,
          'bootstrap_unit':'query','bootstrap_replicates':QUERY_BOOTSTRAPS,'bootstrap_seed':QUERY_SEED}
    (OUT/'run_metadata.json').write_text(json.dumps(meta,indent=2)+'\n',encoding='utf-8')
    for row in full_metrics:
        print(f"{row['system']} {row['text_source']} {row['subset']} n={row['n_queries']} "
              f"R@5={row['mean_recall_at_5']:.4f} [{row['recall_ci_low']:.4f},{row['recall_ci_high']:.4f}] "
              f"MRR={row['mean_mrr']:.4f} [{row['mrr_ci_low']:.4f},{row['mrr_ci_high']:.4f}]")
    print('Wrote local-only retrieval result tables to',OUT)

if __name__=='__main__':main()
