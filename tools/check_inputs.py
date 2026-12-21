"""Check the generated corpus, independent of any application or prediction."""
from pathlib import Path
import json
import pymupdf

root=Path(__file__).resolve().parents[1]
cases=json.loads((root/'evaluation/cases.json').read_text(encoding='utf-8'))
total=0
for case in cases:
    folder=root/'examples'/case['id']
    lines=(folder/'requests.txt').read_text(encoding='utf-8').splitlines()
    assert lines==[r['text'] for r in case['requests']]
    assert len(case['changes'])==6
    for side in ['v1','v2']:
        with pymupdf.open(folder/(side+'.pdf')) as doc:
            assert len(doc)==2
            for number,(topic,title,body) in enumerate(case[side],1):
                page=doc[0 if number<=2 else 1]
                text=' '.join(page.get_text().split())
                assert topic in case['changes']
                assert f'{number}. {title} {body}' in text,(case['id'],side,number)
                total+=1
print(f'{len(cases)} pairs, {total} source passages, {sum(len(c["requests"]) for c in cases)} requests checked.')
