import AxeBuilder from '@axe-core/playwright'
import { expect, test, type Page } from '@playwright/test'

const PAGES = ['paint', 'camera', 'control', 'stacking', 'line', 'limits']
const open = async (page: Page, p: string) => { await page.goto(`./#/${p}`); await expect(page.getByRole('heading', { level: 1 })).toBeVisible() }
const slide = (page: Page, name: string | RegExp, v: number) => page.getByRole('slider', { name }).fill(String(v))
const slow = { timeout: 60_000 }

test('planned speeds use less paint, and a new flow is worked out', async ({ page }) => {
  await open(page, 'paint')
  await expect(page.getByText(/% less paint/)).toBeVisible(slow)
  await expect(page.getByRole('region', { name: 'Results table' }).getByRole('row')).toHaveCount(4)
  await page.getByRole('button', { name: /One speed for the whole job/ }).click()
  await expect(page.getByRole('button', { name: /One speed for the whole job/ })).toHaveAttribute('aria-pressed', 'true')
  await slide(page, 'Paint flow', 6)
  await expect(page.getByText('Working it out')).toBeVisible()
  await expect(page.getByText('Working it out')).toBeHidden(slow)
  await expect(page.getByText(/% less paint/)).toBeVisible()
})

test('a turned part shows what the camera is worth', async ({ page }) => {
  await open(page, 'paint')
  await expect(page.getByText(/% less paint/)).toBeVisible(slow)
  await slide(page, 'Part turned on the belt', 10)
  await expect(page.getByRole('heading', { name: 'Why the camera matters' })).toBeVisible(slow)
})

test('a visitor can load their own STL, and a broken one is refused', async ({ page }) => {
  await open(page, 'paint')
  await expect(page.getByText(/% less paint/)).toBeVisible(slow)
  await page.getByLabel('STL file').setInputFiles({ name: 'bad.stl', mimeType: 'model/stl', buffer: Buffer.from('hello') })
  await expect(page.getByRole('alert')).toContainText('no usable surface')
  // a 200 x 300 x 60 mm wedge, in millimetres
  const v = [[0, 0, 0], [200, 0, 0], [200, 300, 0], [0, 300, 0], [40, 0, 60], [40, 300, 60]], f = [[0, 2, 1], [0, 3, 2], [0, 1, 4], [3, 5, 2], [1, 2, 5], [1, 5, 4], [0, 4, 5], [0, 5, 3]]
  const stl = 'solid w\n' + f.map((t) => `facet normal 0 0 0\nouter loop\n${t.map((i) => `vertex ${v[i].join(' ')}`).join('\n')}\nendloop\nendfacet`).join('\n') + '\nendsolid w'
  await page.getByLabel('STL file').setInputFiles({ name: 'wedge.stl', mimeType: 'model/stl', buffer: Buffer.from(stl) })
  await expect(page.getByRole('button', { name: 'Your part' })).toHaveAttribute('aria-pressed', 'true', slow)
  await expect(page.getByText('Working it out')).toBeHidden(slow)
  await expect(page.getByRole('region', { name: 'Results table' })).toBeVisible()
})

test('the camera finds a stem and plans the cut', async ({ page }) => {
  await open(page, 'camera')
  await page.getByRole('combobox', { name: /^Defect(?! in)/ }).selectOption('stem')
  await expect(page.getByText('Cut the stem, then look again')).toBeVisible(slow)
  await expect(page.getByText(/The arm can cut this stem off/)).toBeVisible()
  await page.getByRole('button', { name: 'Random part and defect' }).click()
  await expect(page.getByText(/The program is (right|wrong)/)).toBeVisible()
})

test('a fault stops the cell, and unsafe edits are caught', async ({ page }) => {
  await open(page, 'control')
  await expect(page.getByText('Fault: Guard door open')).toBeVisible(slow)
  await page.getByRole('button', { name: 'Drop one guard check' }).click()
  await expect(page.getByText(/No rule was broken/)).toBeVisible(slow)
  await page.getByRole('button', { name: 'Drop every guard check' }).click()
  await expect(page.getByLabel('Broken').first()).toBeVisible(slow)
  await page.getByLabel('Structured Text program').fill('PROGRAM Cell\nx := 1;\nEND_PROGRAM')
  await page.getByRole('button', { name: 'Check the program as it stands' }).click()
  await expect(page.getByRole('alert')).toContainText('Line 2')
  await page.getByRole('button', { name: 'Undo all changes' }).click()
  await page.getByRole('button', { name: 'Check the program as it stands' }).click()
  await expect(page.getByText(/No rule was broken/)).toBeVisible(slow)
})

test('a pallet warns when the arm is too weak', async ({ page }) => {
  await open(page, 'stacking')
  await expect(page.getByText(/needs a larger robot/)).toBeVisible()
  await page.getByRole('button', { name: 'Cone base' }).click()
  await expect(page.getByText(/needs a larger robot/)).toBeHidden()
})

test('the line shows what holds it back', async ({ page }) => {
  await open(page, 'line')
  await page.getByRole('button', { name: 'By hand' }).click()
  await expect(page.getByRole('main').getByRole('definition').filter({ hasText: /^Paint$/ })).toBeVisible(slow)
  await slide(page, 'Air movement', 40)
  await expect(page.getByText(/the plastic itself is what slows/)).toBeVisible(slow)
})

for (const p of PAGES) {
  test(`${p}: no accessibility faults, and it fits a phone`, async ({ page }) => {
    await open(page, p)
    if (p === 'paint') await expect(page.getByText(/% less paint/)).toBeVisible(slow)
    await page.waitForTimeout(1500)
    const r = await new AxeBuilder({ page }).withTags(['wcag2a', 'wcag2aa', 'wcag21aa']).analyze()
    expect(r.violations.map((v) => `${v.id}: ${v.nodes[0].target}`)).toEqual([])
    await page.setViewportSize({ width: 390, height: 844 })
    await expect.poll(() => page.evaluate(() => document.documentElement.scrollWidth - window.innerWidth)).toBeLessThanOrEqual(0)
  })
}
