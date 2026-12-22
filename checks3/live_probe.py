"""Direct process-boundary verification using the official SDK and a bundled editor on an isolated loopback."""
import argparse,os,subprocess,json
from pathlib import Path
from playwright.sync_api import sync_playwright
from studio.rig import ROOT

def main():
    cli=argparse.ArgumentParser()
    cli.add_argument("out",type=Path)
    cli.add_argument("--url",required=True)
    cli.add_argument("--games",action="store_true")
    cli.add_argument("--work",required=True,type=Path)
    args=cli.parse_args()
    args.out.mkdir()
    browsers=Path.home()/"AppData/Local/ms-playwright"
    if browsers.exists():os.environ["PLAYWRIGHT_BROWSERS_PATH"]=str(browsers)
    binary=os.environ["MW_BINARY"]
    def send(action):
        subprocess.run(["node","checks3/standard.cjs",action,binary,"--root",str(args.work),"mcp",*([] if args.games else ["--all-tools"])],cwd=ROOT,
                       check=True,timeout=75,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    with sync_playwright() as pw:
        b=pw.chromium.launch(headless=True)
        page=b.new_page(viewport={"width":1366,"height":838},locale="zh-CN")
        errors=[]
        page.on('pageerror',lambda e:errors.append(str(e)))
        try:
            page.goto(args.url)
            page.wait_for_selector('#room[data-ready=true]')
            if args.games:
                send('game-open')
                page.wait_for_selector('#playScreen[data-ready=true]')
                assert page.locator('#lvSeek').input_value()=='420'
                page.screenshot(path=str(args.out/'mcp-game.png'))
                page.locator('#lv-size').evaluate("e=>{e.value='128';e.dispatchEvent(new Event('input',{bubbles:true}))}")
                send('game-block')
                assert page.locator('#lv-size').input_value()=='128'
                assert not errors,errors
                print("MCP_LEVEL_APPLIED_AND_PROTECTED_OK",flush=True)
                return
            send('live')
            assert page.locator('[data-job=interface]').get_attribute('aria-pressed')=='true'
            assert '拾刻' in page.locator('#stage3Header').text_content()
            assert page.locator('[data-format=app]').get_attribute('aria-pressed')=='true'
            page.screenshot(path=str(args.out/'mcp.png'))
            page.locator('#goEditor').evaluate("e=>e.click()")
            page.wait_for_selector('#title1')
            page.locator('#title1').evaluate("e=>{e.value='现场未保存';e.dispatchEvent(new Event('input',{bubbles:true}));e.dispatchEvent(new Event('change',{bubbles:true}))}")
            page.wait_for_function("()=>document.getElementById('status').innerText.includes('未保存')")
            send('block')
            assert page.locator('#title1').input_value()=='现场未保存'
            assert not errors,errors
            print('SDK_TO_DESKTOP_LIVE_OK',flush=True)
        finally:
            page.close(run_before_unload=False)
            b.close()

if __name__=='__main__':main()
