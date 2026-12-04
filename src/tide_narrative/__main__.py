import argparse,json,os
from pathlib import Path
from .pipeline import run,http_complete
from .align import export
p=argparse.ArgumentParser(description='Independent direct narrative material extraction')
p.add_argument('source');p.add_argument('--output',required=True);p.add_argument('--model',required=True)
p.add_argument('--endpoint',required=True);p.add_argument('--key-env',default='NARRATIVE_API_KEY')
p.add_argument('--batch-chars',type=int,default=6000);p.add_argument('--max-calls',type=int,default=3)
a=p.parse_args();key=os.environ.get(a.key_env)
if not key:p.error('API key environment variable missing')
r=run(Path(a.source).read_text(encoding='utf-8-sig'),a.output,a.model,lambda q:http_complete(q,a.endpoint,key),a.batch_chars,a.max_calls)
report=export(Path(a.source).read_text(encoding='utf-8-sig'),a.output,r,a.model,lambda q:http_complete(q,a.endpoint,key),a.max_calls)
print(json.dumps(report,ensure_ascii=False))
