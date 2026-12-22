"""Local-only game workflow tests. No model requests and no external artwork."""
import io,json,tempfile,unittest,zipfile
from pathlib import Path
from copy import deepcopy
from PIL import Image
from studio import rig
from toolkit import hub,playtest,scene,service,spineio,transport
from toolkit.library import Library,validated
from artroom import seeds,brief

class PlaytestTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=seeds.town()
        cls.actor=seeds.actor('post')
        cls.mesh=spineio.import_zip((rig.ROOT/'examples/Puffstar.zip').read_bytes(),quality=40)
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.lib=Library(temp.name)

    def call(self,name,**args):
        return service.execute(self.lib,name,args)

    def test_separate_profiles(self):
        original=hub.routine("boot",{},self.lib,True)
        games=hub.routine("boot",{},self.lib)
        self.assertIsNone(games["art"])
        self.assertEqual(len(games['catalog']['jobs']),5)
        self.assertEqual(len(original['catalog']['jobs']),7)
        self.assertIn('interface',original['catalog']['jobs'])
        self.assertEqual(list(games['catalog']['products']),['game'])
        self.assertEqual(len(transport.registry(True)),41)
        self.assertEqual(len(transport.registry(False)),47)
        for k in ('mw_board_patch','mw_kickoff','mw_repurpose','mw_actor_pose'):
            self.assertNotIn(k,transport.GAME_TOOLS)
        self.assertIn('board',service.TOOLS['mw_create']['inputSchema']['properties']['kind']['enum'])
        self.assertNotIn('board',transport.GAME_TOOLS['mw_create']['inputSchema']['properties']['kind']['enum'])
        self.assertNotIn('valley',transport.GAME_TOOLS['mw_art_sample']['inputSchema']['properties']['preset']['enum'])

    def test_new_game_and_guidance(self):
        m=self.call('mw_game_start',title='松林',subject='守林人检查木桥',actorName='守林人',role='scene')
        p=self.lib.read(m["id"])
        self.assertEqual(p['format'],scene.FORMAT)
        self.assertEqual(p['objects'],[])
        self.assertTrue(scene.audit(p)['ok'])
        self.assertNotIn('阿渡',json.dumps(p,ensure_ascii=False))
        self.assertEqual(len(self.call("mw_design_guide")['cards']),6)
        for role,scope,text in [('animator','keys','预备'),('scene','map','路标'),('character','actor','轮廓')]:
            r=brief.workflow(p["brief"],role,scope,"试看")['instructions']
            self.assertIn(text,r['gameReadability'])
        self.assertNotIn('gameReadability',brief.workflow(brief.get('focus'),'interface','headline','试试')['instructions'])

    def test_route_and_scope(self):
        w=self.lib.save(self.world)
        a=self.lib.save(self.actor)
        result=self.call('mw_level_create',actor=a['id'],world=w['id'],size=118,pace=.35,lift=27)
        self.assertEqual(result['kind'],'level')
        info=self.call('mw_inspect',id=result['id'])
        self.assertNotIn("texture",json.dumps(info))
        self.assertEqual(len(info['playtest']['route']),16)
        d=info["playtest"]
        self.assertEqual(playtest.at(d,0)['step'],0)
        self.assertEqual(playtest.at(d,1)['step'],15)
        self.assertAlmostEqual(d['length'],5.25)
        self.call('mw_map_patch',id=w['id'],base=1,operations=[dict(op="paint",i=2,j=10,kind="water")])
        self.assertFalse(self.call('mw_map_check',id=w['id'])['ok'])
        self.assertTrue(self.call('mw_level_check',id=result['id'],samples=3)['ok'])
        self.assertEqual(self.lib.revision(a['id']),1)
        self.assertEqual(self.lib.read(result['id'])['world'],self.world)
        project=self.call('mw_export',id=result['id'],format='project')
        self.assertEqual(service.from_file(project['file'],Path(project['path']).read_bytes()),self.lib.read(result['id']))

    def test_blocked_route_has_no_engine_export(self):
        bad=scene.edit(self.world,[dict(op='paint',i=2,j=10,kind='water')])
        p=playtest.create(bad,self.actor,{})
        self.assertFalse(playtest.check(p)['ok'])
        with self.assertRaises(rig.InputError):playtest.package(p)
        self.assertEqual(service.export_bytes(p,"project")[1],'.mwlevel.json')
        with self.assertRaises(rig.InputError):playtest.create(self.world,self.actor,dict(clip="missing"))
        with self.assertRaises(rig.InputError):playtest.create(self.world,p,{})
        for args in [dict(phase=-1,size=0),dict(pace=0),dict(lift=float('nan')),dict(follow=4)]:
            with self.assertRaises(rig.InputError):playtest.create(self.world,self.actor,args)

    def test_real_occlusion(self):
        w=scene.blank()
        p=playtest.create(w,self.actor,dict(follow=0))
        clear=playtest.check(p,3)
        self.assertGreater(clear['minVisible'],.99)
        near=service.attach(deepcopy(w),Image.new("RGBA",(1280,820),"#141a19"),'Opaque layer')
        obscured=playtest.check(playtest.create(near,self.actor,{}),3)
        self.assertEqual(obscured['minVisible'],0)
        self.assertEqual(obscured['samples'][0]['pixels'],0)
        self.assertGreater(clear['samples'][0]['luma'],0)

    def test_separate_runtime_files(self):
        for hero,kind in [(self.actor,'Rig'),(self.mesh,'Mesh')]:
            p=playtest.create(self.world,hero,{'title':'PRIVATE-NOTE-ONLY'})
            for engine in ('godot','unity','both'):
                data=service.export_bytes(p,engine)[0]
                with zipfile.ZipFile(io.BytesIO(data)) as z:
                    self.assertIsNone(z.testzip())
                    has_gd='Godot/Preview.tscn' in z.namelist()
                    has_cs='Unity/Assets/MotionWeavePlay/Runtime/'+kind+'RouteDemo.cs' in z.namelist()
                    self.assertEqual(has_gd,engine!='unity')
                    self.assertEqual(has_cs,engine!='godot')
                    self.assertFalse(any(x.endswith(('.mw.json','.mwlevel.json','.mwmap.json','.mws.json')) for x in z.namelist()))
                    self.assertFalse(any(b'PRIVATE-NOTE-ONLY' in z.read(x) for x in z.namelist()))
                    data=json.loads(z.read('route.json'))
                    self.assertEqual(data["surface"],kind=='Mesh')
                    self.assertEqual(len(data['route']),16)
                    self.assertEqual(data['span'],1 if kind=='Mesh' else len(hero['parts']))

    def test_level_import_does_not_forward_approval(self):
        p=playtest.create(self.world,self.actor,{})
        for k in ('world','actor'):p[k]['signoff']={'state':'approved'}
        q=service.from_file("level.mwlevel.json",json.dumps(p).encode())
        self.assertNotIn('signoff',q['world'])
        self.assertNotIn('signoff',q['actor'])

if __name__=="__main__":unittest.main()
