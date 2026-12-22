"""Local integration probe. Uses isolated DOM events, no desktop interaction and no network model calls."""
import argparse
import os,sys,json,threading,io,zipfile,time
from pathlib import Path
from playwright.sync_api import sync_playwright
from toolkit import hub
from toolkit.library import Library

def check(dest,url=None,work=None,full=True):
    dest.mkdir(exist_ok=True,parents=True)
    lib=Library(work or dest/'queue');srv=None
    if not url:
        srv=hub.create(lib,0,all_tools=True)
        threading.Thread(target=srv.serve_forever,daemon=True).start()
        url=srv.origin
    drivers=Path.home()/'AppData/Local/ms-playwright'
    if drivers.exists():os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(drivers)
    with sync_playwright() as pw:
        b=pw.chromium.launch(headless=True,args=['--enable-unsafe-swiftshader'])
        page=b.new_page(viewport={'width':1500,'height':950},locale="zh-CN",accept_downloads=True)
        errors=[];messages=[];calls=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        page.on("dialog",lambda dialog:dialog.dismiss())
        page.on("console",lambda msg:messages.append(msg.text[:140]) if msg.type=="error" else None)
        page.on("request",lambda req:calls.append(req.url) if req.url.endswith(('art-run','/api/generate','/kit/ai')) else None)
        page.set_default_timeout(22000)
        def wait(rule):
            page.wait_for_function(rule)
        def shot(name):
            page.wait_for_timeout(150)
            page.screenshot(path=str(dest/(name+'.png')))
        def click(selector):
            page.locator(selector).first.dispatch_event('click')
        def change(selector,value):
            page.locator(selector).first.evaluate("(e,v)=>{e.value=v;e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))}",str(value))
        def ready():
            wait("()=>document.querySelector('#proof3')?.naturalWidth>0")
        def expect(selector,s):
            page.wait_for_function('([q,v])=>document.querySelector(q)?.textContent.includes(v)',arg=[selector,s])
        try:
            page.goto(url)
            page.wait_for_selector('#room[data-ready=true]',timeout=18000)
            ready();shot("01-start")
            click('#help');page.wait_for_selector('#feedbackLink')
            link=page.locator('#feedbackLink')
            assert link.get_attribute('href')=='https://github.com/bulisheng/MotionWeave/issues/new/choose'
            assert set(link.get_attribute('rel').split())=={'noopener','noreferrer'}
            click('#close')
            for w,h in [(1280,720),(1024,768),(1920,1080)]:
                page.set_viewport_size(dict(width=w,height=h));page.wait_for_timeout(100)
                r=page.evaluate("""()=>[...document.querySelectorAll('#room,#top,#jobPanel,#jobRail,.examples,.roomFoot,#proofStage,#stage3Header,#previewBar')].filter(el=>el.clientWidth>0&&el.scrollWidth>el.clientWidth+2).map(el=>[el.id||el.className,el.scrollWidth-el.clientWidth])""")
                print('UI',w,h,r,flush=True)
                if w==1280:shot('compact')
            page.set_viewport_size(dict(width=1500,height=950))
            click('#setup');page.wait_for_selector('#b-title')
            click('[data-setpage=style]');shot('02-media')
            click('[data-setpage=cast]');shot('03-cast')
            click('#close')
            click('[data-job=interface]');ready()
            click('#variation')
            page.wait_for_selector('[data-pick=folio] img')
            wait("()=>[...document.querySelectorAll('[data-pick] img')].every(i=>i.naturalWidth)")
            shot('04-variants');click('#close')
            click('#seePlan');expect('#title','发送前核对');shot('05-contract');click('#close')
            click('#checkNow');page.wait_for_selector('#reviewZip')
            shot('06-review')
            if full:
                run_flows(page,lib,dest,click,change,ready,wait,expect,shot)
            assert not calls,calls
            assert not errors,errors
            print("STUDIO_DOM_OK",messages,flush=True)
        except Exception:
            print('JS',errors,messages,page.locator('#toast').text_content(),page.locator('#problem').text_content(timeout=1500) if page.locator('#problem').count() else '',flush=True)
            shot('failed')
            raise
        finally:
            page.close(run_before_unload=False)
            b.close()
            if srv:srv.shutdown();srv.server_close()


