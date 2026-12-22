"""End-to-end smoke test of Windows studio plus independent CLI and standard SDK."""
import json,os,socket,subprocess,re,time,sys,urllib.request
from pathlib import Path
from studio.rig import ROOT


def test(dist,out,games=False):
    dist=dist.resolve()
    output=out.resolve()
    output.mkdir(parents=True,exist_ok=False)
    root=output/"Workspace"
    with socket.socket() as sock:
        sock.bind(("127.0.0.1",0))
        port=sock.getsockname()[1]
    base=f"http://127.0.0.1:{port}"
    token=""
    http=urllib.request.build_opener(urllib.request.ProxyHandler({}))
    env={k:v for k,v in os.environ.items() if not k.endswith("API_KEY")}
    gui=subprocess.Popen([dist/"MotionWeave.exe","--root",root,"studio",*([] if games else ['--all-tools']),"--no-browser","--port",str(port)],env=env,
                         cwd=dist,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
    def call(*cmd):
        proc=subprocess.run([str(dist/"mw.exe"),"--root",str(root),*cmd],check=True,capture_output=True,env=env,
                            creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        return json.loads(proc.stdout)
    try:
        for n in range(100):
            if gui.poll() is not None:raise RuntimeError("Studio exited")
            try:
                with http.open(base+"/",timeout=1) as r:
                    token=re.search(r'name="mw-session" content="([^"]+)"',r.read().decode("utf8")).group(1)
                break
            except OSError:time.sleep(.25)
        assert token
        status=call("call","mw_status")
        print("BINARY_OK",status["installed"],"tools",len(call("tools")),flush=True)
        testenv=dict(env,MW_BINARY=str(dist/"mw.exe"))
        subprocess.run([sys.executable,'-B','-u','-m','checks3.game_desk' if games else 'checks3.desk_test',str(output/'shots'),'--url',base,
                        '--work',str(root)],cwd=ROOT,env=testenv,check=True)
        subprocess.run([sys.executable,'-B','-u','-m','checks3.live_probe',str(output/'link'),*(['--games'] if games else []),'--url',base,
                        '--work',str(root)],cwd=ROOT,env=testenv,check=True)
        print("CLI_WORKSPACE",len(call("call","mw_list")["projects"]),flush=True)
        result=call("import",str(ROOT/"examples"/"Puffstar.zip"),"--clip","alive","--samples","48")
        data=call("call","mw_export","--json",json.dumps({"id":result["id"],"format":"both"}))
        assert Path(data["path"]).exists()
        print("CLI_SURFACE_OK",result['frames'],data["bytes"],flush=True)
    finally:
        if token:
            try:
                req=urllib.request.Request(base+"/api/quit",b'{}',{"Content-Type":"application/json","X-MotionWeave":token,"Origin":base})
                http.open(req,timeout=4).read()
            except OSError:pass
        try:gui.wait(timeout=14)
        except subprocess.TimeoutExpired:
            gui.terminate();gui.wait(8)
    assert gui.returncode==0
    print("BINARY_EXIT_OK",flush=True)


if __name__=='__main__':
    import argparse
    cli=argparse.ArgumentParser()
    cli.add_argument("dist",type=Path)
    cli.add_argument("out",type=Path)
    cli.add_argument('--games',action='store_true')
    test(**vars(cli.parse_args()))
