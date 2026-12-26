"""Reconstruct full eligible-page rankings and evaluate page-level RRF."""
from __future__ import annotations
import csv, hashlib, json, math, re, sys, time
from pathlib import Path
from statistics import mean
from typing import Any

import numpy as np
import torch
from rank_bm25 import BM25Okapi
from sentence_transformers import SentenceTransformer

VERSION="1.0.0"; ROOT=Path(__file__).resolve().parent.parent
SILVER=ROOT/'data/evaluation/pcm_queries_silver_v1.jsonl'
MAP=ROOT/'reports/pcm_chapter_page_map_v2.json'
BM25_JSON=ROOT/'reports/bm25_baseline_v1.json'; DENSE_JSON=ROOT/'reports/dense_baseline_v1.json'
BM25_CSV=ROOT/'data/evaluation/bm25_baseline_per_query_v1.csv'; DENSE_CSV=ROOT/'data/evaluation/dense_baseline_per_query_v1.csv'
DENSE_CHUNKS=ROOT/'data/processed/retrieval_chunks_dense_v1/chunks_200.jsonl'
DENSE_INDEX=ROOT/'data/processed/dense_index_v1'; MODEL='sentence-transformers/all-MiniLM-L6-v2'
OUT_JSON=ROOT/'reports/hybrid_rrf_v1.json'; OUT_MD=ROOT/'reports/hybrid_rrf_v1.md'; OUT_CSV=ROOT/'data/evaluation/hybrid_rrf_per_query_v1.csv'
SIZES=(400,600,800); KS=(20,60,100); METRICS=('recall_at_5','recall_at_10','mrr_at_10','ndcg_at_10')
PID=re.compile(rb'"page_id"\s*:\s*"([^"]+)"'); CID=re.compile(rb'"chunk_id"\s*:\s*"([^"]+)"'); WORD=re.compile(r'\w+',re.UNICODE)

def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def jl(p): return [json.loads(x) for x in p.read_text(encoding='utf-8').splitlines() if x.strip()]
def allowlist():
 o=json.loads(MAP.read_text(encoding='utf-8')); ids=set()
 def walk(x):
  if isinstance(x,dict):
   ids.update(x.get('mapped_canonical_page_ids',[])); [walk(v) for v in x.values()]
  elif isinstance(x,list): [walk(v) for v in x]
 walk(o)
 if len(ids)!=1615: raise ValueError(f'Expected 1615 eligible pages, found {len(ids)}')
 return ids
def tok(s): return WORD.findall(s.lower())
def dcg(r): return sum(x/math.log2(i+2) for i,x in enumerate(r))
def metrics(ranked,rel):
 rel=set(rel); ranks=[i+1 for i,p in enumerate(ranked) if p in rel]
 return {'recall_at_5':sum(x<=5 for x in ranks)/len(rel),'recall_at_10':sum(x<=10 for x in ranks)/len(rel),
  'mrr_at_10':1/min((x for x in ranks if x<=10),default=math.inf) if any(x<=10 for x in ranks) else 0.,
  'ndcg_at_10':dcg([int(p in rel) for p in ranked[:10]])/dcg([1]*min(10,len(rel))) if rel else 0.},ranks
def mean_metrics(rows): return {'query_count':len(rows),'metrics':{m:mean(r['metrics'][m] for r in rows) if rows else 0. for m in METRICS}}
def eligible_chunks(path,size,allowed):
 chunks=[]; seen=set(); pages=set(); n=0
 with path.open('rb') as f:
  for line_no,line in enumerate(f,1):
   if not line.strip(): continue
   cm,pm=CID.search(line),PID.search(line)
   if not cm or not pm: raise ValueError(f'Missing chunk/page id: {path}:{line_no}')
   cid=cm.group(1).decode('ascii'); pid=pm.group(1).decode('ascii'); n+=1
   if cid in seen: raise ValueError(f'Duplicate chunk ID: {cid}')
   seen.add(cid)
   if pid not in allowed: continue
   row=json.loads(line.decode('utf-8'))
   if row['chunk_id']!=cid or row['page_id']!=pid or row['chunk_size']!=size: raise ValueError(f'Bad chunk metadata: {path}:{line_no}')
   chunks.append({'chunk_id':cid,'page_id':pid,'tokens':tok(row['text'])}); pages.add(pid)
 return chunks,n,len(pages)
