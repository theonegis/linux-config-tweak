const assert = require('node:assert/strict');
const { mkdtemp, readFile, rm } = require('node:fs/promises');
const { tmpdir } = require('node:os');
const { join } = require('node:path');
const { chromium } = require(process.env.PLAYWRIGHT_MODULE || 'playwright');

async function test() {
  const origin = process.env.JITWORD_URL || 'http://127.0.0.1:1234';
  const downloads = await mkdtemp(join(tmpdir(), 'jitword-downloads-'));
  const browser = await chromium.launch({ executablePath: process.env.CHROME_BIN });
  try {
    const context = await browser.newContext({ acceptDownloads: true, serviceWorkers: 'block' });
    const externalRequests = [];
    const pageErrors = [];
    await context.route('**/*', route => {
      if (new URL(route.request().url()).origin === origin) return route.continue();
      externalRequests.push(route.request().url());
      return route.abort();
    });
    await context.routeWebSocket('**/*', route => {
      externalRequests.push(route.url());
      return route.close();
    });
    const page = await context.newPage();
    page.setDefaultTimeout(8000);
    page.on('pageerror', error => pageErrors.push(error.message));
    const browserErrors = [];
    page.on('console', message => {
      if (message.type() === 'error') browserErrors.push(message.text());
    });
    await page.goto(origin);
    const sidebarToggle = page.getByRole('button', { name: '最近文档', exact: true });
    assert.equal(await sidebarToggle.count(), 1, 'The app must expose a recent documents toggle');
    const sidebar = page.locator('.sidebar');
    await sidebar.waitFor();
    const expandedEditor = await page.locator('#editor-host').boundingBox();
    await sidebarToggle.click();
    await sidebar.waitFor({ state: 'hidden' });
    assert.equal(await sidebarToggle.getAttribute('aria-expanded'), 'false');
    const fullEditor = await page.locator('#editor-host').boundingBox();
    assert.ok(fullEditor.width > expandedEditor.width);
    await page.reload();
    await sidebarToggle.waitFor();
    assert.equal(await sidebarToggle.getAttribute('aria-expanded'), 'false');
    await sidebarToggle.click();
    await sidebar.waitFor();
    await page.getByRole('button', { name: '新建', exact: true }).waitFor();
    const editor = page.locator('.ProseMirror[contenteditable=true]').first();
    await editor.click();
    await page.keyboard.insertText('本机文档编辑测试');
    await page.getByRole('status').getByText('草稿已保存').waitFor();
    if (process.env.JITWORD_SCREENSHOT) await page.screenshot({ path: process.env.JITWORD_SCREENSHOT });
    const anotherWindow = await context.newPage();
    await anotherWindow.goto(origin);
    await anotherWindow.getByRole('status').getByText('另一个窗口正在编辑').waitFor();
    await anotherWindow.close();
    await page.reload();
    await editor.getByText('本机文档编辑测试').waitFor();

    const exportMenu = page.locator('#export');
    await exportMenu.locator('summary').click();
    const download = page.waitForEvent('download').then(result => ({ result }), error => ({ error }));
    let docx;
    try {
      await exportMenu.getByRole('button', { name: '导出 DOCX', exact: true }).click();
      const { result, error } = await download;
      if (error) throw error;
      docx = result;
    } catch (error) {
      const status = await page.locator('#status').textContent();
      throw new Error(`${status}\n${browserErrors.map(message => message.slice(0, 300)).join('\n')}`, { cause: error });
    }
    const fixture = join(downloads, docx.suggestedFilename());
    await docx.saveAs(fixture);
    assert.equal((await readFile(fixture)).subarray(0, 4).toString('hex'), '504b0304');

    await page.getByRole('button', { name: '新建', exact: true }).click();
    await page.getByRole('textbox', { name: '文档名称' }).fill('另一份本地草稿');
    await editor.click();
    await page.keyboard.press('Control+z');
    assert.equal(await editor.getByText('本机文档编辑测试').count(), 0);
    await page.keyboard.insertText('另一份本地草稿');
    await editor.getByText('另一份本地草稿').waitFor();
    await page.getByRole('status').getByText('草稿已保存').waitFor();

    await page.locator('input[type=file]').setInputFiles(fixture);
    await editor.getByText('本机文档编辑测试').waitFor();
    await page.getByRole('status').getByText('已打开本地文件').waitFor();
    await page.locator('input[type=file]').setInputFiles({
      name: 'broken.docx',
      mimeType: 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
      buffer: Buffer.from('Invalid DOCX'),
    });
    await page.getByRole('status').getByText(/打开失败/).waitFor();
    await editor.getByText('本机文档编辑测试').waitFor();

    const recent = page.getByRole('navigation', { name: '最近文档' });
    await recent.getByRole('button', { name: /另一份本地草稿/ }).click();
    await editor.getByText('另一份本地草稿').waitFor();
    await page.evaluate(async () => {
      const directory = await navigator.storage.getDirectory();
      const handle = await directory.getFileHandle('writeback.docx', { create: true });
      window.showSaveFilePicker = async () => handle;
    });
    await page.getByRole('button', { name: '保存', exact: true }).click();
    await page.getByRole('status').getByText('已保存到磁盘 · writeback.docx').waitFor();
    await page.reload();
    await editor.getByText('另一份本地草稿').waitFor();
    await editor.click();
    await page.keyboard.insertText('已写回');
    await page.keyboard.press('Control+s');
    await page.getByRole('status').getByText('已保存到磁盘 · writeback.docx').waitFor();
    const written = await page.evaluate(async () => {
      const directory = await navigator.storage.getDirectory();
      const handle = await directory.getFileHandle('writeback.docx');
      const file = await handle.getFile();
      return Array.from(new Uint8Array(await file.slice(0, 4).arrayBuffer()));
    });
    assert.deepEqual(written, [0x50, 0x4b, 0x03, 0x04]);
    assert.deepEqual(externalRequests, []);
    assert.deepEqual(pageErrors, []);
    console.log('Passed: persistent sidebar toggle, offline editing, window lock, draft recovery, DOCX round trip, isolated undo, failed import recovery, recent docs and file-handle write-back.');
  } finally {
    await browser.close();
    await rm(downloads, { recursive: true, force: true });
  }
}

test().catch(error => {
  console.error(error);
  process.exitCode = 1;
});
