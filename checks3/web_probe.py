"""Interaction, local privacy and responsive checks through the DOM. No mouse, keyboard or system desktop."""
import io,json,os,zipfile,argparse
from pathlib import Path
from xml.etree import ElementTree
from PIL import Image
from playwright.sync_api import sync_playwright
from studio.rig import ROOT

def click(page,sel):
    page.locator(sel).first.evaluate("e=>{if(e.disabled)throw Error('disabled '+e.id);e.click()}")


def blind(browser,src,out):
    page=browser.new_page(viewport={'width':1440,'height':943},locale='zh-CN',accept_downloads=True)
    errors=[];network=[]
    page.on('pageerror',lambda e:errors.append(str(e)))
    page.on('request',lambda r:network.append(r.url[:110]) if r.url.startswith(('http:','https:')) else None)
    page.goto(src.as_uri())
    page.wait_for_function("()=>[...document.querySelectorAll('.art img')].every(i=>i.naturalWidth===48)")
    assert page.locator('#forward').is_disabled()
    assert not page.locator('#done').is_visible()
    assert not any(w in page.locator('body').inner_text() for w in ('经典版','新版','海鹭'))
    page.screenshot(path=str(out/'shape.png'))
    choice=lambda key:click(page,"input[name=choice][value="+key+"]")
    stock=lambda key:click(page,"input[name=stock][value="+key+"]")
    choice("unknown");click(page,'#forward')
    for i in range(1,4):
        page.wait_for_function("()=>[...document.querySelectorAll('.art img')].every(i=>i.naturalWidth===1440)")
        if i==1:
            page.screenshot(path=str(out/'blind.png'),full_page=True)
            click(page,'.art');page.wait_for_selector('dialog[open]');click(page,'#close')
            assert not page.locator('dialog').is_visible()
            for w,h in ((320,650),(390,844),(768,1024),(1440,943)):
                page.set_viewport_size(dict(width=w,height=h))
                assert page.evaluate('()=>document.body.scrollWidth<=innerWidth')
                if w==390:page.screenshot(path=str(out/'blind-mobile.png'),full_page=True)
        choice("neither")
        assert page.locator('#forward').is_disabled()
        stock("both")
        if i==1:
            page.locator('#feedback').evaluate("e=>{e.value='<b>test-data-only</b>';e.dispatchEvent(new Event('input'))}")
            click(page,'#prev')
            assert page.locator("input[value=unknown]").first.is_checked()
            click(page,'#forward')
            assert page.locator('#feedback').input_value()=='<b>test-data-only</b>'
        click(page,'#forward')
    page.wait_for_selector('#done')
    assert not page.locator('#results b').count()
    assert '经典版' in page.locator('#done').inner_text()
    with page.expect_download() as record:click(page,'#download')
    vote=json.loads(record.value.path().read_bytes())
    assert vote["format"]=="mw-ballot-1" and len(vote["answers"])==4
    assert vote['answers'][0]['choice']=='unknown'
    assert vote['answers'][1]['choice']=='neither' and vote['answers'][1]['stock']=='both'
    data=lambda k,v:dict(name=k+'.json',mimeType='application/json',buffer=json.dumps(v).encode())
    click(page,'#tally summary')
    page.locator('#files').set_input_files([data("temp",vote),data("dup",vote),data("different",dict(vote,poll='no'))])
    page.wait_for_timeout(200)
    print("BALLOT_TEST_ONLY",page.locator("#summary").text_content()[:80],errors,flush=True)
    page.wait_for_function("()=>document.querySelector('#summary').textContent.includes('有效 1 份')",timeout=3000)
    with page.expect_download() as receipt:click(page,'#saveSummary')
    stats=json.loads(receipt.value.path().read_bytes())
    assert stats["total"]==stats["invalid"]==stats["duplicate"]==1 and not page.locator('#summary b').count()
    assert not errors and not network,(errors,network)
    permutations=[]
    for _ in range(10):
        page.reload()
        permutations.append(page.evaluate("()=>rows.map(r=>r.flip).join('')"))
    assert len(set(permutations))>1
    page.close()
    return {"samples":4,"uniqueOrdersIn10Loads":len(set(permutations)),"network":len(network),
            "checked":["gate","reveal","undo","feedback escape","file","dedup","foreign poll","tally"],"humanBallots":0}


