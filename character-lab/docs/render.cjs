// Print the editable, offline design guide with the same type and screenshots.
const {chromium} = require('playwright')
const {pathToFileURL} = require('node:url')
const {join} = require('node:path')
async function render() {
  const browser = await chromium.launch({headless:true})
  try {
    const page = await browser.newPage({viewport:{width:1440,height:900}})
    await page.goto(pathToFileURL(join(__dirname,'guide.html')).href)
    await page.emulateMedia({media:'print'})
    await page.evaluate(()=>document.fonts.ready)
    const gaps = await page.locator('section').evaluateAll(pages=>pages.map(p=>
      Math.floor(p.querySelector('footer').getBoundingClientRect().top-
        p.querySelector('footer').previousElementSibling.getBoundingClientRect().bottom)))
    console.log('Clearance before each footer',gaps)
    for (const name of ['overview','architecture','persona','branching','studio','case','memory',
                         'quality','evidence','lineage','reviews','korean','calendar','operations']) {
      await page.locator('#'+name).screenshot({path:join(__dirname,name+'.png')})
    }
    await page.pdf({path:join(__dirname,'CLASSIVERSE.pdf'),printBackground:true,preferCSSPageSize:true,tagged:true,outline:true})
  } finally {await browser.close()}
}
render().catch(e=>{console.error(e);process.exitCode=1})
