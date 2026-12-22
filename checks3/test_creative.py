"""No-network tests for art profiles, role constraints and review lifecycle."""
import unittest, tempfile,io,base64,json,hashlib,zipfile,subprocess
from copy import deepcopy
from pathlib import Path
from unittest.mock import patch
from xml.etree import ElementTree
import numpy as np
from PIL import Image
from artroom import brief,drawing,seeds,quality,layout,commands,production,report
from studio import rig
from toolkit import board,scene,service,transport
from toolkit.library import Library,validated


class ArtTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p=seeds.actor("post")
        cls.f=seeds.canvas("focus")
        cls.l=seeds.canvas("post")

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(prefix='mw-creative-')
        self.addCleanup(self.tmp.cleanup)
        self.lib=Library(self.tmp.name)

    def test_distinct_cast(self):
        post=self.p
        keeper=seeds.actor("keeper")
        self.assertEqual(post["brief"]["colors"],keeper["brief"]["colors"])
        self.assertNotEqual(brief.cast(post["brief"]),brief.cast(keeper["brief"]))
        self.assertNotEqual(post['brief']['use'],keeper['brief']['use'])
        masks=[]
        for p,joint in [(post,"letter"),(keeper,"key")]:
            self.assertEqual(len(p["parts"]),9)
            self.assertIn(joint,[r['id'] for r in p["parts"]])
            self.assertTrue(p["clips"][0]["loop"])
            mask=quality.mini(quality.view_source(p),48,border=2)
            m=np.asarray(mask.getchannel("A"))>120
            masks.append(m)
            self.assertGreater(int(m.sum()),120)
        overlap=(masks[0]&masks[1]).sum()/(masks[0]|masks[1]).sum()
        self.assertLess(overlap,.61)

    def test_swatches_and_no_reference_payload(self):
        d=brief.get("post")
        image=drawing.render(self.p['drawing'],d,246)[0]
        ref=quality.style_proof(image)
        self.assertEqual(list(ref),['digest','colors'])
        self.assertEqual(len(set(ref['colors'])),4)
        d['reference']=ref
        task=brief.workflow(d,"character","actor","清楚地飞过河面，ultra-detailed 8K，电影级光效")
        self.assertGreaterEqual(len(task['removed']),3)
        note=brief.context(task)
        self.assertNotIn('8K',note)
        self.assertNotIn(ref["digest"],note)
        self.assertNotIn('桥伯',note)
        self.assertNotIn('海鹭',note)

    def test_role_restriction_before_billing(self):
        guard=brief.get("post")
        guard["locks"]=["art","words"]
        for role,scope in (("animator","actor"),("character","actor"),("review","headline"),
                           ("illustrator","visual"),("interface","headline")):
            with self.subTest(role=role),patch('studio.models.infer') as m,self.assertRaises(rig.InputError):
                try:
                    production.run_task(dict(direction=guard,role=role,scope=scope,prompt="一份初稿",provider="codex"),cloud=True)
                finally:m.assert_not_called()

    def test_text_scope_ignores_other_fields(self):
        d=dict(self.f['brief'],locks=["art","composition","palette"])
        original=dict(self.f,brief=d)
        def run(system,job,schema):
            self.assertEqual(set(schema['properties']),{'title1','title2'})
            self.assertNotIn('marks',str(job))
            return dict(title1="翻开书",title2="读完这一章",button="立即购买",image="garbage"),dict(model='fixture')
        req=dict(doc=original,role="interface",scope="headline",prompt="只修改标题",direction=d)
        updated=production.run_task(req,override=run)['doc']
        self.assertEqual(updated['title1'],"翻开书")
        for k in set(original)-{'title1','title2'}:self.assertEqual(original[k],updated[k],k)
        self.assertNotIn('image',updated)

    def test_terrain_and_props(self):
        prior=seeds.town()
        d=deepcopy(prior['brief'])
        d["locks"]=["terrain"]
        rebuilt=production.run_task(dict(direction=d,role='scene',scope='map',prompt='调整森林',doc=prior),
             override=lambda *args:(scene.PRESETS['snow'],dict(model='test')))['doc']
        for name in ('spawn','exit','tiles'):self.assertEqual(prior[name],rebuilt[name])
        self.assertTrue(scene.audit(rebuilt)['ok'])
        self.assertEqual(rebuilt["theme"],'snow')

    def test_animation_changes_only_tracks(self):
        p=self.p
        data=dict(role="animator",scope="keys",prompt="微微点头",doc=p,direction=p['brief'],clipName="testNod")
        def run(*args):
            return dict(seconds=2,loop=True,tracks=[dict(joint="head",keys=[dict(at=0),dict(at=.5,r=12),dict(at=1)])]),dict(model='fixture')
        out=production.run_task(data,override=run)["doc"]
        self.assertEqual(out["bones"],p["bones"])
        self.assertEqual(out["parts"],p["parts"])
        self.assertEqual(out["clips"][:-1],p["clips"])
        self.assertEqual(out["clips"][-1]["name"],"testNod")

    def test_palette_medium_and_repaint(self):
        src=self.p
        d=deepcopy(src["brief"])
        d.update(medium="pixel",colors=brief.MEDIA["pixel"]["colors"])
        out=production.project_settings(src,d)
        self.assertEqual(out['bones'],src['bones'])
        self.assertEqual(out['clips'],src['clips'])
        self.assertNotEqual(out['parts'][0]['image'],src['parts'][0]['image'])
        im,_=drawing.render(out['drawing'],d,96)
        colors=set(im.get_flattened_data())
        self.assertLessEqual(len(colors),5)
        changed=deepcopy(src)
        changed['parts'][0]['x']+=.5
        with self.assertRaises(rig.InputError):production.project_settings(changed,d)

    def test_checked_inputs_and_invalid_vectors(self):
        for bad in ("", "A1 2 3", "M1 2 L3 4 <script>","M -999 3 L0 0","M0 0 Z","M1 2 L"):
            with self.subTest(path=bad),self.assertRaises((rig.InputError,ValueError)):drawing.contours(bad)
        bad=deepcopy(self.p["drawing"])
        bad['layers'][0]['parent']=bad['layers'][0]['id']
        with self.assertRaises(rig.InputError):drawing.character(bad,self.p['brief'],"test","test")
        d=brief.get("post")
        d['colors'][0]='url(file.txt)'
        with self.assertRaises(rig.InputError):brief.validate(d)

    def test_variant_only_layout(self):
        doc=self.l
        for kind in layout.LAYOUTS:
            v=production.candidate(doc,kind)
            self.assertEqual(v['composition'],kind)
            for key in set(doc)-{'composition'}:self.assertEqual(doc[key],v[key])
        v=dict(doc,brief=dict(doc['brief'],locks=['composition']))
        with self.assertRaises(rig.InputError):production.candidate(v,"cover")

    def test_content_signoff_and_clean_package(self):
        work=deepcopy(self.f)
        info=quality.audit(work,False)
        self.assertFalse(info["errors"])
        with self.assertRaises(rig.InputError):quality.sign(work,"approved",[],"",info['hash'])
        checked=quality.sign(work,"approved",list(quality.HUMAN),"test-only-private-note",info['hash'])
        self.assertEqual(quality.signature_state(validated(checked)),"approved")
        changed=dict(checked,button='立即购买')
        self.assertEqual(quality.signature_state(validated(changed)),"changed")
        self.assertGreater(quality.audit(changed,False)['errors'],0)
        with self.assertRaises(rig.InputError):quality.sign(changed,'approved',list(quality.HUMAN),'',info['hash'])
        archive=zipfile.ZipFile(io.BytesIO(report.clean_package(checked)))
        self.assertNotIn("design.mwboard.json",archive.namelist())
        self.assertIn("media/illustration.svg",archive.namelist())
        self.assertFalse(any(b"test-only-private-note" in archive.read(f) for f in archive.namelist()))
        self.assertEqual(json.loads(archive.read('delivery.json'))['review'],"approved")

    def test_return_note_is_passed_to_next_task(self):
        q=quality.sign(self.l,"revise",[],"缩短标题",quality.render_hash(self.l))
        task=production.plan_task(dict(doc=q,direction=q['brief'],role='interface',scope='headline',prompt='只改标题'))
        self.assertEqual(task['instructions']['revision'],"缩短标题")

    def test_js_round_trip(self):
        p=self.p
        self.assertEqual(brief.digest(4.),brief.digest(4))
        self.assertEqual(brief.digest(-0.),brief.digest(0))
        self.assertNotEqual(brief.digest(0.1),brief.digest(0))
        q=validated(brief.canonical(p))
        self.assertEqual(q['artTag'],brief.digest(dict(parts=q['parts'],bones=q['bones'])))
        self.assertNotIn("ref",[r["code"] for r in quality.audit(q,False)['rows']])
        q['parts'][1]['x']+=1
        self.assertIn('ref',[r['code'] for r in quality.audit(q,False)['rows']])

    def test_registry_locks_and_copy(self):
        p=self.lib.save(dict(self.l,brief=dict(self.l["brief"],locks=["words"])))
        with self.assertRaises(rig.InputError):
            service.execute(self.lib,"mw_board_patch",dict(id=p["id"],base=1,changes={"title1":"new"}))
        self.assertEqual(1,self.lib.revision(p["id"]))
        self.assertIn('mw_art_handoff',[s['name'] for s in transport.registry()])
        result=service.execute(self.lib,"mw_variant",dict(id=p["id"],composition="cover"))
        self.assertNotEqual(result["id"],p["id"])

    def test_purpose_limits_and_new_blank(self):
        p=production.kickoff("青豆","app","一架旧相机","摄影师","pen","illustrator")
        self.assertTrue(p["placeholder"])
        self.assertTrue(quality.audit(p,False)["errors"])
        self.assertNotIn("渡口邮局",str(p["brief"]))
        low=deepcopy(self.f)
        low['brief']['colors'][:2]=["#eeeeee","#dddddd"]
        self.assertIn("insufficient",[r["code"] for r in quality.audit(low,False)['rows']])

    def test_icon_detail_and_actions(self):
        b=self.f
        simple=board.render(b,'icon').im
        full=dict(b);del full["iconLayers"]
        self.assertNotEqual(simple.tobytes(),board.render(full,'icon').im.tobytes())
        self.assertEqual(board.render(b,'web').im.tobytes(),board.render(full,'web').im.tobytes())
        for choice in layout.LAYOUTS:
            p=production.candidate(self.f,choice)
            for kind in board.SIZES:
                art=board.render(p,kind)
                ElementTree.fromstring(art.svg_bytes())
                for _,x,y,w,h in art.labels:
                    self.assertTrue(x>=0 and y>=0 and x+w<=art.w+1 and y+h<=art.h+1)
            html=layout.interactive(p,board.picture(p))
            self.assertIn('data-field="timer"',html)
            self.assertIn("active='timer'",html)
            self.assertNotIn('data:image',html)

if __name__=="__main__":unittest.main()
