import sys,os,tempfile,subprocess,time,urllib.request,json,threading
from pathlib import Path
sys.path.insert(0,str(Path(__file__).parent.resolve()/".browser-test"))
from playwright.sync_api import sync_playwright
def check(port,smoke=False):
    base=f"http://127.0.0.1:{port}"
    with sync_playwright() as p:
        browser=p.chromium.launch(channel=os.getenv("WORKKIT_BROWSER","msedge"),headless=True)
        page=browser.new_page(viewport={"width":1400,"height":930})
        page.set_default_timeout(8000)
        errors=[]
        page.on("pageerror",lambda err:errors.append(str(err)))
        page.goto(base)
        page.wait_for_selector("#content h1")
        def click(action):
            page.locator('[data-a="'+action+'"]').first.click()
        def ok():
            page.locator('#modal [data-a=ok]').click()
            page.wait_for_selector('#modal',state="hidden")
        if not smoke:
            page.wait_for_timeout(1500)
            page.screenshot(path='.pw/home.png')
        for route in ("flows",'memory','assets','skills','devices','sync','updates','tokens','home'):
            click("go:"+route)
            page.wait_for_function("r=>location.hash=='#'+r",arg=route)
            page.wait_for_timeout(130)
            assert page.evaluate("document.body.scrollWidth<=innerWidth"),route
        if smoke:
            click("go:flows")
            page.get_by_text("<b>待处理</b>",exact=False).first.wait_for()
            click("go:home")
            click('newmem')
            page.locator('#body').fill('临时单元测试：月报优先展示成果')
            ok()
            click("go:memory")
            page.locator("#q").fill("分页样本")
            click("mp:2")
            click("mem:0")
            assert page.locator("#body").input_value()=="分页样本0"
            page.locator("#modal [data-a=close]").click()
            page.locator("#q").fill("月报")
            page.get_by_text("月报优先展示成果",exact=False).first.wait_for()
            page.locator("#q").fill("")
            click("mem:0")
            page.locator('#body').fill('临时单元测试：周报按主题分类')
            ok()
            page.get_by_text('周报按主题分类',exact=False).first.wait_for()
            click('mem:0')
            click('del')
            ok()
            click("go:assets")
            click('newasset')
            page.locator('#key').fill("sample")
            page.locator('#body').fill('工作流测试 <script>alert(1)</script>')
            ok()
            click("asset:0")
            click('del')
            ok()
            click('go:devices')
            click('rename')
            page.locator('#alias').fill('Lab')
            ok()
            click('register')
            ok()
            click("mode:light")
            click("go:sync")
            click("toggle")
            page.get_by_text('恢复自动同步').wait_for()
            click("toggle")
            click("go:memory")
            click("newshare")
            page.locator('#key').fill("handoff")
            page.locator('#body').fill("回归测试")
            ok()
            click('share:0')
            click('del')
            ok()
            click('go:home')
        page.set_viewport_size({"width":390,"height":844})
        for route in ("flows",'home','memory','skills','sync','devices','assets','updates','tokens'):
            page.evaluate("x=>location.hash=x",route)
            page.wait_for_timeout(125)
            assert page.evaluate("document.body.scrollWidth<=innerWidth"),(route,page.evaluate('document.body.scrollWidth'))
        print("desktop + mobile",port,"errors",errors,flush=True)
        browser.close()
        assert not errors
if __name__=="__main__":
    if sys.argv[1]=='live':check(18321)
    else:
        import dashboard as dash
        with tempfile.TemporaryDirectory() as td:
            dash.wk.HOME=Path(td)
            dash.CODEX=Path(td)/'.codex'
            dash.METER=dash.Meter(dash.CODEX)
            db=dash.wk.open_db()
            for i in range(26):dash.wk.save(db,"fixture","sample","待办","分页样本"+str(i))
            dash.flows.setup(db)
            dash.flows.start(db,dict(name="测试流程",steps=["<b>待处理</b>"]))
            dash.z.setcfg(db,"vault","fixture")
            dash.z.heartbeat(db)
            db.commit()
            db.close()
            server=dash.server(0)
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:check(server.server_port,True)
            finally:server.shutdown();server.server_close()
