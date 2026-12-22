"""Independent contract tests for the shipping tools. No network calls or actual reviewer decisions."""
import base64,io,json,subprocess,tempfile,unittest,zipfile
from unittest.mock import patch
from copy import deepcopy
from pathlib import Path
from xml.etree import ElementTree
from PIL import Image
from artroom import seeds,quality,finishing,actors,brief,production,panel,report,drawing
from toolkit import service,board,transport,spineio
from toolkit.library import Library,validated
from studio import models,rig
from studio.pack import dumps
from studio.rig import InputError


class Delivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p=seeds.actor()
        cls.b=seeds.canvas('post')
        cls.focus=seeds.canvas('focus',published=True)
        cls.testActor=json.loads((rig.ROOT/'samples/Adu/Adu.mw.json').read_text(encoding='utf8'))

    def setUp(self):
        tmp=tempfile.TemporaryDirectory(prefix="mw-local-verification-")
        self.addCleanup(tmp.cleanup)
        self.lib=Library(tmp.name)

    def call(self,tool,**args):return service.execute(self.lib,tool,args)

    def test_model_login_gate(self):
        for code,s in [(0,'Logged in using API key'),(0,'Not logged in'),(1,'Logged in using ChatGPT')]:
            with patch("studio.models.subprocess.run",return_value=subprocess.CompletedProcess([],code,b'',s.encode())):
                with self.assertRaises(InputError):models.require_subscription(['codex'],{},'.')
        with patch("studio.models.subprocess.run",return_value=subprocess.CompletedProcess([],0,b'',b'Logged in using ChatGPT\n')):
            models.require_subscription(['codex'],{},'.')

    def test_unrelated_project_no_mascot(self):
        for product in [service.preset("board","plum"),service.preset("character","milo"),service.preset('map','jade')]:
            d=actors.neutral(product)
            self.assertNotIn('渡口邮局',dumps(d))
            self.assertNotIn('阿渡',dumps(d))
            self.assertNotIn('海鹭',dumps(d))
            self.assertTrue(d['title'])
        start=self.call('mw_kickoff',title='光年',subject='夜班工程师',product='game')
        item=self.lib.read(start['id'])
        self.assertTrue(item['placeholder'])
        self.assertFalse(item['brief']['audience'])
        job=self.call('mw_task_plan',role='character',scope='actor',id=start['id'],base=1,prompt='侧身换灯泡')
        self.assertIn("夜班工程师",str(job))
        self.assertNotIn('雨燕',str(job))

    def test_recorded_repair_and_guard(self):
        for sample,who in [(self.p,'character'),(self.b,'illustrator')]:
            out=finishing.recorded(sample)
            result=out['doc']
            self.assertTrue(out['info']['recorded'])
            self.assertEqual(out['info']['proof']['counts'],[5,7])
            left,right=sample['drawing']['layers'],result['drawing']['layers']
            self.assertEqual([a['id'] for a,b in zip(left,right) if a!=b],["letter"])
            if who=='character':
                self.assertEqual(sample['clips'],result['clips'])
                self.assertEqual(sample['bones'],result['bones'])
                self.assertEqual([a['id'] for a,b in zip(sample['parts'],result['parts']) if a!=b],['letter'])
                self.assertTrue(finishing.linked(result))
        with self.assertRaises(InputError):finishing.apply_marks(self.p,'letter',dict(marks=[dict(fill='ink',stroke='none',width=0,path="M 9 10 L 445 60 L 80 400 Z")]))
        job=dict(role='character',scope='repair',layerId='letter',doc=self.p,direction=self.p['brief'],prompt='保留折线')
        data=production.plan_task(job)
        self.assertNotIn('farWing',dumps(data));self.assertNotIn('base64',dumps(data))
        self.assertEqual(len(data['instructions']['repair']['marks']),5)
        for change in [dict(layerId='nothing'),dict(role='animator'),dict(doc=self.b),dict(direction=dict(self.p['brief'],locks=['art']))]:
            with patch('studio.models.infer') as model:
                with self.assertRaises(InputError):production.run_task(dict(job,**change))
                model.assert_not_called()

    def test_bound_member(self):
        d=dict(self.p['brief'],active='keeper')
        work=production.project_settings(self.p,d)
        self.assertEqual(self.p["parts"],work["parts"])
        self.assertIn("wrong-cast",[r["code"] for r in quality.audit(work,False)["rows"]])
        with patch('studio.models.infer') as model:
            with self.assertRaises(InputError):production.run_task(dict(role='animator',scope='keys',direction=d,doc=work,prompt='探头'))
            model.assert_not_called()
        reset=production.project_settings(work,self.p['brief'])
        self.assertNotIn('boundMember',reset)

    def test_lock_enforced_before_model_call(self):
        source=deepcopy(self.b);source['brief']['locks']=['words','art','palette']
        meta=self.lib.save(source)
        for changes in (dict(title1='other'),dict(iconLayers=['body'])):
            with self.assertRaises(InputError):self.call('mw_board_patch',id=meta['id'],base=1,changes=changes)
        with patch("toolkit.service.infer") as call:
            with self.assertRaises(InputError):
                service.execute(self.lib,'mw_board_art',dict(id=meta['id'],base=1,prompt='改海报'),True)
            call.assert_not_called()
        with patch("studio.models.infer") as model:
            with self.assertRaises(InputError):production.run_task(dict(role='interface',scope='headline',doc=source,direction=self.b['brief'],prompt='新文案'))
            model.assert_not_called()
        self.assertEqual(self.lib.revision(meta["id"]),1)

    def test_actual_pose_as_new_work(self):
        person=self.lib.save(self.p)
        target=self.lib.save(self.focus)
        self.assertEqual(self.call("mw_actor_library",project="渡口邮局",member='lead')['assets'][0]['id'],person['id'])
        self.assertFalse(self.call('mw_actor_library',member="keeper")['assets'])
        copy=self.call('mw_actor_pose',id=target['id'],base=1,actor=person['id'],actorRevision=1,position=.43)
        q=self.lib.read(copy['id'])
        self.assertEqual(q['sourcePose'],dict(id=person['id'],revision=1,clip='alive',position=.43))
        im,_,_=actors.frame(self.lib,person['id'],position=.43)
        self.assertEqual(q['image'],rig.b64(im))
        for field in ('composition','brand','title1','action','button','brief','minutes'):
            self.assertEqual(q[field],self.focus[field])
        self.assertNotIn('drawing',q);self.assertNotIn('iconLayers',q)
        self.assertEqual(self.lib.read(person['id']),self.p)
        self.assertEqual(self.lib.read(target['id']),self.focus)
        w=service.attach(q,Image.new("RGBA",(128,128),"#d2a455"))
        self.assertNotIn('sourcePose',w)
        self.assertNotIn('origin',w)

    def test_light_and_dark(self):
        p=validated(self.testActor)
        night,stats=finishing.adapt(p,'dark')
        self.assertEqual(p['clips'],night['clips']);self.assertEqual(p['bones'],night['bones'])
        self.assertLess(stats['after'],stats['before'])
        self.assertNotIn('proofGround',p)
        self.assertEqual(night['proofGround'],'dark')
        self.assertEqual(p['brief']['colors'][2:],night['brief']['colors'][2:])
        self.assertTrue(finishing.linked(night))
        with self.assertRaises(InputError):finishing.adapt(dict(p,brief=dict(p['brief'],locks=['art'])),'dark')

    def test_clean_and_review_exports_all_kinds(self):
        for original in [self.focus,self.p,seeds.town(),spineio.import_zip((rig.ROOT/'examples/Puffstar.zip').read_bytes(),quality=16)]:
            p=deepcopy(original)
            p['brief']=p.get('brief') or actors.neutral(p)
            p['brief']['constraints']='not-for-delivery-258'
            p=quality.sign(validated(p),'revise',[],'test-only-035',quality.render_hash(validated(p)))
            packet=zipfile.ZipFile(io.BytesIO(report.clean_package(p)))
            self.assertFalse(packet.testzip())
            data=b' '.join(packet.read(k) for k in packet.namelist())
            for private in (b'not-for-delivery-258',b'test-only-035',b'worklog',b'projectDirection',b'sourcePose'):
                self.assertNotIn(private,data)
            self.assertEqual(json.loads(packet.read('delivery.json'))['review'],'revise')
            self.assertFalse(any(key.endswith(('.mw.json','.mws.json','.mwboard.json','.mwmap.json')) for key in packet.namelist()))

    def test_external_signature_cannot_approve(self):
        sample=deepcopy(self.b)
        sample['signoff']=dict(state='approved',checked=[],note='external',at='2026-01-01',hash=quality.render_hash(sample))
        self.assertEqual(quality.signature_state(sample),'draft')
        with self.assertRaises(InputError):validated(sample)
        sample['signoff']['checked']=list(quality.HUMAN)
        external=service.from_file('x.json',dumps(sample).encode())
        self.assertEqual(quality.signature_state(external),'draft')
        self.assertFalse(any(n in service.TOOLS for n in ("mw_sign","mw_approve","mw_signoff")))

    def test_clip_selection_and_handoff(self):
        p=validated(self.testActor)
        a=quality.audit(p,True,'look');b=quality.audit(p,True,'alive')
        self.assertEqual(a["stats"]["selectedClip"],"look")
        self.assertNotEqual(a['previews']['poses'][2],b['previews']['poses'][2])
        z=zipfile.ZipFile(io.BytesIO(report.packet(p,'look')))
        self.assertEqual(json.loads(z.read('review.json'))['stats']['selectedClip'],'look')
        self.assertIn('look',z.read('审稿记录.txt').decode())
        with self.assertRaises(InputError):quality.audit(p,False,'missing')

    def test_poll_escaped_and_identical_inputs(self):
        candidate=production.candidate(self.b,'cover')
        value=panel.pair(self.b,candidate,"</script><img>如何看待留白？").decode('utf8')
        self.assertNotIn('</script><img>',value)
        self.assertIn('default-src',value)
        self.assertNotIn(self.p['brief']['constraints']+'喜欢探索和收集故事的玩家',value)
        with self.assertRaises(InputError):panel.pair(self.b,self.b,'相同')
        with self.assertRaises(InputError):panel.pair(self.p,self.b,'不同')

    def test_usable_cached_picture(self):
        before=board.picture(self.b);other=before.copy()
        before.thumbnail((10,10))
        self.assertEqual(board.picture(self.b).tobytes(),other.tobytes())
        d=dict(self.b['brief'],colors=["#F9EFA9","#091212","#6B23B5","#334422"])
        p=production.project_settings(self.b,d)
        self.assertNotEqual(board.picture(p).tobytes(),other.tobytes())
        svg=board.render(self.b,'web').svg_bytes()
        self.assertNotIn(b'__MW_ART__',svg)
        ElementTree.fromstring(svg)
        self.assertIn(b'data:image/png;base64',svg)

    def test_contact_and_perturbation(self):
        from artroom.contact import Probe,stabilize
        p=seeds.actor("muhe")
        opts=dict(clip='alive',joint='wrenchArm',relative='lamp')
        self.assertEqual(Probe(p,opts).report()['maxOffset'],0)
        self.assertEqual(Probe(p,dict(opts,joint='steadyPaw')).report()['maxOffset'],0)
        with self.assertRaises(InputError):stabilize(p,opts)
        with self.assertRaises(InputError):Probe(p,dict(opts,joint='body',relative='head'))
        with self.assertRaises(InputError):Probe(p,dict(opts,start=.6,end=.5))
        disturbed=deepcopy(p)
        for k in disturbed['clips'][0]['tracks']['wrenchArm']:
            if .3<k['t']/2.8<.7:k.update(x=12,y=5)
        r=stabilize(disturbed,opts)
        self.assertAlmostEqual(r['before']['maxOffset'],13.,places=4)
        self.assertLess(r['after']['maxOffset'],.001)
        self.assertEqual(r['doc']['clips'][:-1],disturbed['clips'])
        self.assertEqual(r['doc']['parts'],p['parts'])
        self.assertEqual(r['doc']['bones'],p['bones'])
        with self.assertRaises(InputError):stabilize(disturbed,dict(opts,start=.1))
        with self.assertRaises(InputError):stabilize(disturbed,dict(opts,clipName='alive'))

    def test_cli_contract(self):
        q=self.call('mw_art_sample',preset='focus')
        a=self.call("mw_board_patch",id=q['id'],base=1,changes=dict(minutes=30,action='timer',composition='cover',iconLayers=['Dial']))
        self.assertEqual(a["revision"],2)
        self.assertEqual(self.lib.read(q['id'])['minutes'],30)
        self.assertEqual(self.lib.read(q['id'])['iconLayers'],['Dial'])
        for kwargs in (dict(action='role'),dict(action='play',role='director')):
            with self.assertRaises(InputError):self.call('mw_focus',id=q['id'],**kwargs)
        self.assertEqual(self.call('mw_focus',id=q['id'],action='role',role='review')["status"],"queued")
        self.assertEqual(self.call('mw_task_plan',id=q['id'],base=2,role='interface',scope='headline',prompt='改标题')['scope'],'headline')
        self.assertEqual(set(r["name"] for r in transport.registry()),set(service.TOOLS))

if __name__=='__main__':unittest.main()
