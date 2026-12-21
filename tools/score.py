"""Score exported A.json through E.json. Only the evaluator may read the labels."""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
def norm(txt):
    return ' '.join(txt.split())

def indexed(rows,key):
    result = {row[key]: row for row in rows}
    if len(rows)!=len(result):
        raise ValueError(f'Duplicate {key}')
    return result

def score(folder):
    cases=json.loads((ROOT/'evaluation/cases.json').read_text(encoding='utf-8'))
    counts = {k:[0,0] for k in ['changes','requests','unexpected_exact','evidence_found','evidence_correct']}
    def add(name,correct,total):
        counts[name][0]+=int(correct)
        counts[name][1]+=int(total)
    failures=[]
    for case in cases:
        k=case['id']
        path=folder/(k+'.json')
        if not path.is_file():
            failures.append(f'{k} missing report')
        report=json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}
        findings=indexed(report.get('findings',[]),'topic')
        requests=indexed(report.get('requests',[]),'id')
        if set(findings)!=set(case['changes']):
            failures.append(f'{k} wrong set of topics')
        if set(requests)!=set(range(1,len(case['requests'])+1)):
            failures.append(f'{k} wrong set of request IDs')
        for topic,status in case['changes'].items():
            row=findings.get(topic,{})
            good=row.get('status')==status
            add('changes',good,1)
            if not good:
                failures.append(f'{k} {topic} expected {status}')
        for i,item in enumerate(case['requests'],1):
            row=requests.get(i,{})
            good=row.get('topic')==item['topic'] and row.get('outcome')==item['outcome']
            add('requests',good,1)
            if not good:
                failures.append(f"{k} request {i} expected {item['topic']} {item['outcome']}")
        actual=report.get('unexpected_topics')
        match=isinstance(actual,list) and sorted(actual)==sorted(case['unexpected'])
        add('unexpected_exact',match,1)
        if not match:
            failures.append(f"{k} expected unexpected topics {case['unexpected']}")
        gold={(topic,side,1 if i<=2 else 2,str(i),norm(body))
              for side in ['v1','v2'] for i,(topic,_,body) in enumerate(case[side],1)}
        cited=[(topic,side,e['page'],str(e['section']),norm(e['quote']))
               for topic,row in findings.items() for side in ['v1','v2'] for e in row.get(side,[])]
        hits=len(gold.intersection(cited))
        add('evidence_found',hits,len(gold))
        add('evidence_correct',hits,len(cited))
        if hits!=len(gold) or hits!=len(cited):
            failures.append(f'{k} evidence matched {hits} of {len(gold)} expected and {len(cited)} returned')
    return {'matched_over_total':counts,'failures':failures}

if __name__=='__main__':
    if len(sys.argv)!=2:
        raise SystemExit('Usage: python tools/score.py reports')
    result=score(Path(sys.argv[1]))
    print(json.dumps(result,indent=2))
    raise SystemExit(1 if result['failures'] else 0)