def website(browser,folder,name,out):
    source=folder/name
    with zipfile.ZipFile(source/'delivery.zip') as files:
        assert files.testzip() is None
        for entry in files.namelist():
            if entry.endswith(".svg"):ElementTree.fromstring(files.read(entry))
            if entry.endswith((".png",".webp")):
                with Image.open(io.BytesIO(files.read(entry))) as im:im.verify()
            if entry.startswith('ios/'):
                with Image.open(io.BytesIO(files.read(entry))) as im:assert im.mode=="RGB" and im.size==(1024,1024)
            if (source/entry).is_file():assert (source/entry).read_bytes()==files.read(entry)
            assert not entry.endswith(('.mwboard.json','illustration.json','direction.json','decision.json'))
        assert json.loads(files.read("delivery.json"))["review"]=='draft'
    page=browser.new_page(locale='zh-CN')
    errors=[];network=[]
    page.on("pageerror",lambda e:errors.append(str(e)))
    page.on('request',lambda r:network.append(r.url[:110]) if r.url.startswith(('http:','https:')) else None)
    results=[]
    for w,h in ((1440,900),(1024,768),(768,1024),(390,844),(320,640)):
        page.set_viewport_size(dict(width=w,height=h))
        page.goto((source/'web/index.html').as_uri())
        page.wait_for_function("()=>[...document.images].every(x=>x.complete&&x.naturalWidth>0)")
        page.wait_for_function("()=>document.fonts.status==='loaded'")
        info=page.evaluate("""()=>{
         const vis=n=>n.getBoundingClientRect().width>0;
         const b=[...document.querySelectorAll('.hit')].find(vis),r=b.getBoundingClientRect();
         const z=[...document.querySelectorAll('section')].find(vis);
         const labels=[...z.querySelectorAll('text')].map(t=>({field:t.getAttribute('data-field'),height:Math.round(t.getBoundingClientRect().height)}));
         return {width:innerWidth,height:document.body.scrollHeight,excess:document.documentElement.scrollWidth-innerWidth,layout:z.className,
                 label:b.getAttribute('aria-label'),button:[r.x,r.y,r.width,r.height].map(Math.round),minText:Math.min(...labels.map(l=>l.height))}}""")
        assert info["excess"]<=0 and info['button'][3]>=44
        if w in (1440,390):page.screenshot(path=str(out/(name+'-'+str(w)+'.png')),full_page=True)
        assert page.get_by_role('heading',level=1).count()==1
        btn="section."+info["layout"]+' .hit'
        click(page,btn)
        if name=="focus":
            assert page.locator(btn).get_attribute('aria-label')=="暂停计时"
            if w in (320,390,1440):
                page.wait_for_function("()=>[...document.querySelectorAll('text[data-field=timer]')].every(x=>x.textContent!=='25:00')")
                page.screenshot(path=str(out/('timer-'+str(w)+'.png')),full_page=True)
            overlap=page.evaluate("""()=>{let b=[...document.querySelectorAll('.hit')].find(v=>v.offsetWidth).getBoundingClientRect(),q=document.querySelector('#reset').getBoundingClientRect();
                return Math.max(0,Math.min(b.right,q.right)-Math.max(b.left,q.left))*Math.max(0,Math.min(b.bottom,q.bottom)-Math.max(b.top,q.top))}""")
            info["resetOverlap"]=round(overlap)
            assert overlap==0 and page.locator('#readTime').text_content()==page.locator('[data-field=timer]').first.text_content()
            click(page,btn)
            if w in (320,390,1440):
                assert page.locator(btn).get_attribute("aria-label")=='继续计时'
            click(page,btn)
            assert page.locator(btn).get_attribute("aria-label")=='暂停计时'
            click(page,'#reset')
            assert page.locator('#reset').is_hidden() and page.locator(btn).get_attribute("aria-label")=='开始计时'
            assert page.locator('[data-field=timer]').first.text_content()=='25:00'
        else:
            page.wait_for_selector("dialog[open]")
            assert page.locator("dialog img").get_attribute("src")=="../media/subject.png"
            click(page,'#close');assert not page.locator("dialog").is_visible()
        results.append(info)
        print(name,w,info["button"],info["minText"],info.get('resetOverlap'),flush=True)
    assert not errors and not network,(errors,network)
    page.close()
    return results


def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("out",type=Path)
    cli.add_argument('--samples',type=Path,default=ROOT/'samples')
    cli.add_argument('--review',type=Path,default=ROOT/'review/盲选.html')
    args=cli.parse_args()
    d=Path.home()/'AppData/Local/ms-playwright'
    if d.exists():os.environ["PLAYWRIGHT_BROWSERS_PATH"]=str(d)
    args.out.mkdir(parents=True)
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        result=dict(blind=blind(browser,args.review.resolve(),args.out))
        print("POLL",result['blind'],flush=True)
        for k in ("focus","post","valley","repair"):result[k]=website(browser,args.samples.resolve(),k,args.out)
        browser.close()
    (args.out/"results.json").write_text(json.dumps(result,ensure_ascii=False,indent=2),encoding='utf8')

if __name__=='__main__':main()