def full_rankings_bm25(labels,allowed):
 out={}; runtimes={}; counts={}
 for size in SIZES:
  start=time.perf_counter(); chunks,total,npages=eligible_chunks(ROOT/f'data/processed/retrieval_chunks_v1/chunks_{size}.jsonl',size,allowed)
  bm=BM25Okapi([c['tokens'] for c in chunks]); qr={}
  for q in labels:
   if q['decision']!='relevant': continue
   scores=bm.get_scores(tok(q['query'])); ps={}
   for c,s in zip(chunks,scores): ps[c['page_id']]=max(ps.get(c['page_id'],-math.inf),float(s))
   qr[q['query_id']]=[p for p,_ in sorted(ps.items(),key=lambda z:(-z[1],z[0]))]
  out[size]=qr; runtimes[str(size)]=time.perf_counter()-start; counts[str(size)]={'chunks_total':total,'chunks_indexed':len(chunks),'eligible_pages':npages}
 return out,runtimes,counts
def full_dense_rankings(labels,allowed):
 start=time.perf_counter(); ddir=DENSE_INDEX
 manifest=json.loads((ddir/'index_manifest.json').read_text(encoding='utf-8'))
 if manifest['model']!=MODEL or manifest['normalized'] is not True or manifest['similarity_metric']!='cosine': raise ValueError('Dense model/normalization differs from manifest')
 chunkpath=DENSE_CHUNKS
 if sha(chunkpath)!=manifest['chunk_file_sha256']: raise ValueError('Dense chunk hash does not match index manifest')
 vec=np.load(ddir/'embeddings.npy',mmap_mode='r'); ids=[x['chunk_id'] for x in jl(ddir/'chunk_ids.jsonl')]
 if vec.shape!=(len(ids),manifest['dimensions']) or vec.shape!=tuple(manifest['embedding_shape']): raise ValueError('Embedding/mapping dimensions mismatch')
 if len(ids)!=len(set(ids)) or not np.isfinite(vec).all() or not np.allclose(np.linalg.norm(vec,axis=1),1,atol=1e-4): raise ValueError('Dense vector integrity/normalization failure')
 chunks=[]; rows=[]; seen=set(); total=0
 with chunkpath.open('rb') as f:
  for i,line in enumerate(f):
   if not line.strip(): continue
   cm,pm=CID.search(line),PID.search(line)
   if not cm or not pm: raise ValueError(f'Missing dense chunk/page ID at row {i}')
   cid=cm.group(1).decode('ascii'); pid=pm.group(1).decode('ascii'); total+=1
   if cid in seen: raise ValueError(f'Duplicate dense chunk ID {cid}')
   seen.add(cid)
   if cid!=ids[i]: raise ValueError(f'Dense vector mapping mismatch row {i}')
   if pid not in allowed: continue
   row=json.loads(line.decode('utf-8'))
   chunks.append({'chunk_id':cid,'page_id':pid}); rows.append(i)
 if total!=len(ids): raise ValueError('Dense chunk/mapping row count mismatch')
 vectors=np.asarray(vec[rows],dtype=np.float32)
 model=SentenceTransformer(MODEL,local_files_only=True)
 if model.max_seq_length!=manifest['max_sequence_length']: raise ValueError('Dense model sequence length mismatch')
 torch.manual_seed(0); torch.use_deterministic_algorithms(True); model.eval()
 qrows=[q for q in labels if q['decision']=='relevant']; qvec=model.encode([q['query'] for q in qrows],batch_size=manifest['batch_size'],show_progress_bar=False,convert_to_numpy=True,normalize_embeddings=True)
 if qvec.shape!=(len(qrows),manifest['dimensions']) or not np.isfinite(qvec).all() or not np.allclose(np.linalg.norm(qvec,axis=1),1,atol=1e-4): raise ValueError('Query vector shape/normalization failure')
 result={}
 for q,v in zip(qrows,qvec):
  scores=vectors@v; ps={}
  for c,s in zip(chunks,scores): ps[c['page_id']]=max(ps.get(c['page_id'],-math.inf),float(s))
  result[q['query_id']]=[p for p,_ in sorted(ps.items(),key=lambda z:(-z[1],z[0]))]
 return result,time.perf_counter()-start,{'chunks_total':total,'chunks_indexed':len(chunks),'eligible_pages':len({c['page_id'] for c in chunks})}
