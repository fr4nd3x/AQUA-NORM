import sys, time
from pathlib import Path
sys.path.insert(0,'.')
from app.services.ai.pipeline import analyze_document
from app.services.ai.matching import static_catalog
cat=static_catalog(); f=list(Path('../storage/uploads').glob('*RUNTUPUQUIO*.pdf'))[0]
t=time.time(); b=analyze_document(f,f.name,cat); print('time',round(time.time()-t,2),'items',len(b.items))
print({k:v for k,v in b.stats.items() if k in ('recognized','unrecognized','needs_review','duplicates_removed','conflicts','environmental_samples','control_samples')})
bad=[i for i in b.items if i['page']==9]
print('page 9 items', len(bad))
for i in bad: print('  ',i['raw_parameter'],'|',i['value_text'],'|',i['unit'])
