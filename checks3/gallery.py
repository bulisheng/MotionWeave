"""Inspect the offline delivery links, actual video decoding and accessibility of the review tools."""
import argparse,json,os,re
from pathlib import Path
from urllib.parse import urlparse,unquote
from playwright.sync_api import sync_playwright
from studio.rig import ROOT

def main():
    p=argparse.ArgumentParser()
    p.add_argument('out',type=Path)
    p.add_argument('--root',type=Path,default=ROOT)
    a=p.parse_args()
    root=a.root.resolve()
    a.out.mkdir(parents=True)
    d=Path.home()/'AppData/Local/ms-playwright'
    if d.exists():os.environ['PLAYWRIGHT_BROWSERS_PATH']=str(d)
    checks=[]
    with sync_playwright() as pw:
        browser=pw.chromium.launch(headless=True)
        for tag,entry in [('index','作品与使用入口.html'),('audit','review/产品走查.html')]:
            page=browser.new_page(locale="zh-CN",viewport=dict(width=1440,height=960),reduced_motion="reduce")
            page.set_default_timeout(13000)
            bad=[]
            page.on('pageerror',lambda e:bad.append(str(e)))
            aborted=[]
            def link_error(req):
                if req.resource_type=="media" and req.failure=="net::ERR_ABORTED":
                    aborted.append(req.failure)
                else:bad.append((req.url[-80:],req.failure))
            page.on('requestfailed',link_error)
            page.on('request',lambda e:bad.append(e.url[:120]) if e.url.startswith(('http:','https:')) else None)
            page.goto((root/entry).as_uri())
            page.wait_for_function('()=>[...document.images].every(i=>!i.hasAttribute("src")||i.complete&&i.naturalWidth)')
            for w in (1440,1024,768,390,320):
                page.set_viewport_size(dict(width=w,height=940))
                gap=page.evaluate("()=>document.documentElement.scrollWidth-innerWidth")
                assert gap<=0,(tag,w,gap)
                checks.append([tag,w,gap])
                if w in (1440,390):page.screenshot(path=str(a.out/(tag+str(w)+'.png')))
            page.set_viewport_size(dict(width=1440,height=950))
            if tag=='index':
                page.wait_for_function("()=>document.querySelector('video').readyState>=1")
                video=page.evaluate("""async()=>{const v=document.querySelector('video');v.muted=true;
                    await v.play();await new Promise(ok=>setTimeout(ok,400));let advanced=v.currentTime;v.pause();
                    const vals=[];for(const offset of [.15,2.15,5.15,7.5]){
                     v.currentTime=offset;await new Promise(ok=>v.addEventListener('seeked',ok,{once:true}));
                     vals.push(v.currentTime)
                    }return {duration:v.duration,w:v.videoWidth,h:v.videoHeight,advanced,views:new Set(vals).size}}""")
                assert abs(video["duration"]-8)<.1 and video['w']==1280 and video['h']==820 and video['advanced']>0 and video['views']>1
                frames=[]
                for t in (.1,2.2,4.55,7.4):
                    page.locator('#film').evaluate("async(v,t)=>{v.currentTime=t;await new Promise(ok=>v.addEventListener('seeked',ok,{once:true}))}",t)
                    page.wait_for_timeout(120)
                    frames.append(page.locator('#film').screenshot())
                assert len(set(frames))==4
                video["distinctVideoFrames"]=4
                assert page.evaluate("()=>document.querySelector(\'video\').error===null")
                video["seekRequestsCancelled"]=len(aborted)
                print("VIDEO",video,flush=True)
            else:
                for k in ('focus','valley','post'):
                    page.locator('[data-key='+k+']').evaluate("b=>b.click()")
                    page.wait_for_function("()=>[...document.querySelectorAll('#classic,#new')].every(i=>i.complete&&i.naturalWidth===1440)")
                    assert k+"-new.png" in page.locator('#new').get_attribute('src')
            page.locator('[data-zoom]').first.evaluate("n=>n.click()")
            page.wait_for_selector('dialog[open] img')
            page.locator('dialog button').evaluate("n=>n.click()")
            assert not page.locator('dialog').is_visible()
            refs=page.evaluate("()=>[...document.querySelectorAll('[href],[src],[poster]')].map(e=>e.getAttribute('href')||e.getAttribute('src')||e.getAttribute('poster'))")
            for v in refs:
                if not v or v.startswith('data:'):continue
                if v.startswith('#'):
                    assert page.locator(v).count()==1,v
                else:
                    f=(root/entry).parent/unquote(urlparse(v).path)
                    assert f.is_file() and f.resolve().is_relative_to(root),f
            assert not bad,bad
            print('PAGE',tag,len(refs),'links',flush=True)
            page.close()
        browser.close()
    (a.out/'gallery.json').write_text(json.dumps(dict(widths=checks,video=video),indent=2),encoding='utf8')

if __name__=='__main__':main()
