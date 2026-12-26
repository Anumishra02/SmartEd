"""Create the fixed, contents-derived Chemistry 11 retrieval query set."""
from __future__ import annotations
import csv
import re
import sys
from pathlib import Path
import pymupdf
ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(Path(__file__).resolve().parent))
from chem11_chapter_classification import (
    CHAPTERS, CONTENTS_PAGES, END_PRINTED_PAGE, chapter_page_ranges,
    load_source_records, normalize_title, page_id, test_ids,
)
from pdf_source_guard import verify_source_pdf
OUT=ROOT/'reports/chem11_retrieval_query_set_v1.csv'
SECTION=re.compile(r'^\s*(\d{1,2})\.(\d{1,2})\s*(.*)$')
UNIT=re.compile(r'^\s*Unit\s+\d+\b',re.I)

def parse_sections(text: str):
    lines=[re.sub(r'\s+',' ',line).strip() for line in text.splitlines()]
    starts=[]
    for i,line in enumerate(lines):
        m=SECTION.match(line)
        if m: starts.append((i,int(m.group(1)),int(m.group(2)),m.group(3).strip()))
    rows=[]
    for pos,(begin,unit,section,tail) in enumerate(starts):
        finish=starts[pos+1][0] if pos+1<len(starts) else len(lines)
        chunk=[tail] + [x for x in lines[begin+1:finish] if x]
        # Trim before any next Unit/appendix/answer contents block.
        for j,line in enumerate(chunk):
            if UNIT.match(line) or line.casefold().startswith(('appendices','answers','contents of chemistry')):
                chunk=chunk[:j]; break
        page=None
        numeric=[i for i,line in enumerate(chunk) if re.fullmatch(r'\d{1,3}',line)]
        if numeric:
            marker=numeric[0]
            page=int(chunk[marker])
            prefix=chunk[:marker]
            continuation=[]
            for line in chunk[marker+1:]:
                low=line.casefold()
                if (low.startswith(('reprint','chemistry','answers','contents of'))
                        or re.fullmatch(r'\([^)]*\)',line)
                        or re.fullmatch(r'\d{1,3}',line)):
                    continue
                continuation.append(line)
            chunk=prefix+continuation
        elif chunk:
            m=re.search(r'\s+(\d{1,3})\s*$',chunk[-1])
            if m:
                page=int(m.group(1));chunk[-1]=chunk[-1][:m.start()].strip()
        heading=' '.join(x for x in chunk if x).strip(' \t–-')
        if page is None or not heading:
            raise ValueError(f'Could not parse contents entry {unit}.{section}: {chunk!r}')
        rows.append({'unit':unit,'section':section,'section_id':f'{unit}.{section}',
                     'heading':heading,'printed_start':page})
    return rows

def main():
    excluded=test_ids()
    sources=load_source_records()
    docs={};ranges={}
    try:
        for part,row in sources.items():
            verify_source_pdf(row['pdf'],row['source_sha256'],('active',))
            path=Path(row['pdf']); path=path if path.is_absolute() else ROOT/path
            docs[int(part)]=pymupdf.open(path)
        ranges=chapter_page_ranges(docs,excluded)
        allrows=[]
        for part in (1,2):
            text='\n'.join(docs[part][p-1].get_text() for p in CONTENTS_PAGES[part])
            sections=parse_sections(text)
            allrows.extend((part,row) for row in sections)
        starts={n:(1 if n<=6 else 2,printed,title) for n,printed,title in CHAPTERS}
        offsets={}
        for part,unitnum in ((1,1),(2,7)):
            chapter_name=f"Unit {unitnum}: {starts[unitnum][2]}"
            physical_start=ranges[chapter_name][0][1]
            offsets[part]=physical_start-starts[unitnum][1]
        corpus_path=ROOT/'reports/chem11_chapter_classification_v1/split_manifest.csv'
        with corpus_path.open(encoding='utf-8-sig',newline='') as f: corpus={r['page_id'] for r in csv.DictReader(f)}
        final=[]
        for part,row in allrows:
            unitnum=row['unit']; chapter_print=starts[unitnum][1]
            if starts[unitnum][0]!=part: raise ValueError('Part/unit mismatch')
            unit_rows=[r for p,r in allrows if p==part and r['unit']==unitnum]
            greater=[r['printed_start'] for r in unit_rows if r['printed_start']>row['printed_start']]
            next_unit=[p for n,(prt,p,_) in starts.items() if prt==part and n>unitnum]
            boundary=min(greater+next_unit+[END_PRINTED_PAGE[part]])
            physical_start=row['printed_start']+offsets[part]
            physical_end=boundary-1+offsets[part]
            chapter_name=f"Unit {unitnum}: {starts[unitnum][2]}"
            chpart,chstart,chend=ranges[chapter_name][0]
            physical_start=max(physical_start,chstart); physical_end=min(physical_end,chend)
            relevant=[page_id(part,p) for p in range(physical_start,physical_end+1)
                      if page_id(part,p) not in excluded]
            relevant=[pid for pid in relevant if pid in corpus]
            if not relevant: raise ValueError(f'No eligible relevant pages for {row["section_id"]}')
            final.append({
                'query_id':f"Q{len(final)+1:03d}",'unit':unitnum,
                'section_id':row['section_id'],'heading':row['heading'],
                'query':f"Find pages explaining {row['heading']}.",
                'part':part,'printed_start':row['printed_start'],
                'printed_end_inclusive':boundary-1,
                'physical_start':physical_start,'physical_end_inclusive':physical_end,
                'relevant_page_ids':';'.join(relevant),'relevant_count':len(relevant),
            })
        if len(final)!=72: raise ValueError(f'Expected 72 TOC-section queries, found {len(final)}')
        if OUT.exists(): raise FileExistsError(f'Refusing to overwrite query set: {OUT}')
        with OUT.open('x',encoding='utf-8-sig',newline='') as f:
            fields=list(final[0]);writer=csv.DictWriter(f,fieldnames=fields);writer.writeheader();writer.writerows(final)
        print('queries:',len(final),'| unique relevant pages:',len({p for r in final for p in r['relevant_page_ids'].split(';')}))
        print('part offsets:',offsets,'| excluded gold test IDs:',len(excluded))
        for r in final[:3]+final[-3:]: print(r['query_id'],r['section_id'],r['printed_start'],r['physical_start'],r['relevant_count'],r['heading'])
    finally:
        for doc in docs.values():doc.close()
if __name__=='__main__':main()
