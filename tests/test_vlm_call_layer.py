import io
import json
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from concurrent.futures import ThreadPoolExecutor

import httpx
from PIL import Image
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import vlm_review as review
import vlm_usage as usage
import auto_evidence as evidence

SECRET='test-auth-value-never-write-5f1c'
BASE='https://private-test.invalid/v1'


def response(text='{"view":"집 안"}',status='completed',tokens=100):
    return {'status':status,'output':[{'type':'message','content':[{'type':'output_text','text':text}]}],
            'usage':{'input_tokens':tokens,'output_tokens':20,'input_tokens_details':{'cached_tokens':0}},
            'incomplete_details':{'reason':'max_output_tokens'} if status=='incomplete' else None}


class Calls(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.root=Path(self.temp.name)
        self.patch=patch.object(usage,'usage_ledger',return_value=self.root/'usage.jsonl');self.patch.start();self.addCleanup(self.patch.stop)
        self.config=review.Configuration('openai','gpt-6.1-terra',BASE,{'Authorization':'Bearer '+SECRET},(SECRET,))
        self.evidence=[{'sent_sha256':'a'*64,'path':'frame.jpg'}]
        self.payloads=[]

    def call(self,handler,cache=None,config=None,sleep=None):
        def wrapped(req):
            self.payloads.append(req)
            return handler(req)
        with httpx.Client(transport=httpx.MockTransport(wrapped)) as client:
            return review.review(config or self.config,'Read visible scene.',self.evidence,['data:image/jpeg;base64,AA=='],100,'review-jpeg',cache,client,sleep or (lambda _:None))

    def test_timeout_retries_then_succeeds_without_saving_secrets(self):
        waits=[]
        def handler(req):
            if len(self.payloads)==1:raise httpx.ConnectTimeout(SECRET,request=req)
            return httpx.Response(200,json=response('Echo '+SECRET+' '+BASE))
        r=self.call(handler,self.root/'cache',sleep=waits.append)
        self.assertEqual((r['status'],r['attempts']),('complete',2));self.assertEqual(waits,[2])
        self.assertNotIn(SECRET,json.dumps(r));self.assertNotIn(BASE,json.dumps(r))
        for p in self.root.rglob('*'):
            if p.is_file():self.assertNotIn(SECRET,p.read_text());self.assertNotIn(BASE,p.read_text())
        sent=json.loads(self.payloads[-1].content)
        self.assertEqual(sent['max_output_tokens'],100);self.assertEqual(sent['reasoning'],{'effort':'none'})
        self.assertFalse(sent['store']);self.assertNotIn('chat_template_kwargs',sent);self.assertNotIn('temperature',sent)
        self.assertEqual(sent['instructions'],review.SYSTEM);self.assertEqual(self.payloads[-1].url.path,'/v1/responses')

    def test_retry_limits_and_retry_after(self):
        for statuses,expected_waits,attempts in [([503]*3,[2,8],3),([429]*4,[.01]*3,4),([401],[],1),([400],[],1)]:
            self.payloads=[];waits=[];codes=iter(statuses)
            r=self.call(lambda req:httpx.Response(next(codes),text=SECRET,headers={'Retry-After':'.01'}),sleep=waits.append)
            self.assertEqual(r['status'],'failed');self.assertEqual(r['attempts'],attempts);self.assertEqual(waits,expected_waits)
            self.assertNotIn(SECRET,json.dumps(r))

    def test_malformed_api_shape_and_model_text_are_not_retried(self):
        self.assertEqual(self.call(lambda req:httpx.Response(200,text='not JSON'))['attempts'],1)
        r=self.call(lambda req:httpx.Response(200,json=response('not task JSON')))
        self.assertEqual(r['response'],'not task JSON');self.assertEqual(r['attempts'],1)

    def test_cache_reuses_response_and_does_not_double_charge(self):
        cache=self.root/'cache';first=self.call(lambda req:httpx.Response(200,json=response()),cache)
        second=self.call(lambda req:self.fail('Cache must not make a request'),cache)
        self.assertEqual(second['cache'],'hit');self.assertEqual(second['attempts'],0)
        self.assertEqual(second['response'],first['response']);self.assertEqual(second['original_call_at'],first['started_at'])
        s=usage.summary();self.assertEqual((s['calls'],s['cache_hits'],s['network_calls']),(2,1,1))
        self.assertEqual(s['input_tokens'],100);self.assertAlmostEqual(s['estimated_openai_usd'],.0002)
        self.assertEqual(second['usage'],first['usage'])

    def test_failed_and_incomplete_responses_never_cached(self):
        cache=self.root/'cache'
        self.call(lambda req:httpx.Response(500),cache)
        self.assertEqual(list(cache.glob('*.json')),[])
        self.call(lambda req:httpx.Response(200,json=response(status='incomplete')),cache)
        self.assertEqual(list(cache.glob('*.json')),[])

    def test_budget_blocks_openai_before_sending(self):
        self.config.budget=0
        r=self.call(lambda req:self.fail('Budget must reject before sending'))
        self.assertEqual(r['attempts'],0);self.assertIn('budget',r['error'])

    def test_other_provider_never_sends(self):
        other=review.Configuration('other','old-model','https://old.invalid',{},(SECRET,))
        r=self.call(lambda req:self.fail('Unsupported provider must not send'),config=other)
        self.assertEqual(r['status'],'failed');self.assertEqual(r['attempts'],0);self.assertIn('Unsupported VLM provider',r['error'])

    def test_key_fields_are_ordered_and_do_not_take_endpoint_or_auth(self):
        key=review.cache_key('openai','model','prompt',['a','b'],100,'native-png')
        self.assertNotEqual(key,review.cache_key('openai','model','prompt',['b','a'],100,'native-png'))
        for args in [('other','model','prompt',['a','b'],100,'native-png'),('openai','other','prompt',['a','b'],100,'native-png'),('openai','model','other',['a','b'],100,'native-png'),('openai','model','prompt',['a','b'],101,'native-png'),('openai','model','prompt',['a','b'],100,'review-jpeg')]:
            self.assertNotEqual(key,review.cache_key(*args))

    def test_spent_budget_blocks_new_request_but_allows_cache(self):
        cache=self.root/'cache'
        self.call(lambda req:httpx.Response(200,json=response()),cache)
        self.config.budget=.0001
        hit=self.call(lambda req:self.fail('Cache must not send'),cache)
        self.assertEqual(hit['cache'],'hit')
        blocked=self.call(lambda req:self.fail('Spent budget must block'))
        self.assertEqual(blocked['attempts'],0);self.assertIn('budget',blocked['error'])
        self.assertEqual(usage.summary()['network_calls'],1)

    def test_explicit_config_requires_openai_provider(self):
        path=self.root/'model.env'
        # A legacy OCR_* configuration (no VLM_PROVIDER) and any other provider value are refused.
        for text in ['OCR_BASE_URL=https://old.invalid\nOCR_MODEL=old-model\nOCR_CF_ACCESS_CLIENT_ID=test-client\nOCR_CF_ACCESS_CLIENT_SECRET='+SECRET+'\n',
                     'VLM_PROVIDER=qwen\nVLM_BASE_URL='+BASE+'\nVLM_API_KEY='+SECRET+'\n','VLM_BASE_URL='+BASE+'\nVLM_API_KEY='+SECRET+'\n']:
            path.write_text(text)
            reason = 'Missing OPENAI_API_KEY' if text.startswith('OCR_') else 'Unsupported VLM provider'
            with patch.dict('os.environ', {'OPENAI_API_KEY': ''}), self.assertRaisesRegex(review.SafeError,reason) as caught:review.load_config(path)
            self.assertNotIn(SECRET,str(caught.exception))
        path.write_text('VLM_PROVIDER=openai\nVLM_BASE_URL='+BASE+'\nVLM_API_KEY='+SECRET+'\n')
        config=review.load_config(path);self.assertEqual(config.provider,'openai');self.assertEqual(config.model,'');self.assertEqual(config.budget,180)
        self.assertNotIn(SECRET,repr(config))

    def test_http_error_retains_legacy_safe_diagnostics(self):
        r=self.call(lambda req:httpx.Response(403,text='cloudflare access '+SECRET,headers={'Content-Type':'text/html'}))
        self.assertEqual(r['http_status'],403);self.assertEqual(r['response_type'],'text/html')
        self.assertEqual(r['response_category'],'cloudflare_access');self.assertNotIn(SECRET,json.dumps(r))

    def test_retry_after_date_and_fallback(self):
        from datetime import datetime,timezone,timedelta
        from email.utils import format_datetime
        delay=review.retry_after(format_datetime(datetime.now(timezone.utc)+timedelta(seconds=10)))
        self.assertTrue(8<=delay<=10);self.assertIsNone(review.retry_after('bad'))
        waits=[]
        r=self.call(lambda req:httpx.Response(429),sleep=waits.append)
        self.assertEqual(waits,[2,8,32]);self.assertEqual(r['attempts'],4)

    def test_concurrent_cache_key_has_only_one_network_call(self):
        count=0;lock=threading.Lock()
        def handler(req):
            nonlocal count
            with lock:count+=1
            time.sleep(.03);return httpx.Response(200,json=response())
        with ThreadPoolExecutor(max_workers=4) as ex:
            rows=list(ex.map(lambda _:self.call(handler,self.root/'cache'),range(4)))
        self.assertEqual(count,1);self.assertEqual(sum(r['cache']=='hit' for r in rows),3)
        self.assertEqual(usage.summary()['calls'],4)
        self.assertTrue(all(r['status']=='complete' for r in rows))

    def test_model_discovery_single_and_ambiguous(self):
        with httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(200,json={'data':[{'id':'gpt-6.1-terra'},{'id':'other'}]}))) as client:
            c=review.Configuration('openai','',BASE,{},(SECRET,));review.resolve_model(client,c,[]);self.assertEqual(c.model,'gpt-6.1-terra')
        with httpx.Client(transport=httpx.MockTransport(lambda req:httpx.Response(200,json={'data':[{'id':'terra-a'},{'id':'terra-b'}]}))) as client:
            with self.assertRaisesRegex(review.SafeError,'exactly one'):review.resolve_model(client,review.Configuration('openai','',BASE,{},(SECRET,)),[])

    def test_same_image_encoder_for_both_providers(self):
        f=io.BytesIO();Image.new('RGB',(2000,1000)).save(f,format='PNG')
        a,mime,size=review.encode_image(f.getvalue());self.assertEqual(size,[1600,800]);self.assertEqual(mime,'image/jpeg')
        self.assertEqual(a,review.encode_image(f.getvalue())[0])

    def test_cache_flag_inheritance_is_explicit(self):
        with patch.dict('os.environ',{},clear=True):
            review.configure_cache(None);self.assertNotIn('ROOMTOUR_VLM_CACHE',review.os.environ)
            review.configure_cache(self.root/'new');self.assertEqual(review.os.environ['ROOMTOUR_VLM_CACHE'],str(self.root/'new'))


