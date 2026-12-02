"""Check actual PDF image-caption adjacency; it does not replace visual review."""
import argparse, json, re
from collections import Counter
from pathlib import Path

def page_findings(blocks,page_number,width,height,locators_out=None,figure_ids=None):
    # Figure identities are defined by the artifact contract, not an F-only convention.
    identity_pattern = "(?:"+"|".join(re.escape(x) for x in sorted(figure_ids,key=len,reverse=True))+")" if figure_ids else r"[^\s：:]+"
    images=[b['bbox'] for b in blocks if b['type']==1]
    errors=[];captions=[];locators=[]
    for block in blocks:
        if block['type']!=0:continue
        for line in block['lines']:
            text=''.join(span['text'] for span in line['spans'])
            box=line['bbox'];x0,y0,x1,y1=box
            if x0 < -1 or y0 < -1 or x1 > width+1 or y1 > height+1:
                errors.append(dict(code='text_outside_page',page=page_number,text=text,bbox=box))
            # Locator explanations are part of the image group and must not orphan.
            locator=re.match(r'^\s*图\s*('+identity_pattern+r')\s*定位[：:]',text)
            if locator:
                locators.append(dict(figureId=locator.group(1),page=page_number,text=text,bbox=box))
                continue
            if not re.match(r'^\s*图\s*'+identity_pattern+r'\s',text):continue
            ids=re.findall(r'图\s*('+identity_pattern+r')\s',text)
            for identity in ids:captions.append(dict(figureId=identity,page=page_number,text=text,bbox=box))
            if not any(-1 <= y0-image[3] < 35 and min(x1,image[2])>max(x0,image[0]) for image in images):
                errors.append(dict(code='caption_without_adjacent_image_on_same_page',page=page_number,text=text,bbox=box))
    for locator in locators:
        if not any(c["figureId"]==locator["figureId"] and c["bbox"][1]<=locator["bbox"][1] and min(c["bbox"][2],locator["bbox"][2])>max(c["bbox"][0],locator["bbox"][0]) for c in captions):
            errors.append(dict(code="locator_without_own_caption_on_same_page",**locator))
    if locators_out is not None:locators_out.extend(locators)
    return errors,captions

def audit(pdf_path,ledger_path=None,docx_path=None):
    errors=[];captions=[];locators=[];locator_coverage_bound=False
    figure_ids=None
    if ledger_path:
        manifest=json.loads(Path(ledger_path).read_text())
        placements=manifest if isinstance(manifest,list) else manifest.get('placements',manifest.get('images',[]))
        figure_ids={r['figureId'] for r in placements}
    from rendered_table_columns import table_columns
    columns = table_columns(docx_path) if docx_path else None
    try:
        import pdfplumber
        engine = 'pdfplumber' if columns else 'pymupdf'
    except ImportError:
        engine = 'pymupdf'
    if engine == 'pymupdf':
        import fitz
        document=fitz.open(pdf_path)
        def extract_fitz(page):
            all_blocks=page.get_text('dict')['blocks']
            images=[b for b in all_blocks if b['type']==1]
            fragments=[line for b in all_blocks if b['type']==0 and (not columns or columns[1][0] <= (b['bbox'][0]+b['bbox'][2])/2 <= columns[1][1]) for line in b['lines']]
            groups={}
            for line in fragments:
                key=round((line['bbox'][1]+line['bbox'][3])/2,1)
                groups.setdefault(key,[]).append(line)
            text=[]
            for group in groups.values():
                group.sort(key=lambda line:line['bbox'][0])
                box=(min(x['bbox'][0] for x in group),min(x['bbox'][1] for x in group),max(x['bbox'][2] for x in group),max(x['bbox'][3] for x in group))
                spans=[s for line in group for s in line['spans']]
                text.append({'type':0,'lines':[{'bbox':box,'spans':spans}]})
            return images+text,page.rect.width,page.rect.height
        pages=(extract_fitz(page) for page in document)
        count=len(document)
    else:
        import pdfplumber
        document=pdfplumber.open(pdf_path)
        count=len(document.pages)

        def extract(page, page_number):
            blocks=[]
            for im in page.images:
                box=(im['x0'],im['top'],im['x1'],im['bottom'])
                blocks.append(dict(type=1,bbox=box))
                if box[0] < -1 or box[1] < -1 or box[2] > page.width+1 or box[3] > page.height+1:
                    errors.append(dict(code='image_outside_page',page=page_number,bbox=box))
            if columns:
                # Cropping to the middle column prevents text on the same
                # baseline from the requirement column contaminating captions.
                for char in page.chars:
                    if (char['x0'] < -1 or char['top'] < -1 or
                        char['x1'] > page.width+1 or char['bottom'] > page.height+1):
                        errors.append(dict(code='text_outside_page',page=page_number,text=char['text'],
                            bbox=(char['x0'],char['top'],char['x1'],char['bottom'])))
                content=page.crop((columns[1][0],page.bbox[1],columns[1][1],page.bbox[3]))
            else:
                content=page
            for line in content.extract_text_lines():
                blocks.append(dict(type=0,lines=[dict(bbox=(line['x0'],line['top'],line['x1'],line['bottom']),spans=[dict(text=line['text'])])]))
            return blocks,page.width,page.height
        pages=(extract(page,number) for number,page in enumerate(document.pages,1))
    for n,(blocks,width,height) in enumerate(pages,1):
        e,c=page_findings(blocks,n,width,height,locators,figure_ids);errors.extend(e);captions.extend(c)
    document.close()
    if ledger_path:
        data=json.loads(Path(ledger_path).read_text());rows=data if isinstance(data,list) else data.get('placements',data.get('images',[]))
        if not rows:raise ValueError('Image ledger has no placements')
        if isinstance(data,dict) and 'wordAnchors' in data:
            locator_coverage_bound=True
            expected_locators=Counter(x['figureId'] for x in data['wordAnchors'] if x.get('kind')=='map')
            actual_locators=Counter(x['figureId'] for x in locators)
            if expected_locators!=actual_locators:errors.append(dict(code='rendered_locator_count_mismatch',missing=dict(expected_locators-actual_locators),extra=dict(actual_locators-expected_locators)))
        expected=Counter(r['figureId'] for r in rows);actual=Counter(r['figureId'] for r in captions)
        if expected!=actual:errors.append(dict(code='rendered_caption_count_mismatch',missing=dict(expected-actual),extra=dict(actual-expected)))
    return dict(status='passed' if not errors else 'failed',pdf=str(Path(pdf_path).resolve()),pages=count,engine=engine,captionInstances=len(captions),locatorInstances=len(locators),locatorCoverageBound=locator_coverage_bound,errors=errors,captions=captions,notVerified=['图像内容、截图状态及完整页面目视审核','原生 Word/WPS/钉钉排版'])

if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('--pdf',type=Path,required=True);p.add_argument('--docx',type=Path);p.add_argument('--ledger',type=Path);p.add_argument('--output',type=Path,required=True);a=p.parse_args();result=audit(a.pdf,a.ledger,a.docx);a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2));print(json.dumps({k:v for k,v in result.items() if k!='captions'},ensure_ascii=False));raise SystemExit(0 if result['status']=='passed' else 1)
