import io,json,unittest
from unittest.mock import patch
from tide_narrative.local_embeddings import LocalHttpEncoder


class LocalEncoderTest(unittest.TestCase):
    def test_local_only(self):
        with self.assertRaises(ValueError):LocalHttpEncoder('https://example.com/v1/embeddings')

    def test_response_order_and_batch(self):
        adapter=LocalHttpEncoder('http://127.0.0.1:1/v1/embeddings',batch_size=2)
        def response(req,timeout):
            batch=json.loads(req.data)['input']
            return io.BytesIO(json.dumps({'data':[{'index':i,'embedding':[float(t)]} for i,t in reversed(list(enumerate(batch)))]}).encode())
        with patch('tide_narrative.local_embeddings.urlopen',side_effect=response):
            self.assertEqual(adapter.encode(['1','2','3']),[[1.],[2.],[3.]])
        self.assertEqual(adapter.requests,2)

    def test_bad_response_is_not_retried(self):
        adapter=LocalHttpEncoder('http://localhost:1/v1/embeddings')
        with patch('tide_narrative.local_embeddings.urlopen',return_value=io.BytesIO(b'{"data":[]}')) as call:
            with self.assertRaises(ValueError):adapter.encode(['x'])
        self.assertEqual(call.call_count,1)
