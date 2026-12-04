"""Read-only HTML material preview; never calls a model."""
import json,html

def render(output,source,report):
    rows=json.loads((output/'materials.json').read_text(encoding='utf-8'))['相关记忆（按发生顺序）']
    time=json.loads((output/'source-timeline.json').read_text(encoding='utf-8'))
    esc=lambda x:html.escape(str(x))
    body='<h1>TIDE-Narrative · 原文与材料</h1><p>结构验证通过不代表语义无误。显示顺序不是未知事件的新增先后依据。</p>'
    body+='<h2>运行状态</h2><pre>'+esc(json.dumps(report,ensure_ascii=False,indent=2))+'</pre>'
    body+='<h2>原文</h2><pre>'+esc(source)+'</pre><h2>事件材料</h2>'
    for rec,row in zip(time['records'],rows):
        body+='<section><h3>'+esc(rec['event_id'])+' · '+esc(rec['time'])+'</h3><p>此刻想起的旧经历：'+esc(rec.get('recalls',[]))+'</p><pre>'+esc(json.dumps(row,ensure_ascii=False,indent=2))+'</pre></section>'
    body+='<h2>时间关系</h2><pre>'+esc(json.dumps({k:time[k] for k in ('before','overlap','unresolved','batch_unresolved','batch_coverage')},ensure_ascii=False,indent=2))+'</pre>'
    (output/'preview.html').write_text('<!doctype html><html lang="zh-CN"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><style>body{max-width:1100px;margin:32px auto;padding:20px;background:#f5f3ed;color:#24312d;font:16px/1.8 sans-serif}pre{white-space:pre-wrap;background:#e8eee8;padding:18px}section{border-top:1px solid #b7cbbb}</style>'+body+'</html>',encoding='utf-8')
