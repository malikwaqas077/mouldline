// Record the captioned walkthrough from the running app (Playwright stills joined with ffmpeg).
// Run from frontend/: PW_CHROME=/usr/bin/google-chrome node ../scripts/record_demo.mjs <base-url> <out.mp4>
import { execFileSync } from 'node:child_process'
import { mkdirSync, rmSync, writeFileSync } from 'node:fs'
import { createRequire } from 'node:module'
import { dirname, join, resolve } from 'node:path'
const { chromium } = createRequire(process.cwd() + '/')('@playwright/test')

const base = process.argv[2] ?? 'http://127.0.0.1:8520/mouldline/'
const out = resolve(process.argv[3] ?? 'MouldLine_Demo_Waqas_Ahmad.mp4')
const tmp = join(dirname(out), '_video_tmp')
rmSync(tmp, { recursive: true, force: true })
mkdirSync(tmp, { recursive: true })

const CAP = `([kind, title, sub]) => {
  let el = document.getElementById('cr-cap');
  if (!el) { el = document.createElement('div'); el.id = 'cr-cap'; document.body.appendChild(el); }
  if (kind === 'none') { el.style.display = 'none'; return; }
  if (kind === 'card') {
    el.style.cssText = 'display:flex;position:fixed;inset:0;z-index:99999;background:linear-gradient(135deg,#23262b,#4a2a1c 60%,#a93c0c);color:#fff;flex-direction:column;align-items:center;justify-content:center;text-align:center;padding:60px;font-family:Inter Variable,Inter,sans-serif';
    el.innerHTML = '<div style="font-family:Archivo Variable,sans-serif;font-size:56px;font-weight:700;margin-bottom:22px">' + title + '</div><div style="font-size:25px;line-height:1.5;max-width:1150px;opacity:.94">' + sub + '</div>';
  } else {
    el.style.cssText = 'display:block;position:fixed;left:50%;bottom:22px;transform:translateX(-50%);z-index:99999;width:1180px;background:rgba(35,38,43,.96);color:#fff;padding:16px 26px;border-radius:14px;font-family:Inter Variable,Inter,sans-serif;box-shadow:0 10px 30px rgba(0,0,0,.35)';
    el.innerHTML = '<div style="font-size:17px;font-weight:600;color:#ffb27a;margin-bottom:6px">' + title + '</div><div style="font-size:21px;line-height:1.45">' + sub + '</div>';
  }
}`

const browser = await chromium.launch({ executablePath: process.env.PW_CHROME, args: ['--lang=en-GB', '--use-angle=swiftshader', '--enable-unsafe-swiftshader'], env: { ...process.env, LANGUAGE: 'en_GB', LANG: 'en_GB.UTF-8' } })
const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1.5, locale: 'en-GB' })
const frames = []
async function snap(kind, title, sub, hold) {
  await page.evaluate(`(${CAP})(${JSON.stringify([kind, title, sub])})`)
  await page.waitForTimeout(500)
  const p = join(tmp, `f${String(frames.length).padStart(3, '0')}.png`)
  await page.screenshot({ path: p })
  await page.evaluate(`(${CAP})(["none"])`)
  frames.push([p, hold])
}
const scrollTo = async (y) => { await page.evaluate((v) => window.scrollTo(0, v), y); await page.waitForTimeout(700) }

const see = async (loc, y = 90) => { await loc.evaluate((e, o) => window.scrollTo(0, e.getBoundingClientRect().top + window.scrollY - o), y); await page.waitForTimeout(700) }

const go = async (hash) => { await page.goto(base + hash); await page.waitForTimeout(900); await page.evaluate(() => window.scrollTo(0, 0)) }
const slide = (name, v) => page.getByRole('slider', { name }).fill(String(v))
const settle = async () => { await page.waitForTimeout(700); await page.getByText('Working it out').waitFor({ state: 'hidden', timeout: 90000 }) }
/** Film a moving picture: `sec` seconds of video covering `from` to `to` on its time slider. */
async function film(slider, title, sub, sec, from, to) {
  const at = page.getByRole('slider', { name: slider }), stop = page.getByRole('button', { name: 'Pause' })
  if (await stop.count()) await stop.click()
  await page.evaluate(`(${CAP})(${JSON.stringify(['bar', title, sub])})`)
  for (let i = 0, n = Math.round(sec * 6); i < n; i++) {
    await at.fill((from + ((to - from) * i) / (n - 1)).toFixed(1)); await page.waitForTimeout(160)
    const p = join(tmp, `f${String(frames.length).padStart(3, '0')}.png`)
    await page.screenshot({ path: p }); frames.push([p, 1 / 6])
  }
  await page.evaluate(`(${CAP})(["none"])`)
}
const ml = async (part) => (await (await page.request.post(base + 'api/paint', { data: { part }, timeout: 90000 })).json()).methods.map((m) => Math.round(m.paint_ml))
const foot = await ml('foot')

