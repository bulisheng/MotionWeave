"""Game-mode integration checks. A temporary local browser, no live desktop activity."""
from pathlib import Path
import os,argparse,threading,subprocess,json,zipfile,io
from playwright.sync_api import sync_playwright
from toolkit import hub
from toolkit.library import Library
from studio.rig import ROOT

def verify(dest,url=None,work=None):
    dest.mkdir(parents=True)
    lib=Library(work or dest/'work')
    srv=None
    if not url:
        srv=hub.create(lib,0)
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        url=srv.origin
    browser_home=Path.home()/'AppData/Local/ms-playwright'
    if browser_home.exists():os.environ["PLAYWRIGHT_BROWSERS_PATH"]=str(browser_home)
    with sync_playwright() as pw:
        b=pw.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader'])
        page=b.new_page(viewport=dict(width=1500,height=928),locale='zh-CN',accept_downloads=True)
        errors=[];network=[]
        page.on("pageerror",lambda e:errors.append(str(e)))
        page.on("dialog",lambda d:d.dismiss())
        page.on("request",lambda r:network.append(r.url[:86]) if r.url.startswith(('http:','https:')) and (not r.url.startswith(url) or r.url.endswith(('art-run','ai','generate'))) else None)
        page.on("console",lambda m:print("browser",m.text[:110],flush=True) if m.type=='error' else None)
        page.set_default_timeout(15500)
        def shot(key):
            page.wait_for_timeout(180);page.screenshot(path=str(dest/(key+'.png')))
        def wait(fn):page.wait_for_function(fn)
        def click(q):
            el=page.locator(q).first
            el.wait_for(state='visible')
            el.evaluate("e=>{if(e.disabled)throw Error('disabled '+e.id);e.click()}")
        def change(q,value):
            page.locator(q).evaluate("(e,x)=>{e.value=x;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))}",str(value))
        def expect(q,value):
            page.wait_for_function("([q,t])=>document.querySelector(q)?.textContent.includes(t)",arg=[q,value])
        def hidden(q):page.locator(q).first.wait_for(state='hidden')
        def clean():
            visible=page.locator('body').inner_text()
            for term in ('App / 网页','网页画板','界面设计','视觉插画','转到画板','海报','拾刻','专注计时','文案语气','宣传画板'):
                assert term not in visible,term
        def layout():
            overflow=page.evaluate("""()=>[...document.querySelectorAll('#top,#previewBar,#jobRail,#jobPanel,.roomFoot,#stage3Header,.lvTop,.lvToolbar,.lvTransport,.lvKeys,.lvMiddle,.lvLeft,.lvRight,.examples')]
                .filter(el=>el.getBoundingClientRect().width>0&&el.clientWidth>0&&el.scrollWidth>el.clientWidth+2).map(el=>[el.id||el.className,el.scrollWidth-el.clientWidth])""")
            print('layout',page.viewport_size,overflow,flush=True)
            assert not overflow,overflow
        try:
            page.goto(url,wait_until='domcontentloaded')
            page.wait_for_selector('#room[data-ready=true]')
            page.wait_for_selector('#poseStage:not([hidden])')
            clean();layout()
            assert page.locator('[data-job]').count()==5 and page.locator('[data-example]').count()==5
            click('#liveToggle');change('#liveStep','410');shot("01-home")
            click('#designNotes');expect('#title','设计与心理学')
            assert page.locator('.principle').count()==6
            shot("02-reading");click('#close')
            click('[data-job=character]');page.wait_for_selector('#room[data-ready=true]')
            click('#designNotes');click('.principle[open] button')
            assert '明暗' in page.locator('#jobPrompt').input_value()
            click('#seePlan');expect('#contents','游戏画面提示');shot('03-plan');click('#close')
            click('#export');clean()
            page.evaluate("()=>document.getElementById('menu').hidden=true")
            click('#intoLevel');page.wait_for_selector('#playScreen[data-ready=true]')
            change('#lvSeek','515');shot('04-route');layout()
            assert page.locator('#lvActor').input_value()=='current'
            click('#lvRun');page.wait_for_timeout(360);click('#lvRun')
            assert int(page.locator('#lvSeek').input_value())>515
            click('#lvReset');click('[data-keypad=w]');expect('#lvPosition','2, 9')
            click('#lvReset')
            change('#lvWorld','seed-windmill');expect('#lvRoute','18 格');wait("()=>!document.querySelector('#lvAudit').disabled")
            change('#lvSeek',530);click('#lvGuides');shot('09-windmill')
            change('#lvWorld','current');expect('#lvRoute','16 格');wait("()=>!document.querySelector('#lvAudit').disabled")
            click('#lvGuides')
            click('[data-vision=mono]');click('#lvAudit')
            page.wait_for_selector('.taken',timeout=36000)
            assert page.locator('.taken').count()==9
            click('[data-phase="0.5"]');shot('05-check')
            change('#exposure','600')
            click('#lvTrial');page.wait_for_selector('#trialMessage',state='visible')
            page.locator('#lvCanvas').evaluate("""el=>{const r=el.getBoundingClientRect();el.dispatchEvent(new MouseEvent('click',{clientX:r.x+r.width*.5,clientY:r.y+r.height*.5,bubbles:true}))}""")
            expect('#trialResult','px')
            change('#lv-size','151')
            assert not page.locator('.taken').count()
            change('#lvActor','seed-keeper');expect('#lvCast','根骨骼')
            wait("()=>!document.querySelector('#lvSave').disabled")
            click('#lvSave');expect('#lvStatus','v1')
            saved=next(s for s in lib.list() if s['kind']=='level')
            q=lib.read(saved['id'])
            assert q['size']==151 and q['actor']['title']=='桥伯' and q['world']['format']=='mw-map-2'
            with page.expect_download(timeout=46000) as get:click('#lvExport')
            with zipfile.ZipFile(get.value.path()) as z:
                assert 'Godot/Preview.tscn' in z.namelist() and 'Unity/Assets/MotionWeavePlay/Editor/RigRouteBuilder.cs' in z.namelist()
                assert json.loads(z.read('route.json'))['heroName']=='QiaoBo'
            for w,h in ((1280,720),(1024,768),(1920,1080)):
                page.set_viewport_size(dict(width=w,height=h));page.wait_for_timeout(170);layout()
                if w==1024:shot("06-level-compact")
            click('#closeLevel');hidden('#playScreen')
            for w,h in ((1280,720),(1024,768),(1920,1080)):
                page.set_viewport_size(dict(width=w,height=h));page.wait_for_timeout(170);layout()
                if w==1024:shot("07-compact")
            page.set_viewport_size(dict(width=1500,height=928))
            click('#library');click('[data-id="'+saved['id']+'"] button')
            page.wait_for_selector('#playScreen[data-ready=true]');expect('#lvActor','桥伯')
            assert page.locator('#lv-size').input_value()=='151'
            click('#closeLevel');hidden('#playScreen')
            click('[data-space=map]');page.wait_for_selector('#travel');hidden('#loading');clean();click('#travel')
            page.wait_for_selector('#playScreen[data-ready=true]');click('#closeLevel');hidden('#playScreen')
            click('[data-space=surface]');page.wait_for_selector('#meshLevel');hidden('#loading');clean();click('#meshLevel')
            page.wait_for_selector('#playScreen[data-ready=true]');expect('#lvCast','网格');change('#lvSeek','405');shot('08-mesh')
            click('#closeLevel');hidden('#playScreen')
            click('#launchRoom');click('#startNew')
            assert page.locator('#newRole option').count()==2 and page.locator('#newProduct option').count()==1
            clean()
            change('#newTitle','海口');change('#newSubject','灯塔下的水手')
            click('#contents .primary');expect('#stage3Header','海口')
            clean()
            new=next(v for v in lib.list() if v['title']=='海口' and v['kind']=='map')
            assert lib.read(new['id'])['brief']['product']=='game'
            print('GAME_WORKSPACE_ROUTES_GUIDE_ROUNDTRIP_OK',flush=True)
            assert not errors and not network,(errors,network)
        except Exception:
            print("FAIL",errors,network,page.locator('#toast').text_content(),page.locator('#levelNote').all_text_contents(),page.locator('#problem').all_text_contents(),flush=True)
            shot('failed');raise
        finally:
            page.close(run_before_unload=False);b.close()
            if srv:srv.shutdown();srv.server_close()
if __name__=='__main__':
    cmd=argparse.ArgumentParser()
    cmd.add_argument('dest',type=Path);cmd.add_argument('--url');cmd.add_argument('--work',type=Path)
    verify(**vars(cmd.parse_args()))