def main():
 start=time.perf_counter(); labels=jl(SILVER); b=json.loads(BM25_JSON.read_text(encoding='utf-8')); d=json.loads(DENSE_JSON.read_text(encoding='utf-8')); allowed=allowlist()
 evals=[q for q in labels if q['decision']=='relevant' and q['relevant_page_ids']]; excluded=[q for q in labels if q['decision']=='uncertain']
 if len(evals)!=24 or [q['query_id'] for q in excluded]!=['PCM12-MAT-004']: raise ValueError('Unexpected silver evaluation scope')
 ids={q['query_id'] for q in evals}; rel={q['query_id']:q['relevant_page_ids'] for q in evals}
 dense_rows={q['query_id']:q for q in d['per_query_results']}
 if set(dense_rows)!=set(q['query_id'] for q in labels): raise ValueError('Dense query ID set differs from silver')
 if d['retrieval_scope']['eligible_page_ids']!=len(allowed) or b['retrieval_scope']['eligible_mapped_page_ids']!=len(allowed): raise ValueError('Baseline eligible page scope differs')
 for q in labels:
  dr=dense_rows[q['query_id']]
  if dr['relevant_page_ids']!=q['relevant_page_ids'] or dr['review_method']!=q['review_method']: raise ValueError(f'Dense labels disagree for {q["query_id"]}')
 bmrank,bruntime,bcounts=full_rankings_bm25(labels,allowed); derank,druntime,dcounts=full_dense_rankings(labels,allowed)
 # Verify reconstructed top-10 page orders and metrics match saved baseline outputs.
 for size in SIZES:
  rows={r['query_id']:r for r in b['configurations'][str(size)]['per_query_results']}
  if set(rows)!=set(q['query_id'] for q in labels): raise ValueError(f'BM25 query IDs mismatch at {size}')
  for q in evals:
   row=rows[q['query_id']]; rank=bmrank[size][q['query_id']]
   if row['relevant_page_ids']!=rel[q['query_id']] or row['review_method']!=q['review_method']: raise ValueError('BM25 relevant labels differ')
   if [x['page_id'] for x in row['ranked_pages']]!=rank[:10]: raise ValueError(f'BM25 reconstructed ranking mismatch {size} {q["query_id"]}')
   mm,_=metrics(rank,rel[q['query_id']])
   if any(abs(mm[k]-row['metrics'][k])>1e-12 for k in METRICS): raise ValueError(f'BM25 metric mismatch {size} {q["query_id"]}')
 for q in evals:
  row=dense_rows[q['query_id']]; rank=derank[q['query_id']]
  if [x['page_id'] for x in row['ranked_pages']]!=rank[:10]: raise ValueError(f'Dense reconstructed ranking mismatch {q["query_id"]}')
  mm,_=metrics(rank,rel[q['query_id']])
  if any(abs(mm[k]-row['metrics'][k])>1e-12 for k in METRICS): raise ValueError(f'Dense metric mismatch {q["query_id"]}')
 hybrid={}; all_per=[]
 for size in SIZES:
  for k in KS:
   t=time.perf_counter(); per=[]
   for q in evals:
    rb=bmrank[size][q['query_id']]; rd=derank[q['query_id']]
    fused={}
    for rank,pid in enumerate(rb,1): fused[pid]=fused.get(pid,0)+1/(k+rank)
    for rank,pid in enumerate(rd,1): fused[pid]=fused.get(pid,0)+1/(k+rank)
    ranked=sorted(fused,key=lambda pid:(-fused[pid],pid)); mm,ranks=metrics(ranked,rel[q['query_id']])
    if len(ranked)!=len(set(ranked)): raise ValueError('Duplicate page in fused ranking')
    per.append({'query_id':q['query_id'],'query':q['query'],'review_method':q['review_method'],'decision':'relevant','status':'evaluated','relevant_page_ids':rel[q['query_id']],'metrics':mm,'relevant_ranks':ranks,'ranked_pages':[{'page_id':pid,'score':fused[pid]} for pid in ranked[:10]]})
   fusion_runtime=time.perf_counter()-t
   groups={'all_evaluable':mean_metrics(per),'inherited_ai_proposal':mean_metrics([x for x in per if x['review_method']=='inherited_ai_proposal']),'codex_ai_page_review':mean_metrics([x for x in per if x['review_method']=='codex_ai_page_review'])}
   key=f'bm25_{size}_rrf_k_{k}'; hybrid[key]={'bm25_chunk_size':size,'rrf_k':k,'groups':groups,'runtime_seconds':fusion_runtime,'per_query_results':per}
   all_per.extend((key,x) for x in per)
 # Best each metric and baseline comparisons.
 best={}
 for m in METRICS:
  mx=max(x['groups']['all_evaluable']['metrics'][m] for x in hybrid.values()); best[m]={'value':mx,'configurations':[key for key,x in hybrid.items() if abs(x['groups']['all_evaluable']['metrics'][m]-mx)<1e-12]}
 comparisons={}
 for key,x in hybrid.items():
  size=x['bm25_chunk_size']; hm=x['groups']['all_evaluable']['metrics']; bm=b['configurations'][str(size)]['groups']['all_evaluable']['metrics']; dm=d['groups']['all_evaluable']['metrics']
  comparisons[key]={metric:{'hybrid':hm[metric],'bm25_only':bm[metric],'dense_only':dm[metric],'improves_bm25':hm[metric]>bm[metric]+1e-12,'improves_dense':hm[metric]>dm[metric]+1e-12} for metric in METRICS}
 # excluded query echoed once for each configuration in per-query output.
 excluded_rows=[{'query_id':q['query_id'],'query':q['query'],'review_method':q['review_method'],'decision':q['decision'],'status':'excluded_uncertain','excluded_reason':'decision_uncertain','relevant_page_ids':q['relevant_page_ids'],'metrics':None,'relevant_ranks':[],'ranked_pages':[]} for q in excluded]
 cfg_results={}
 for key,x in hybrid.items(): cfg_results[key]=x['per_query_results']+excluded_rows
 report={'schema_version':'1.0','script_version':VERSION,'script_path':'src/run_hybrid_rrf.py','python_executable':sys.executable,
  'method':{'formula':'RRF(page)=1/(k+BM25_rank)+1/(k+Dense_rank)','rank_numbering':'1-based','raw_scores_used':False,'missing_rank_contribution':0,'aggregation':'page-level unique rankings; source scores are not used','tie_break':'ascending page_id','metrics':'same binary page-level definitions as baselines'},
  'evaluation_scope':{'evaluable_queries':24,'excluded_query_ids':[q['query_id'] for q in excluded],'eligible_mapped_pages':1615,'relevant_page_ids':len({p for q in evals for p in q['relevant_page_ids']}),'restricted_text_policy':'Only eligible mapped chunk text was decoded; other page rows were inspected as bytes for IDs only.'},
  'source_reconstruction':{'bm25_full_page_rankings_runtime_seconds':bruntime,'dense_full_page_rankings_runtime_seconds':druntime,'bm25_chunk_counts':bcounts,'dense_chunk_counts':dcounts,'top10_and_metrics_reproduced_from_saved_baselines':True},
  'configurations':hybrid,'per_query_results':cfg_results,'best_by_metric':best,'baseline_comparison':comparisons,'total_runtime_seconds':time.perf_counter()-start,
  'validation':['Same 25 query IDs, 24 evaluated and the same uncertain ID across silver labels and both baseline reports.','Relevant page ID arrays and review methods agree across silver labels and both baselines.','Both baselines report the same 1,615 eligible pages; reconstructed full rankings contain those unique page IDs.','Reconstructed BM25 and dense top-10 rankings and all four metrics match their saved baseline outputs.','Fused rankings contain unique page IDs; source ranks are 1-based and no raw retrieval score is used.','Only eligible page text was decoded; excluded page chunk rows were scanned as bytes for ID alignment only.','Hybrid per-query CSV and JSON results are checked for agreement.'],
  'sha256':{}}
 paths=[SILVER,MAP,BM25_JSON,DENSE_JSON,BM25_CSV,DENSE_CSV,ROOT/'src/run_bm25_baseline.py',ROOT/'src/run_dense_baseline.py']+[ROOT/f'data/processed/retrieval_chunks_v1/chunks_{s}.jsonl' for s in SIZES]+[DENSE_CHUNKS,DENSE_INDEX/'index_manifest.json',DENSE_INDEX/'embeddings.npy',DENSE_INDEX/'chunk_ids.jsonl']
 report['sha256']={p.relative_to(ROOT).as_posix():sha(p) for p in paths}; report['sha256']['src/run_hybrid_rrf.py']=sha(Path(__file__).resolve())
 OUT_CSV.parent.mkdir(parents=True,exist_ok=True)
 fields=['configuration','bm25_chunk_size','rrf_k','query_id','query','decision','review_method','status','excluded_reason','relevant_page_ids','relevant_ranks',*METRICS,'ranked_pages']
 with OUT_CSV.open('w',encoding='utf-8',newline='') as f:
  w=csv.DictWriter(f,fieldnames=fields); w.writeheader()
  for key,rows in cfg_results.items():
   cfg=hybrid[key]
   for row in rows:
    mm=row.get('metrics') or {}; w.writerow({'configuration':key,'bm25_chunk_size':cfg['bm25_chunk_size'],'rrf_k':cfg['rrf_k'],'query_id':row['query_id'],'query':row['query'],'decision':row['decision'],'review_method':row['review_method'],'status':row['status'],'excluded_reason':row.get('excluded_reason',''),'relevant_page_ids':json.dumps(row['relevant_page_ids']),'relevant_ranks':json.dumps(row['relevant_ranks']),**{m:mm.get(m,'') for m in METRICS},'ranked_pages':json.dumps(row['ranked_pages'])})
 OUT_JSON.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 with OUT_CSV.open(encoding='utf-8',newline='') as f: csvrows=list(csv.DictReader(f))
 if len(csvrows)!=9*25: raise ValueError('Hybrid CSV row count mismatch')
 lookup={(cfg,r['query_id']):r for cfg,rows in cfg_results.items() for r in rows}
 for cr in csvrows:
  r=lookup[(cr['configuration'],cr['query_id'])]
  for field in ('query','decision','review_method','status'):
   if cr[field]!=r[field]: raise ValueError(f'CSV/JSON mismatch {field} {cr["query_id"]}')
  if json.loads(cr['ranked_pages'])!=r['ranked_pages'] or json.loads(cr['relevant_page_ids'])!=r['relevant_page_ids']: raise ValueError('CSV/JSON ranking/label mismatch')
  mm=r.get('metrics') or {}
  for m in METRICS:
   if mm and abs(float(cr[m])-mm[m])>1e-12: raise ValueError(f'CSV/JSON metric mismatch {m}')
 report['validation'].append('CSV and JSON agree for all 225 configuration/query rows.')
 OUT_JSON.write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
 lines=['# Hybrid Retrieval with Reciprocal Rank Fusion v1','','Development-only evaluation using AI-assisted silver labels; these are not human-verified gold labels or a held-out test set.','',f"Evaluated 24 queries and excluded {', '.join(report['evaluation_scope']['excluded_query_ids'])}. Eligible retrieval scope: 1,615 mapped pages. RRF combines full unique-page rankings; baseline top-10 rankings were reproduced and checked before fusion.",'','## Overall results','','| Configuration | Queries | Recall@5 | Recall@10 | MRR@10 | nDCG@10 | Runtime (s) |','|---|---:|---:|---:|---:|---:|---:|']
 for key,x in hybrid.items():
  g=x['groups']['all_evaluable']; m=g['metrics']; lines.append(f"| {key} | {g['query_count']} | {m['recall_at_5']:.4f} | {m['recall_at_10']:.4f} | {m['mrr_at_10']:.4f} | {m['ndcg_at_10']:.4f} | {x['runtime_seconds']:.4f} |")
 lines+=['','## Best configuration per metric','']
 for m,x in best.items(): lines.append(f"- {m}: {', '.join(x['configurations'])} ({x['value']:.4f})")
 lines+=['','## Review-method metrics','','| Configuration | Method | Queries | Recall@5 | Recall@10 | MRR@10 | nDCG@10 |','|---|---|---:|---:|---:|---:|---:|']
 for key,x in hybrid.items():
  for method in ('inherited_ai_proposal','codex_ai_page_review'):
   g=x['groups'][method]; m=g['metrics']; lines.append(f"| {key} | {method} | {g['query_count']} | {m['recall_at_5']:.4f} | {m['recall_at_10']:.4f} | {m['mrr_at_10']:.4f} | {m['ndcg_at_10']:.4f} |")
 lines+=['','## Comparison with BM25-only and dense-only','','Improvement is assessed metric-by-metric against the corresponding BM25 chunk size and dense baseline. See the JSON `baseline_comparison` for exact values and boolean comparisons.']
 for key,vals in comparisons.items():
  wins_b=sum(v['improves_bm25'] for v in vals.values()); wins_d=sum(v['improves_dense'] for v in vals.values()); lines.append(f'- {key}: improves over corresponding BM25 on {wins_b}/4 metrics and dense on {wins_d}/4 metrics.')
 lines+=['','## Per-query metrics','','The JSON and CSV contain all per-query metrics and top-10 fused page rankings for each of the nine configurations. The uncertain query is included as an excluded row per configuration.','',f"Reconstructed BM25 ranking time: {sum(bruntime.values()):.3f}s total; dense ranking time including query model loading/encoding: {druntime:.3f}s; hybrid total runtime: {report['total_runtime_seconds']:.3f}s.",'','## Validation']+[f'- {x}' for x in report['validation']]+['','## Input and artifact SHA-256']+[f'- `{p}`: `{v}`' for p,v in report['sha256'].items()]
 OUT_MD.write_text('\n'.join(lines)+'\n',encoding='utf-8')
 print(json.dumps({'outputs':[str(OUT_JSON),str(OUT_MD),str(OUT_CSV)],'best_by_metric':best,'groups':{k:{z:v['groups'][z] for z in ('all_evaluable','inherited_ai_proposal','codex_ai_page_review')} for k,v in hybrid.items()},'validation':report['validation'],'runtime':report['total_runtime_seconds']},indent=2))
if __name__=='__main__': main()
