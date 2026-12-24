
const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
const fs=require('node:fs'),path=require('node:path'),assert=require('node:assert/strict');
const marker='<!-- codelab-visual-html:v1 -->';
const png='data:image/png;base64,iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aGEUAAAAASUVORK5CYII=';
const source=process.env.VISUAL_LECTURE_FILE?fs.readFileSync(process.env.VISUAL_LECTURE_FILE,'utf8'):'<!doctype html><html><head><style>.vl-card{color:red}</style></head><body><header class="vl-hero"><h2>Программное обеспечение и типы файлов</h2></header><section class="vl-section"><h2>Теория</h2><div class="vl-grid"><div class="vl-card vl-violet"><h3>Программы</h3><p>Управляют компьютером.</p></div><div class="vl-card vl-teal"><h3>Данные</h3><p>Файлы.</p></div></div></section></body></html>';
const attack='<div class="vl-card MuiButton-root" style="background:url(https://evil.invalid/css)" id="hostile" onclick="window.__owned=true">Безопасный текст</div><script>window.__owned=true</script><img src="https://evil.invalid/img" srcset="https://evil.invalid/srcset" onerror="window.__owned=true"><iframe src="https://evil.invalid/frame"></iframe><style>@import "https://evil.invalid/style";</style><svg onload="window.__owned=true"></svg><img src="data:image/svg+xml;base64,PHN2Zz4="><img src="data:image/png;base64,PHN2Zz4="><img src="'+png+'" alt="Растровое изображение" onload="window.__owned=true">';
(async()=>{
 const browser=await chromium.launch({executablePath:process.env.CHROME,headless:true});
 try {
  const page=await browser.newPage({viewport:{width:1440,height:900}}); page.setDefaultTimeout(20000);
  const origin='http://localhost:5173';let content='<p>Старый текст материала</p>';const writes=[],external=[],errors=[];
  const lecture=()=>({id:11,parent_id:null,title:'Материал тест',type:'theory',content,children:[],position:1,is_archived:false,description:''});
  const course={id:1,title:'Курс для регрессии',slug:'test',status:'draft',is_archived:false};
  await page.addInitScript(()=>localStorage.setItem('token','mock'));
  page.on('request',r=>{if(r.url().includes('evil.invalid'))external.push(r.url())});
  page.on('pageerror',e=>errors.push(e.message));page.on('dialog',d=>d.accept());
  await page.route('**/*',r=>{
    const req=r.request(),url=new URL(req.url()),p=url.pathname;
    if(url.origin!==origin)return r.abort();
    if(p==='/codelab'||p==='/'||p.startsWith('/assets/'))return r.fulfill({path:path.join(__dirname,'build',p.startsWith('/assets/')?p:'index.html')});
    const reply=(json,status=200)=>r.fulfill({json,status});
    if(p.endsWith('/auth/me'))return reply({id:1,email:'test@example.invalid',full_name:'Тест',role:'owner',effective_permissions:['*'],is_active:true});
    if(p.endsWith('/settings/notes-roles'))return reply({enabled_roles:['owner']});
    if(p.endsWith('/codelab/admin/courses'))return reply([course]);
    if(p.endsWith('/courses/1/tree'))return reply([lecture()]);
    if(p.endsWith('/courses/1/draft-status'))return reply({course_id:1,active_version_number:2,draft_version_number:3,has_unpublished_changes:true});
    if(p.endsWith('/courses/1/validation'))return reply({valid:true,errors:[],warnings:[]});
    if(p.endsWith('/items/11')){if(req.method()==='PUT'){const data=req.postDataJSON();writes.push({publish:url.searchParams.get('publish'),data});content=data.content;return reply(lecture());}return reply(lecture());}
    if(p.includes('unread'))return reply({count:0});return reply([]);
  });
  const dlg=()=>page.getByRole('dialog'),btn=t=>dlg().getByRole('button',{name:t,exact:true});
  const open=async()=>{await page.getByText('Материал тест',{exact:true}).click();await dlg().waitFor();};
  const upload=async(raw)=>dlg().getByLabel('Выбрать файл HTML-лекции').setInputFiles({name:'lecture.html',mimeType:'text/html',buffer:Buffer.from(raw)});
  await page.goto(origin+'/codelab'); await page.getByText('Курс для регрессии',{exact:true}).click();await open();
  const ordinary=dlg().locator('[contenteditable=true]').first();await ordinary.waitFor();assert.match(await ordinary.textContent(),/Старый текст материала/);
  await upload(source.replace('</body>',attack+'</body>'));
  const view=dlg().getByTestId('visual-lecture');await view.waitFor();assert.equal(await dlg().locator('[contenteditable=true]').count(),0);
  assert(await view.getByRole('heading',{name:'Программное обеспечение и типы файлов',exact:true}).isVisible());
  assert(await view.locator('.vl-hero').evaluate(el=>getComputedStyle(el).backgroundImage.startsWith('linear-gradient')));
  assert.equal(await view.locator('script,style,svg,iframe,[onclick],[onload],[onerror],[style],[id],.MuiButton-root,img[src^="https:"],img[src^="data:image/svg"]').count(),0);
  assert.equal(await view.locator('img[src^="data:image/png"]').count(),1);
  assert.equal(await page.evaluate(()=>window.__owned),undefined);assert.deepEqual(external,[]);
  for(const width of [320,768,1440]){
    await page.setViewportSize({width,height:900});
    const dim=await view.evaluate(e=>({w:e.clientWidth,s:e.scrollWidth}));
    assert(dim.s<=dim.w+2,JSON.stringify({width,...dim}));
  }
  await btn('Сохранить').click();await dlg().waitFor({state:'hidden'});
  assert.equal(writes.length,1);assert.equal(writes[0].publish,'false');assert(content.startsWith(marker));
  assert(!content.includes('evil.invalid')&&!content.includes('window.__owned')&&!content.includes('MuiButton-root'));
  const saved=content; await open();await view.waitFor();
  assert(await view.locator('.vl-hero').isVisible());assert.equal(await dlg().locator('[contenteditable=true]').count(),0);
  await btn('Сохранить').click();await dlg().waitFor({state:'hidden'});
  assert.equal(writes.length,2);assert.equal(writes[1].publish,'false');assert.equal(content,saved);
  await open();await view.waitFor();await btn('Перейти к обычному материалу').click();
  await ordinary.waitFor();assert.equal(await view.count(),0);await btn('Отмена').click();
  assert.equal(writes.length,2);assert.deepEqual(external,[]);assert.deepEqual(errors,[]);
  console.log('PASS HTML import, branded visual preview at 320/768/1440, malicious markup sanitized/no network, save/reopen/resave identical draft, legacy editor unchanged, cancel no writes.');
 }finally{await browser.close();}
})().catch(e=>{console.error(e);process.exit(1)});
