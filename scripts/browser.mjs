// Runs against a disposable database, never the running user's workspace.
import assert from 'node:assert/strict'
import { mkdtemp, rm, mkdir } from 'node:fs/promises'
import { spawn } from 'node:child_process'
import { once } from 'node:events'
import { setTimeout as delay } from 'node:timers/promises'
import { resolve } from 'node:path'
import { chromium } from 'playwright-core'

const url = 'http://127.0.0.1:18040'
const live = process.argv.includes('--live')
await mkdir('.local', { recursive: true })
const temp = await mkdtemp(resolve('.local/browser-'))
const server = spawn('.venv/bin/python', ['-m', 'uvicorn', 'lens.app:app',
  '--port', '18040', '--host', '127.0.0.1', '--no-proxy-headers'], {
  env: { ...process.env, ...(live ? {} : { GEMINI_API_KEY: '' }), DATABASE_URL: 'sqlite:///' + temp + '/browser.db' },
  stdio: ['ignore', 'ignore', 'pipe'],
})
let browser
let logs = ''
server.stderr.on('data', chunk => { logs += chunk })
try {
  for (let i = 0; i < 100 && !logs.includes('Uvicorn running on'); i++) {
    if (server.exitCode !== null) break
    await delay(100)
  }
  assert.ok(logs.includes('Uvicorn running on'), logs || 'Test server unavailable')
  browser = await chromium.launch({ channel: 'chrome' })
  const page = await browser.newPage({ viewport: { width: 1440, height: 1024 }, reducedMotion: 'reduce' })
  const errors = []
  page.on('pageerror', e => errors.push(e.message))
  page.setDefaultTimeout(7000)
  const button = (name) => page.getByRole('button', { name, exact: true })
  const heading = (name) => page.getByRole('heading', { name, exact: true }).waitFor()
  const dialog = page.locator('dialog')
  await page.goto(url)
  await heading('INV-1048')
  await page.locator('.pair path').first().waitFor({state:'attached'})
  await page.screenshot({path:'.local/inbox.png'})
  await page.getByRole('button',{name:/Investigate with Gemini/}).click()
  await heading('Invoice investigation')
  assert.equal(await button('Run with Gemini').count(), live ? 1 : 0)
  await button('Back to invoice').click()
  await page.getByRole('switch', {name:'Differences only'}).click()
  assert.equal(await page.locator('.items tbody tr').count(), 2)
  await button('View original').click()
  await dialog.locator('img').waitFor()
  await page.keyboard.press('Escape')
  await button('Approve & post').click()
  const confirm = dialog.getByRole('button', {name:'Approve & post'})
  assert.ok(await confirm.isDisabled())
  await dialog.locator('textarea').fill('Synthetic amendment for browser test')
  await confirm.click()
  await heading('Approved after review')
  await button('Upload invoice').click()
  await dialog.locator('input[type=file]').setInputFiles('samples/INV-1037.png')
  await button('Check invoice').click()
  await heading('INV-1037')
  await heading('All checks passed')
  await button('Upload invoice').click()
  await dialog.getByText('Matching scan').click()
  await page.getByText(/Already in the inbox/).waitFor()
  await button('Accounting').click()
  await heading('Test accounting')
  assert.equal(await page.locator('.record').count(), 8)
  await button('Upload invoice').click()
  await dialog.getByText('Missing order number').click()
  await heading('Invoice investigation')
  await page.screenshot({path:'.local/case.png'})
  if (live) {
    await button('Run with Gemini').click()
    await page.locator('dialog .verdict').waitFor({timeout:100000})
    const outcome=await page.locator('dialog .verdict h3').innerText()
    console.log('Live browser outcome',outcome)
    assert.ok(await dialog.evaluate(el=>el.scrollWidth <= el.clientWidth))
    assert.ok(await page.locator('dialog .verdict h3').evaluate(el=>el.clientHeight < 65))
    await page.screenshot({path:'.local/live-case.png'})
    assert.notEqual(outcome,'Investigation stopped')
    await page.locator('dialog .trace details').first().locator('summary').click()
    await page.locator('dialog .facts code').first().waitFor()
    await button('Back to invoice').click()
    await page.reload()
    await page.getByRole('button',{name:/View investigation/}).waitFor()
    if(outcome==='Order identified'){
      await button('Confirm & post').click()
      const approval=dialog.getByRole('button',{name:'Approve & post'})
      assert.ok(await approval.isDisabled())
      await dialog.locator('textarea').fill('Verified synthetic reference')
      await approval.click()
      await heading('Approved after review')
    }
  } else {
    await button('Back to invoice').click()
    assert.equal(await button('Approve & post').count(),0)
  }
  await button('Evaluation').click()
  await heading('Document reading')
  await heading('Recorded cases')
  await page.screenshot({path:'.local/evaluation.png'})
  await page.getByRole('button',{name:/Missing PO/}).click()
  await heading('Recorded investigation')
  await page.locator('dialog .verdict').waitFor()
  assert.ok(await page.locator('dialog .verdict h3').evaluate(el=>el.clientHeight < 65))
  assert.ok(await dialog.evaluate(el=>el.scrollWidth <= el.clientWidth))
  await page.screenshot({path:'.local/recorded.png'})
  await page.setViewportSize({width:390,height:844})
  assert.ok(await dialog.evaluate(el=>el.scrollWidth <= el.clientWidth))
  await page.screenshot({path:'.local/recorded-phone.png'})
  await page.keyboard.press('Escape')
  assert.ok(await page.locator('.evaluation').evaluate(el=>el.scrollWidth <= el.clientWidth))
  await button('Invoices').click()
  await page.getByRole('button',{name:/Meridian Office/}).click()
  await heading('INV-1048')
  assert.ok(await page.locator('.scroll').evaluate(el=>el.scrollWidth <= el.clientWidth))
  await page.screenshot({path:'.local/phone.png'})
  assert.deepEqual(errors, [])
  console.log('Desktop and phone checks passed. Screenshots in .local/')
} finally {
  await browser?.close()
  if (server.exitCode === null) {
    const ended = once(server,'exit')
    server.kill('SIGTERM')
    await ended
  }
  await rm(temp,{recursive:true,force:true})
}
