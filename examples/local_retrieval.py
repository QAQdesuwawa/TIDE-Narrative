"""Offline wiring demo: lexical scores, not a dense retrieval evaluation."""
import json
from tide_narrative.field_semantic_index import FieldSemanticIndex
from tide_narrative.graph_retrieval_trial import lexical_scores
from tide_narrative.retrieval import SemanticResult

class LocalLexical:
    def search(self, query, documents):
        return SemanticResult(lexical_scores(query, documents))

records=[dict(id='example',source={'example':'synthetic'},content='店员为顾客更换损坏的杯子。',
              fields=[dict(kind='交互',text='顾客请求换货，店员同意补发',path='interaction')])]
result=FieldSemanticIndex(records).search('顾客请求换货',LocalLexical())
print(json.dumps({'authority':result['authority'],'hits':result['hits']},ensure_ascii=False,indent=2))