def run_flows(page,lib,dest,click,change,ready,wait,expect,shot):
    def role(name):
        click('[data-job="'+name+'"]')
        page.wait_for_selector('[data-job="'+name+'"][aria-pressed=true]')
        if name!='review':ready()
    def switch(key):
        click('[data-space="'+key+'"]')
        if key!='character':page.wait_for_selector('#workspace:not([hidden])')
        page.wait_for_selector('#room[hidden]',state="attached")
        page.wait_for_selector('#loading[hidden]',state='attached')
    def save():
        click("#save")
        wait("()=>document.getElementById('status').textContent.includes('· v')&&!document.getElementById('status').textContent.includes('未保存')")
    assert page.locator('#signOff').is_disabled()
    change('#reviewNote','红信封要保持在喙上，标题短一点')
    click('#revise')
    expect('.reviewState','已退修')
    role('interface')
    expect('.reviewNote','红信封')
    click('#seePlan');expect('#contents','红信封')
    click('#close')
    role('director')
    click('#setup')
    click('[data-setpage=rules]');click('[data-lock=art]')
    page.locator('[data-lock=art]').evaluate("el=>el.checked=true")
    click('#contents .primary')
    page.wait_for_selector('#overlay',state='hidden')
    role('illustrator')
    assert page.locator('#createTask').is_disabled()
    role('director')
    click('#setup');click('[data-setpage=cast]');click('#plusPerson')
    change('#c-name','阿栖')
    change('#c-identity','看海的小猫')
    click('[data-setpage=style]')
    click('#contents .actions button:nth-child(2)')
    expect('#problem','已写入')
    assert any(v['kind']=='direction' and v['count']==3 for v in lib.list())
    click('#close');save()
    switch('board')
    assert page.locator('#makeArt').is_disabled()
    change('#title1','雨歇后')
    page.wait_for_timeout(900)
    click('#quality');page.wait_for_selector('#signOff');expect('.reviewState','已改动')
    # Simulated sign-off in the isolated temporary library only.
    page.evaluate("()=>document.querySelectorAll('[data-confirm]').forEach(el=>{el.checked=true;el.dispatchEvent(new Event('change'))})")
    assert page.locator('#signOff').is_enabled()
    click('#signOff');expect('.reviewState','人工已确认')
    with page.expect_download(timeout=36000) as dl:click('#reviewZip')
    packet=zipfile.ZipFile(dl.value.path())
    assert 'decision.json' in packet.namelist() and 'direction.json' in packet.namelist()
    click('#export')
    with page.expect_download(timeout=38000) as dl:click('#menu button')
    packet=zipfile.ZipFile(dl.value.path())
    assert 'delivery.json' in packet.namelist() and 'design.mwboard.json' not in packet.namelist()
    assert 'web/index.html' in packet.namelist()
    assert json.loads(packet.read('delivery.json'))['review']=='approved'
    click('[data-example=focus]');expect('#stage3Header','拾刻');ready()
    click('[data-format=app]');ready();shot('07-focus')
    switch('board');page.wait_for_selector('#action')
    assert page.locator('#action').input_value()=='timer'
    assert '古镇' not in page.locator('#prompt').input_value()
    click('#launchRoom');ready()
    click('[data-example=post]');expect('#stage3Header','阿渡');ready()
    role('director')
    change('#castSwitch','keeper')
    expect('#stage3Header','桥伯');ready();shot('08-keeper')
    role('animator');expect('#jobPrompt','桥伯')
    click('#checkNow');page.wait_for_selector('.strips img')
    assert page.locator('.strips img').count()==5
    assert '原始绑定或贴图已变化' not in page.locator('#reviewContent').text_content()
    shot('09-motion')
    click('#contrastProof');expect('#title','底色适配')
    wait("()=>[...document.querySelectorAll('.draftCompare img')].every(i=>i.naturalWidth)")
    shot("12-contrast")
    click("#contents .primary");page.wait_for_selector('#overlay',state='hidden')
    assert any(v["title"]=="桥伯 · 深底" and v['stage']=='draft' for v in lib.list())
    click('#goEditor')
    page.frame_locator('#actor').locator('#studio[data-ready=true]').wait_for()
    page.wait_for_timeout(300);shot('10-actor')
    switch('map');page.wait_for_selector('#travel');shot('11-map')
    switch('surface');page.wait_for_selector('#comparison canvas')
    click('#launchRoom');ready()
    click('[data-example=post]');expect('#stage3Header','阿渡');ready()
    role('character')
    change('#roleScope','repair');page.wait_for_selector('#repairLayer')
    change('#repairLayer','letter');expect('#jobPrompt','朱红信封')
    ready();click('#seePlan');expect('#contents','笔画');expect('#contents','朱红信封');click('#close')
    for index in (1,2,3):
        ready()
        click('#sealedDemo');expect('#title','候选预览')
        page.wait_for_selector('.repairZoom img')
        wait("()=>document.querySelectorAll('.draftCompare img').length===4&&[...document.querySelectorAll('.draftCompare img')].every(i=>i.naturalWidth)")
        expect('#contents','其余 8 层保持不变')
        if index==1:shot('13-repair')
        count=len(lib.list())
        click('#contents .actions button:nth-child('+str(index)+')')
        page.wait_for_selector('#overlay',state='hidden')
        assert len(lib.list())==count+(index==2)
    ready()
    click('#save')
    wait("()=>document.getElementById('status').textContent.includes('阿渡 · v')&&!document.getElementById('status').textContent.includes('未保存')")
    copies=[v for v in lib.list() if v['kind']=='character' and v['title']=='阿渡']
    assert len(copies)>=2
    for item in copies[:2]:
        doc=lib.read(item['id'])
        assert len(next(q for q in doc['drawing']['layers'] if q['id']=='letter')['marks'])==7
    print('CANDIDATE_DROP_COPY_ADOPT_GROUND_OK',flush=True)
    click('#startNew');change('#newTitle','雪野');change('#newProduct','web')
    change('#newSubject','山门旁一盏纸灯')
    click('#contents .primary')
    expect('#stage3Header','雪野')
    wait("()=>document.querySelector('#proof3')?.naturalWidth>0")
    role('review');expect('#reviewContent','主图还没有确定')
    assert page.locator('#signOff').is_disabled()
    role("director")
    click("#castLibrary");page.wait_for_selector("#assetClip")
    wait("()=>document.querySelector('#reuseImage')?.naturalWidth>0")
    change('#poseIndex','43');expect('#poseValue','43%')
    page.wait_for_timeout(700);shot('14-gallery')
    click('#contents .primary');page.wait_for_selector('#overlay',state='hidden')
    expect('.originNote','43%');ready()
    save()
    sample=next(v for v in lib.list() if v['kind']=='board' and v['title']=='雪野')
    placed=lib.read(sample['id']);previous=lib.read(sample['id'],1)
    assert placed['sourcePose']['position']==.43 and placed['origin'] and not placed.get('placeholder')
    for k in ('title1','title2','description','action','brief','brand','button','composition'):
        assert placed[k]==previous[k]
    role('review');page.wait_for_selector('#blindPair')
    assert '主图还没有确定' not in page.locator('#reviewContent').text_content()
    click('#blindPair');page.wait_for_selector('#otherRev')
    change('#otherRev','1')
    change('#pairTask','哪一稿表达了设定？')
    with page.expect_download(timeout=25000) as pair:click('#contents .primary')
    data=pair.value.path().read_text(encoding='utf8')
    assert '哪一稿表达了设定' in data and '山门旁一盏纸灯' not in data and '盲选看稿' in data and 'role=review' not in data
    switch('surface')
    click('#launchRoom');ready()
    assert '渡口邮局' not in page.locator('#jobRail').text_content()
    assert '阿渡' not in page.locator('#jobPanel').text_content()
    print("REVISIONS_ROLES_REVIEW_CLEAN_EXPORT_CAST_OK",flush=True)
    print("GALLERY_POSE_BLIND_SHEET_NEUTRAL_IMPORT_OK",flush=True)
    click('[data-example=muhe]');expect('#stage3Header','木禾');ready()
    role('animator');page.wait_for_selector('#toast',state='hidden');shot('15-muhe')
    assert page.locator('#createTask').evaluate('el=>el.getBoundingClientRect().bottom<innerHeight-20')
    click('#pinCheck');expect('#pinResult','已经稳定')
    assert page.locator('#pinJoint').input_value()=='wrenchArm' and page.locator('#pinBase').input_value()=='lamp'
    assert page.locator('#pinMake').is_disabled()
    shot('16-tool-pivot')
    change('#pinFrom','22');expect('#pinResult','局部接触')
    change('#pinFrom',0);expect('#pinResult','已经稳定')
    change('#pinX','-105');expect('#pinResult','可以预览位置修正')
    click('#pinMake');expect('#pinPreview','固定后最大偏移')
    assert page.locator('#pinPreview img').count()==5
    click('#pinSave');page.wait_for_selector('#overlay',state='hidden')
    original=next(v for v in lib.list() if v['title']=='木禾')
    assert original['clips']==['alive','alivePin1']
    role('review');page.wait_for_selector('#reviewClip')
    print('CONTACT_GUARD_COPY_OK',flush=True)
    file=Path(__file__).resolve().parents[1]/'samples/Adu/Adu.zip'
    page.locator('#file').set_input_files(str(file))
    page.wait_for_selector('#meshSamples')
    assert page.locator('#quality').count()==1
    shot('17-reimport')
    change('#clipIndex','look');change('#meshSamples','64')
    click('#contents .primary')
    page.wait_for_selector('#overlay',state='hidden')
    page.wait_for_selector('#comparison canvas')
    expect('#stats','2.2')
    page.locator('#file').set_input_files([])
    page.locator('#file').set_input_files(str(file))
    page.wait_for_selector('#meshSamples')
    click('#contents .actions button:first-child')
    page.wait_for_selector('#overlay',state='hidden')
    page.wait_for_selector('#actor:not([hidden])')
    click('#quality');page.wait_for_selector('#reviewClip')
    assert page.locator('#reviewClip option').count()==2
    change('#reviewClip','look');wait("()=>document.getElementById('reviewClip')?.value==='look'")
    page.wait_for_timeout(1100)
    print("SPINE_RIG_AND_MESH_REIMPORT_OK",flush=True)


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('dest',type=Path)
    p.add_argument('--url');p.add_argument('--work',type=Path);p.add_argument('--quick',action='store_true')
    args=p.parse_args()
    check(args.dest,args.url,args.work,not args.quick)