await go('#/paint'); await page.getByText(/% less paint/).waitFor({ timeout: 90000 })
await snap('card', 'MouldLine', 'Automating the work after the mould: painting, cooling, stemming and sorting<br><br><span style="font-size:21px">A self-initiated demo by <b>Waqas Ahmad</b> for the University of Salford and Heyside Group KTP, ref 1225-502739649<br>Everything is simulated. The part shapes are my own, not Heyside products.</span>', 7)
await see(page.getByRole('heading', { name: 'Paint cell' }), 20)
await film('Time in the paint cycle', 'A UR10e sprays a barrier foot', 'Blue is too thin, orange is right, dark red is too thick. The arm keeps to its real torque and speed limits.', 19, 0, 21)
await go('#/paint'); await page.getByText(/% less paint/).waitFor({ timeout: 90000 })
await snap('bar', `${foot[0]} ml down to ${foot[2]} ml`, `The program works out how fast the gun should move at every point. Simply using one speed per pass already reaches ${foot[1]} ml, so I would start there.`, 10)
await slide('Part turned on the belt', 12); await settle(); await page.getByRole('heading', { name: 'Why the camera matters' }).waitFor({ timeout: 90000 })
await see(page.getByRole('heading', { name: 'Why the camera matters' }), 300)
await snap('bar', 'Parts never lie quite straight', 'With the camera, the robot moves its path to match. Without it, part of the surface is missed.', 8)
await go('#/camera'); await page.getByText(/The program is/).waitFor()
await snap('bar', 'The camera needs no training', 'It compares what it sees with the drawing. A new product needs only its drawing.', 8)
await page.getByRole('combobox', { name: /^Defect(?! in)/ }).selectOption('stem'); await page.getByText('Cut the stem, then look again').waitFor(); await page.getByRole('button', { name: 'Difference' }).click()
await snap('bar', 'A stem left on the part', 'Orange is higher than the drawing. The program finds the stem and plans a cut that the arm can reach.', 9)
await see(page.getByRole('heading', { name: /new pictures/ }), 40)
await snap('bar', '2,000 new pictures, 3 false rejects in 798 good parts', 'The right product was named every time. The defects it missed were nearly all small ones.', 9)
await go('#/control'); await page.getByText('Fault: Guard door open').waitFor({ timeout: 60000 })
await film('Time in the run', 'The cell runs from a PLC program', 'Structured Text, scanned every 50 ms. When the guard door opens, everything stops until a person resets it.', 14, 30, 62)
await page.getByRole('button', { name: 'Drop every guard check' }).click(); await page.getByLabel('Broken').first().waitFor({ timeout: 60000 })
await see(page.getByRole('heading', { name: 'Does it keep the rules?' }), 90)
await snap('bar', 'Try to break it', 'Edit the program and check it against eight rules. Here every guard check was removed, and the checker finds it.', 9)
await go('#/stacking'); await page.waitForTimeout(1500)
await snap('bar', 'Stacking on a pallet', 'Layers that lock together, with weight and tipping checks. It also warns when the part is too heavy for the arm.', 8)
await go('#/line'); await page.getByText('Parts made').waitFor(); await page.getByRole('button', { name: 'Two more machines' }).click(); await page.waitForTimeout(2500)
await snap('bar', 'What the whole line makes', 'Cooling, painting, drying and stacking in one shift model. The times are guesses, to be replaced with a stopwatch.', 9)
await go('#/limits')
await snap('bar', 'What is real, and what must be measured first', 'The spray settings need one test plate. Paint type and explosion risk come before the choice of robot.', 9)
await snap('card', 'github.com/malikwaqas077/mouldline', 'Python, MuJoCo, SciPy, IEC 61131-3 Structured Text, FastAPI, React, Three.js<br>pytest, Playwright, Docker, CI<br><br><span style="font-size:21px">Live: waqas-thinkcentre-m91p.tail92ae0.ts.net/mouldline<br><br>Waqas Ahmad</span>', 6)
await browser.close()

const list = frames.map(([p, d]) => `file '${p}'\nduration ${d}`).join('\n') + `\nfile '${frames.at(-1)[0]}'\n`
writeFileSync(join(tmp, 'list.txt'), list)
execFileSync('ffmpeg', ['-y', '-loglevel', 'error', '-f', 'concat', '-safe', '0', '-i', join(tmp, 'list.txt'),
  '-vf', 'scale=1920:1200:flags=lanczos,format=yuv420p', '-r', '25', '-c:v', 'libx264', '-crf', '20', '-movflags', '+faststart', out])
rmSync(tmp, { recursive: true, force: true })
console.log('wrote', out, frames.reduce((a, [, d]) => a + d, 0), 's')
