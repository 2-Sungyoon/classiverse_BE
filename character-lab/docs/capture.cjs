// Run from character-lab with Node, playwright and Chromium already installed.
// Never contact an existing server, real reader file, or model endpoint.
const { chromium } = require('playwright')
const { spawn } = require('node:child_process')
const { once } = require('node:events')
const { join } = require('node:path')
const { mkdirSync } = require('node:fs')
const assert = require('node:assert/strict')
const dir = join(__dirname, 'screens')
mkdirSync(dir, {recursive:true})

async function run() {
  const server = spawn('python3', ['-u', '-c', [
    'import server, tempfile',
    'from pathlib import Path',
    'with tempfile.TemporaryDirectory() as d:',
    '    server.DB=Path(d)/"capture.sqlite"',
    '    app=server.ThreadingHTTPServer((server.HOST,0),server.Handler)',
    '    server.PORT=app.server_port',
    '    print(server.PORT)',
    '    app.serve_forever()'
  ].join('\n')], {cwd:join(__dirname,'..'),stdio:['ignore','pipe','inherit']})
  let browser
  try {
    const [data] = await Promise.race([once(server.stdout,'data'),once(server,'exit')])
    const origin = 'http://127.0.0.1:' + Number(data.toString().trim())
    browser = await chromium.launch({headless:true})
    const page = await browser.newPage({viewport:{width:1440,height:980}})
    const errors = []
    page.setDefaultTimeout(5500)
    page.on('pageerror', err => errors.push(err.message))
    page.on('response', res => {if (res.status()>=400) errors.push(res.status())})
    await page.route('**/*', r => new URL(r.request().url()).origin===origin ?
      r.continue() : r.abort())
    const el = s => page.locator(s)
    const click = s => el(s).click()
    const has = (s,t) => el(s).filter({hasText:t}).first().waitFor()
    async function shot(name) {
      await page.mouse.move(2,2)
      await page.evaluate(() => window.scrollTo(0,0))
      const size=await page.evaluate(() => [document.body.scrollWidth,innerWidth])
      assert.ok(size[0]<=size[1],name+' overflow '+size)
      await page.screenshot({path:join(dir,name+'.png'),fullPage:true,animations:'disabled'})
      console.log(name,await page.evaluate(()=>[innerWidth,document.body.scrollHeight]))
    }
    async function ask(text) {
      await el('form input').fill(text)
      await click('form button')
      await has('.you',text)
      await el('#why').waitFor()
    }
    await page.goto(origin)
    await has('h1','한 곡의 값')
    await shot('reader')
    await click('[data-c="0"]')
    await has('blockquote','한 달은 써먹을')
    await shot('elizabeth')
    await click('[data-c="1"]')
    await has('blockquote','빙리는')
    await ask('아까 왜 그렇게 말했어?')
    await has('.bubble','춤을 거절')
    await click('#why')
    await has('dialog','춤을 거절한 이유')
    await shot('trace')
    await click('#close')
    await click('[data-k="2"]')
    await has('blockquote','두 번째까지는')
    await shot('branch')
    await click('#next')
    await has('h1','모자를 든 남자')
    await ask('방금 네가 한 말 기억해?')
    await has('.bubble','두 번째까지는')
    await shot('recall')
    await click('[data-c="2"]')
    await has('blockquote','리지 말대로')
    assert.equal(await el('.bubble').count(),0)
    await click('#mode')
    await has('.chapter','가상 장면')
    await shot('alternate')
    await click('#edit')
    await el('#line').waitFor()
    await click('[data-c="1"]')
    await has('#flags','다아시 어미')
    await el('#reason').fill('변명하던 말끝이 흐려진 뒤 다음 대사에서 자기 실수를 인정한다.')
    await el('#keep').check()
    assert.ok(await el('#approve').isEnabled())
    await shot('studio')
    await click('#approve')
    await has('#outcome','승인 기록 완료')
    await el('#line').fill('그분이 춤을 거절했습니다.')
    await el('#reason').fill('춤을 거절한 사람은 다아시다. 거절의 주체가 바뀌어 보류한다.')
    await has('#flags','권유/거절 주체')
    assert.ok(await el('#approve').isDisabled())
    await shot('blocked')
    await click('#hold')
    await has('#outcome','보류 기록 완료')
    assert.ok((await el('#line').inputValue()).includes('품평'))
    await has('summary','검토 이력 2')
    await click('#lab')
    await has('#comparison','v4')
    await shot('experiment')
    await click('#read')
    await has('h1','모자를 든 남자')
    await page.setViewportSize({width:390,height:844})
    await shot('mobile')
    await click('#edit')
    await el('#line').waitFor()
    await shot('mobile-studio')
    assert.deepEqual(errors,[])
    console.log('UI checks passed')
  } finally {
    server.kill('SIGTERM')
    if(browser) await browser.close()
  }
}
run().catch(error=>{console.error(error);process.exitCode=1})