class Parallel(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.items=[{'id':str(i),'video':'video1','seconds':i*4,'image':self.root/f'{i}.jpg'} for i in range(24)]

    def execute(self,n,failed=()):
        out=self.root/f'n{n}-{len(failed)}';out.mkdir();active=peak=0;lock=threading.Lock()
        def fake(batch,start,*args):
            nonlocal active,peak
            with lock:active+=1;peak=max(peak,active)
            time.sleep(.005*(7-start//4))
            with lock:active-=1
            return (None,'failed',0) if start in failed else ([{'index':i,'room_type':v['id']} for i,v in enumerate(batch)],None,0)
        with patch.object(evidence,'ROOT',self.root),patch.object(evidence,'review_batch',side_effect=fake),patch.object(review,'load_config',return_value=type('Config',(),{'provider':'openai'})()):
            rows=evidence.review_batches(self.items,out,'unused','prompt',parallel=n)
        return [{k:v for k,v in r.items() if k not in ('model_record','batch_wall_seconds')} for r in rows],json.loads((out/'progress.json').read_text()),peak

    def test_parallel_keeps_input_order_and_content(self):
        a,_,_=self.execute(1);b,_,peak=self.execute(4)
        self.assertEqual(a,b);self.assertEqual(peak,4)
        self.assertEqual([r['id'] for r in b],[str(i) for i in range(24)])

    def test_failure_total_does_not_reset_after_success(self):
        a,stats,_=self.execute(4,(4,))
        self.assertEqual(stats['failed_total'],1);self.assertEqual(stats['consecutive_failures'],0)
        self.assertEqual(len(stats['failed_samples']),4);self.assertEqual(stats['failed_samples'][0]['seconds'],16)

    def test_three_failure_boundary_independent_of_parallelism(self):
        a,sa,_=self.execute(1,(0,4,8));b,sb,_=self.execute(4,(0,4,8))
        self.assertEqual(a,b);self.assertEqual(sa['failed_total'],sb['failed_total']);self.assertEqual(sa['skipped_total'],3)



class Pricing(unittest.TestCase):
    def test_cached_and_long_context_prices(self):
        self.assertAlmostEqual(usage.estimate('openai','gpt-6.1-terra',{'input_tokens':1000,'output_tokens':100,'input_tokens_details':{'cached_tokens':500}}),.001025)
        self.assertAlmostEqual(usage.estimate('openai','gpt-6.1-terra',{'input_tokens':300000,'output_tokens':1000}),.6075)
        with self.assertRaisesRegex(ValueError,'Unsupported VLM provider'):usage.check_budget('other','gpt-6.1-terra',180)
        self.assertIsNone(usage.estimate('openai','gpt-6.1-terra',None))
        with self.assertRaises(ValueError):usage.rates('unpriced')


class TemporalFailureAccounting(unittest.TestCase):
    def run_sequence(self,failures):
        import numpy as np
        from types import SimpleNamespace
        import auto_video_sequence as seq
        import exterior_panorama
        with tempfile.TemporaryDirectory() as name:
            root=Path(name);rules=root/'rules.json';topology=root/'topology.json'
            rules.write_text(json.dumps({'video':{'sample_seconds':4,'visual_cut_threshold':.35}}))
            topology.write_text('{}');(root/'video.mp4').write_bytes(b'fixture')
            args=SimpleNamespace(rules=rules,topology=topology,model_config='unused')
            contexts=[];calls=[]
            class Reader:
                duration=240
                def __init__(self,*a):pass
                def scan(self,*a):
                    for i in range(60):yield i,i*4,np.zeros((24,24,3),dtype=np.uint8)
                def close(self):pass
            def fake(cmd,**kwargs):
                prompt=Path(cmd[cmd.index('--prompt-file')+1]).read_text()
                context=prompt.split('Previous proposal context (may be wrong, use only if new pixels support it): ')[1].split('\nFrames: ')[0]
                contexts.append(json.loads(context));frames=json.loads(prompt.split('\nFrames: ')[1])
                dest=Path(cmd[cmd.index('--output')+1]);dest.mkdir();number=len(calls);calls.append(dest)
                data={'status':'failed'} if number in failures else {'status':'complete','response':json.dumps([{'index':v['index'],'room_type':'living','room_id':'living1','visible_cues':'fixture'} for v in frames])}
                (dest/'review.json').write_text(json.dumps(data))
            with patch.object(seq,'ROOT',root),patch.object(exterior_panorama,'VideoReader',Reader),patch.object(seq,'annotate_plan'),patch.object(seq,'sheet'),patch.object(seq.subprocess,'run',side_effect=fake):
                result=seq.classify(args,{'plan':'unused.png','videos':[{'id':'video1','path':'video.mp4'}]}, {'labels':[],'adjacency':{'edges':[]}}, root/'result')
            progress=json.loads((root/'result/progress.json').read_text())
            return result,progress,len(calls),contexts

    def test_temporal_history_stays_sequential_and_failure_is_cumulative(self):
        result,progress,calls,contexts=self.run_sequence({0})
        self.assertEqual(calls,6);self.assertEqual(result['failed_total'],1)
        self.assertEqual(progress['consecutive_failures'],0);self.assertEqual(result['failed_sample_count'],10)
        self.assertEqual(result['skipped_total'],0)
        self.assertEqual(contexts[0],[]);self.assertEqual([r['seconds'] for r in contexts[1]],[24,28,32,36])
        self.assertTrue(all(len(c)<=4 for c in contexts))

    def test_temporal_skips_are_distinct_from_attempted_failures(self):
        result,progress,calls,contexts=self.run_sequence({0,1,2})
        self.assertEqual(calls,3);self.assertEqual(result['failed_total'],3);self.assertEqual(result['skipped_total'],3)
        self.assertEqual(result['failed_sample_count'],60);self.assertEqual(len(result['samples']),60)


if __name__=='__main__':unittest.main()
