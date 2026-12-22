"""Offline regression of authoring, export, input boundaries, state and automation."""
import base64
from copy import deepcopy
import io
import json
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
import zipfile

import numpy as np
from PIL import Image

from studio.rig import ROOT,InputError
from toolkit import board,illustration,scene,paint,service,world_export,surface_export,mesh,spineio,choreography,transport,hub
from toolkit.library import Library


class ToolboxTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.world=scene.make(json.loads((ROOT/'deliverables/map-plan.json').read_text(encoding='utf8'))['plan'])
        cls.surface=spineio.import_zip((ROOT/'examples/Puffstar.zip').read_bytes(),quality=64,name="Cloud")
        cls.focus=hub.routine('sample',dict(kind='board',key='focus'),None)['doc']

    def setUp(self):
        self.scratch=tempfile.TemporaryDirectory(prefix="mw-suite-")
        self.lib=Library(self.scratch.name)
        self.addCleanup(self.scratch.cleanup)

    def call(self,tool,**params):
        return service.execute(self.lib,tool,params)

    def test_map_path_and_terrain(self):
        s=self.world
        score=scene.audit(s)
        self.assertTrue(score['ok'])
        self.assertEqual(len(score['path']),16)
        t=[s['tiles'][scene.cell(*q)] for q in score['path']]
        self.assertTrue(any(n['kind']=='bridge' for n in t))
        self.assertEqual({n['z'] for n in t},{0,1,2,3})
        self.assertTrue(all(abs(a["z"]-b["z"])<=1 for a,b in zip(t,t[1:])))
        self.assertEqual(scene.audit(scene.blank())["walkable"],169)
        for name,v in scene.PRESETS.items():
            self.assertTrue(scene.audit(scene.make(v))['ok'],name)
        sea=scene.edit(s,[dict(op="paint",i=s["spawn"][0],j=s["spawn"][1],kind="water")])
        self.assertFalse(scene.audit(sea)['ok'])
        self.assertTrue(scene.audit(s)['ok'])
        self.assertFalse(scene.audit(scene.edit(s,[dict(op="paint",i=2,j=10,z=5)]))['ok'])

    def test_map_parallax_and_native_export(self):
        s=self.world
        layers=paint.build(s)
        one,two=map(lambda v:np.asarray(paint.compose(s,layers,pan=v)),[(0,0),(63,26)])
        self.assertGreater(np.mean(abs(one.astype("f")-two)),4)
        data=world_export.world_data(s,layers)
        self.assertEqual(len(data["blocks"]),112)
        self.assertEqual(len(data["layers"]),6)
        self.assertTrue(all(data["props"][i]["y"]<=data["props"][i+1]["y"] for i in range(len(data["props"])-1)))
        z=zipfile.ZipFile(io.BytesIO(world_export.package(s)))
        self.assertIsNone(z.testzip())
        gd=z.read("Godot/MotionWeaveWorld/"+s['name']+".tscn").decode()
        self.assertEqual(gd.count('type="CollisionPolygon2D"'),112)
        self.assertEqual(gd.count('type="Sprite2D"'),len(data["pictures"]))
        blob=z.read('Unity/Assets/MotionWeaveWorld/Maps/'+s["name"]+'.mwmap')
        self.assertEqual(blob[:4],b'MWM2')
        encoded=json.loads(blob[8:8+int.from_bytes(blob[4:8],"little")])
        self.assertEqual(encoded["route"],data["route"])
        self.assertEqual(encoded["blocks"],data["blocks"])
        self.assertEqual(json.loads(z.read('Map.mwmap.json')),s)

    def test_plate_and_prop(self):
        tex=Image.new("RGBA",(45,57),"#22ccff")
        doc=service.attach(deepcopy(self.world),tex,"custom",.31)
        self.assertEqual(len(doc["layers"]),7)
        doc=service.attach(doc,tex,as_prop=True)
        k=list(doc['textures'])[-1]
        p=scene.edit(doc,[dict(op='place',kind=k,i=5,j=5,id="test"),dict(op="reorder",id="plate1",index=1)])
        self.assertEqual(p["layers"][1]["id"],"plate1")
        art,sprites=paint.build(p)
        self.assertTrue(any(q['id']=="test" for q in sprites))
        self.assertTrue(any(q["layer"]=="plate1" for q in sprites))
        p=scene.edit(p,[dict(op="drop-layer",id="plate1")])
        self.assertEqual(len(p["layers"]),6)
        with self.assertRaises(InputError):scene.edit(p,[dict(op="drop-layer",id="land")])

    def test_precise_instructions_preserved(self):
        p=service.preserve_intent({"subject":"night"},"蓝色雪景旅行",True)
        self.assertEqual(p["subject"],"snow")
        p=service.preserve_intent({"features":["lamp"]*4,"theme":"night"},"不要夜景，风车和红枫",False)
        self.assertEqual(p["features"],["lamp"])
        self.assertEqual(p["theme"],"ember")

    def test_board_outputs(self):
        raw=board.package(self.focus)
        z=zipfile.ZipFile(io.BytesIO(raw))
        self.assertIsNone(z.testzip())
        for key,size in board.SIZES.items():
            ET.fromstring(z.read(key+"/design.svg"))
            self.assertEqual(Image.open(io.BytesIO(z.read(key+"/preview.png"))).size,size)
        for dpi in (2,3):
            im=Image.open(io.BytesIO(z.read(f'app/onboarding@{dpi}x.png')))
            self.assertEqual(im.size,(390*dpi,844*dpi))
        self.assertEqual(Image.open(io.BytesIO(z.read("ios/AppIcon-1024.png"))).mode,"RGB")
        self.assertEqual(len([k for k in z.namelist() if k.endswith("/ic_launcher.png")]),5)
        stretch=np.asarray(Image.open(io.BytesIO(z.read('android/drawable-xhdpi/button.9.png'))))
        self.assertEqual(stretch.shape,(66,130,4))
        self.assertTrue(np.all(np.unique(stretch[0,:,3])==[0,255]))
        art=ET.fromstring(z.read('media/illustration.svg'))
        self.assertGreater(len(art),20)
        self.assertEqual(service.from_file("a.zip",raw),self.focus)

    def test_escaped_artwork_and_bounds(self):
        b=deepcopy(self.focus)
        b["title1"]='<script>alert(1)'
        b["title2"]='一二三四五六七八九十'
        b["description"]="&<>测试"*20
        for kind in board.SIZES:
            d=board.render(b,kind)
            ET.fromstring(d.svg_bytes())
            self.assertNotIn(b'<script>',d.svg_bytes())
            for text,x,y,w,h in d.labels:
                self.assertTrue(x>=0 and x+w<=d.w and y>=0 and y+h<=d.h,(text,x,y,w,h))
        art=deepcopy(self.focus["illustration"])
        art["shapes"][0]["form"]="javascript"
        with self.assertRaises(InputError):illustration.draw(art)

    def test_mesh_round_trip_and_events(self):
        p=mesh.validate(self.surface)
        self.assertEqual(p['clip']['version'],'4.2.22')
        self.assertTrue(p["setup"] and "animations" not in p["setup"])
        a=deepcopy(p)
        a["clip"]["events"]=[dict(time=1,name="poke")]
        b=mesh.adjust(a,seconds=6,mirror=True,intensity=.9)
        self.assertEqual(b["clip"]["events"][0]["time"],2)
        self.assertEqual(a["clip"]["duration"],3)
        pack=surface_export.package(b)
        z=zipfile.ZipFile(io.BytesIO(pack))
        self.assertEqual(service.from_file("item.zip",pack),b)
        self.assertTrue(z.read("Unity/Assets/MotionWeaveSurface/Clips/Cloud.mwsurf").startswith(b"MWS2"))
        self.assertIn('atlas_png = "',z.read("Godot/MotionWeaveSurface/Cloud.tscn").decode())
        self.assertEqual(mesh.compare(p,p,4)["mean_iou"],1)
        self.assertLess(mesh.compare(p,b,4)["mean_iou"],.99)

    def test_motion_from_setup_only(self):
        p=deepcopy(self.surface)
        plan={"seconds":1.5,"channels":[
            {"part":k,"axis":a,"values":[0,v,0,-v,0]} for k,a,v in (("core","x",1),("core","y",4),("wing","turn",6),("tailBase","turn",18))]}
        a,_=choreography.direct(p,"test",plan=plan)
        p["clip"]["frames"][0]["visible"][0]["vertices"][0]+=105
        b,_=choreography.direct(p,"test",plan=plan)
        self.assertEqual(a["clip"],b["clip"])
        self.assertEqual(a["clip"]["duration"],1.5)
        self.assertEqual(a['clip']['frames'][0]['visible'],a['clip']['frames'][-1]['visible'])

    def test_surface_defense(self):
        bad=deepcopy(self.surface)
        key=next(iter(bad['clip']['keys']))
        bad['clip']['keys'][key]['tris'][0]=100000
        with self.assertRaises(InputError):mesh.validate(bad)
        raw=(ROOT/'examples/Puffstar.zip').read_bytes()
        doc,atlas,img=spineio.extract(raw)
        doc["ik"]=[{}]
        with self.assertRaises(InputError):spineio.Reader(doc,atlas,img)
        with self.assertRaises(InputError):spineio.atlas_layout('x.png\nsize:2,2\n\npage2.png\nsize:2,2')

    def test_transaction_conflict_and_restore(self):
        p=self.call('mw_create',kind="map",preset="blank")
        result=self.call("mw_map_patch",id=p['id'],base=1,operations=[dict(op="paint",kind="water",i=2,j=10)])
        self.assertEqual(result['revision'],2)
        self.assertFalse(self.call('mw_map_check',id=p['id'])['ok'])
        with self.assertRaises(InputError):self.call("mw_map_patch",id=p["id"],base=1,operations=[dict(op="paint",kind="grass",i=2,j=10)])
        self.assertEqual(self.lib.versions(p['id']),[1,2])
        self.call("mw_restore",id=p["id"],base=2,revision=1)
        self.assertTrue(self.call('mw_map_check',id=p['id'])["ok"])
        self.assertEqual(self.lib.versions(p['id']),[1,2,3])

    def test_tools_boundary(self):
        with self.assertRaises(InputError):self.call("mw_import",file="../secret")
        with self.assertRaises(InputError):self.call("mw_create",kind="map",extra=True)
        with self.assertRaises(InputError):self.call("mw_preview",id="not_an_id")
        with patch("toolkit.service.infer") as fake:
            with self.assertRaises(InputError):self.call('mw_generate',kind='board',provider='codex',prompt='no')
            fake.assert_not_called()
        self.assertEqual(len(transport.registry()),len(service.TOOLS))
        self.assertIsNone(transport.handle(dict(jsonrpc="2.0",method="notifications/initialized"),self.lib))
        out=transport.handle(dict(jsonrpc="2.0",id=1,method="unknown"),self.lib)
        self.assertEqual(out["error"]["code"],-32601)

    def test_receipts_are_not_assumed(self):
        key=self.call('mw_create',kind='board')['id']
        cmd=self.call('mw_focus',id=key,action='open')
        self.assertEqual(self.call('mw_receipt',uid=cmd["uid"])["status"],"queued")
        self.assertEqual(self.lib.mailbox('')['events'][0]["uid"],cmd['uid'])
        self.lib.ack(cmd["uid"],"unsaved")
        self.assertEqual(self.lib.ack(cmd["uid"],'applied')['status'],"unsaved")


if __name__=="__main__":
    unittest.main()
