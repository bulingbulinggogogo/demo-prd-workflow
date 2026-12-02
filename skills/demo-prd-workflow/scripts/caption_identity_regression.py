from rendered_caption_audit import page_findings
def text(s,y):return {'type':0,'lines':[{'bbox':[100,y,500,y+10],'spans':[{'text':s}]}]}
image={'type':1,'bbox':[100,40,500,200]}
checks=0
for fid in ['F01','H01','AI01','invoice-preview','概览 A']:
 e,c=page_findings([image,text('图 '+fid+' 测试画面',210),text('图 '+fid+' 定位：功能区域',225)],1,800,1000,figure_ids={fid})
 assert not e and [r['figureId'] for r in c]==[fid],(fid,e,c);checks+=1
 e,c=page_findings([text('图 '+fid+' 定位：功能区域',20)],2,800,1000,figure_ids={fid})
 assert any(x['code']=='locator_without_own_caption_on_same_page' for x in e);checks+=1
 e,c=page_findings([text('图 '+fid+' 测试画面',210)],1,800,1000,figure_ids={fid})
 assert any(x['code']=='caption_without_adjacent_image_on_same_page' for x in e);checks+=1
print({'status':'passed','assertions':checks,'scenarios':['字母数字导航图号','带连字符的业务图号','含空格图号','跨页定位负例','无图图注负例']})
