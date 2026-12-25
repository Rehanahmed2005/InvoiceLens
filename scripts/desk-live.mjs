// Explicit opt-in. Synthetic, empty PostgreSQL desk and real Gemini + local Odoo.
// No mocked model turns, page routes, document fills or manually invented statuses.
import assert from 'node:assert/strict'
import {writeFile} from 'node:fs/promises'
import {chromium} from 'playwright-core'
const fallback=process.argv.includes('--fallback')
if (!fallback && !process.argv.includes('--live')) throw new Error('Use --live to opt in to free-tier synthetic requests.')
const url='http://127.0.0.1:8040'
const browser=await chromium.launch({channel:'chrome'})
const page=await browser.newPage({viewport:{width:1440,height:990},reducedMotion:'reduce'})
const errors=[]
page.on('pageerror',e=>errors.push(e.message))
const state=async()=> (await page.request.get(url+'/api/desk')).json()
const shot=name=>page.screenshot({path:'.local/desk-'+name+'.png'})
const button=name=>page.getByRole('button',{name,exact:true})
const choose=num=>page.locator('.entry').filter({hasText:num}).click()
const start=Date.now()
try {
  await page.goto(url)
  const initial=await state()
  if(!fallback) assert.equal(initial.gemini,true)
  if(fallback){
    const failed=initial.jobs.find(j=>j.doc?.number==='AP-193755' && j.status==='failed' && j.mode==='agent')
    assert.ok(failed,'This test needs a failed AP-193755 Gemini attempt.')
    await choose(failed.doc.number)
    await button('Run local checks').click()
    await page.getByRole('heading',{name:'Local checks'}).waitFor()
    await page.locator('.detail-head .status').filter({hasText:'Ready for review'}).waitFor()
    const current=(await state()).jobs.find(j=>j.id===failed.id)
    assert.equal(current.mode,'rules')
    assert.equal(current.decision.order,'PO-6270')
    assert.equal(current.previous.length,failed.previous.length+1)
    assert.equal(current.previous.at(-1).trace.outcome,'stopped')
    assert.ok(!current.proof && !current.trace)
    await shot('fallback')
    await writeFile('.local/browser-local-recovery.json',JSON.stringify({mode:'User-selected rules after Gemini stopped',
      status:current.status,decision:current.decision,earlier:current.previous.map(p=>p.summary),errors},null,2)+'\n')
    assert.deepEqual(errors,[])
    console.log(current.status,current.decision.order,current.previous.length)
  } else if(process.argv.includes('--recover')){
    const first=initial.jobs.find(j=>j.doc?.number==='AP-193755')
    const late=initial.jobs.find(j=>j.doc?.number==='AP-193122')
    assert.ok(first && late && late.mode==='agent' && first.mode==='agent')
    assert.ok(!initial.records.receipts.some(r=>r.id==='GR-48271'),'Late receipt already imported.')
    if(first.status==='failed'){
      await choose(first.doc.number)
      await button('Retry investigation').click()
      await page.locator('.entry').filter({hasText:'AP-193755'}).filter({hasNotText:'Check failed'}).waitFor()
    }
    await button('Import records').click()
    await page.locator('dialog input[type=file]').setInputFiles('samples/desk/acceptance.json')
    await page.locator('dialog form button').click()
    await page.getByText(/Records imported/).waitFor()
    await page.getByText(/0 in progress ·/).waitFor({timeout:300000})
    const after=await state()
    const results=after.jobs.filter(j=>[first.id,late.id].includes(j.id)).map(j=>({
      number:j.doc.number, status:j.status, summary:j.summary,previous:j.previous.map(p=>p.summary),report:j.trace}))
    assert.ok(results.find(r=>r.number===late.doc.number).previous.length>0)
    await writeFile('.local/browser-recovery.json',JSON.stringify({mode:'Scripted retry and late evidence',
      sandbox:after.sandbox, retried:first.status==='failed',results,errors},null,2)+'\n')
    await choose(first.doc.number)
    await shot('retry')
    console.log(results.map(r=>[r.number,r.status,r.summary]))
    assert.deepEqual(errors,[])
  } else {
    assert.equal(initial.jobs.length,0,'Use ./erp --fresh and restart ./start --desk')
    assert.equal(initial.records.vendors.length,0)
    await button('Investigate with Gemini').click()
    await page.locator('.entry').first().waitFor()
    // The server must keep working with no browser tab loaded.
    await page.reload()
    await page.locator('.entry').first().waitFor()
    await page.getByText(/0 in progress ·/).waitFor({timeout:410000})
    const investigated=await state()
    const elapsed_ms=Date.now()-start
    const report={mode:'Automated Chrome, PostgreSQL, Gemini, Odoo. Scripted approval.',sandbox:initial.sandbox,
      elapsed_ms, results:investigated.jobs.map(j=>({number:j.doc?.number,status:j.status,summary:j.summary,
        report:j.trace,decision:j.decision})), errors}
    await writeFile('.local/browser-live.json',JSON.stringify(report,null,2)+'\n')
    const ready=investigated.jobs.find(j=>j.status==='ready')
    if(ready) {
      await choose(ready.doc.number)
      const details=page.locator('.evidence-row summary').filter({hasText:'Delivery & service records'})
      if(await details.count()) await details.first().click()
      await shot('live')
      await button('Approve & post').click()
      await page.locator('textarea').fill('Authorised synthetic demo fixture. Automated browser integration test.')
      await button('Authorise bill').click()
      await page.locator('.detail-head .status').filter({hasText:'Posted'}).waitFor({timeout:60000})
      await button('New batch').click()
      await page.locator('dialog input[type=file]').setInputFiles('samples/desk/'+ready.file)
      await button('Start batch').click()
      await page.getByText(/1 already uploaded/).waitFor()
      const posted=await state()
      report.proof=posted.jobs.find(j=>j.id===ready.id).proof
      report.jobs_after_replay=posted.jobs.length
      assert.equal(posted.jobs.length,4)
      assert.equal(report.proof.state,'posted')
    }
    await choose('AP-193388')
    await shot('hold')
    await writeFile('.local/browser-live.json',JSON.stringify(report,null,2)+'\n')
    console.log(report.results.map(r=>[r.number,r.status,r.summary]),elapsed_ms,report.proof)
    assert.deepEqual(errors,[])
    assert.ok(ready)
    assert.ok(!investigated.jobs.filter(j=>['AP-193388','AP-193122'].includes(j.doc?.number)).some(j=>j.status==='ready'))
  }
} finally {await browser.close()}
