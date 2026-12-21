"""Build fictional PDFs and unlabelled request files. Run only as a fixture tool."""
import json
from pathlib import Path
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import simpleSplit
from reportlab.lib.colors import HexColor

ROOT = Path(__file__).resolve().parents[1]

def generate(root=ROOT):
    cases = json.loads((root/'evaluation/cases.json').read_text(encoding='utf-8'))
    for case in cases:
        folder = root/'examples'/case['id']
        folder.mkdir(parents=True, exist_ok=True)
        lines = [r['text'] for r in case['requests']]
        (folder/'requests.txt').write_text('\n'.join(lines)+'\n', encoding='utf-8')
        for side in ('v1','v2'):
            pdf = Canvas(str(folder/(side+'.pdf')), pagesize=(520,660), invariant=1)
            pdf.setTitle(case['client']+' | '+case['title']+' | '+side)
            def label(y,text,size=12,bold=False,color='#15354A'):
                pdf.setFillColor(HexColor(color))
                pdf.setFont('Helvetica-Bold' if bold else 'Helvetica', size)
                pdf.drawString(34,660-y,text)
            for page in (1,2):
                label(42,'FICTIONAL AGREEMENT     /     '+side.upper(),10,True,'#006D65')
                label(92,case['title'],25,True)
                label(116,case['client']+' Studio and Linden Systems')
                pdf.setStrokeColor(HexColor('#ABCDCA'))
                pdf.line(34,520,486,520)
                y=180
                for i,(_,heading,body) in enumerate(case[side],1):
                    if (1 if i<=2 else 2)!=page:
                        continue
                    label(y,f'{i}. {heading}',15,True)
                    y+=24
                    for line in simpleSplit(body,'Helvetica',12,445):
                        label(y,line)
                        y+=17
                    y+=42
                assert y<603
                pdf.line(34,61,486,61)
                label(625,f'Synthetic example   /   No legal effect                                  Page {page} of 2',10)
                pdf.showPage()
            pdf.save()

if __name__ == '__main__':
    generate()
