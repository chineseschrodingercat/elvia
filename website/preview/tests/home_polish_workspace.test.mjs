import test from 'node:test';
import assert from 'node:assert/strict';
import {readFile} from 'node:fs/promises';
import vm from 'node:vm';

const source=await readFile(new URL('../site/workspace.js',import.meta.url),'utf8');
const progressSource=await readFile(new URL('../site/application-progress.js',import.meta.url),'utf8');
const {applicationProgress}=await import('data:text/javascript;base64,'+Buffer.from(progressSource).toString('base64'));
const navSource=source.slice(source.indexOf('function nav()'),source.indexOf('function loginPage('));
const homeSource=source.slice(source.indexOf('function applicationStatus()'),source.indexOf('async function taskPage('));
const creditSource=source.slice(source.indexOf('async function creditPage('),source.indexOf('async function emailSettings('));

function node(tag,attrs={},...children){return {tag,attrs,children:children.flat(Infinity).filter(child=>child!=null),addEventListener(){},append(...items){this.children.push(...items.flat(Infinity).filter(child=>child!=null));}};}
function text(node){return typeof node==='object'?node.children.map(text).join(' '):String(node);}
function all(node,predicate){return (predicate(node)?[node]:[]).concat(...(node.children||[]).filter(child=>typeof child==='object').map(child=>all(child,predicate)));}
function context(role=null,application=null){
  const main=node('main');
  return {
    main,session:{user:role?{role}:null},me:{application},selectedCase:null,applicationProgress,fmt:value=>value,
    isStaff:()=>['admin','maintainer'].includes(role),
    el:node,p:(value,cls='')=>node('p',{class:cls},value),
    title:(value,description)=>main.append(node('h1',{},value),description?node('p',{},description):null),
    editorLink:(label,href)=>node('a',{href,target:'_blank'},label),
    link:(label,href,cls='text-link')=>node('a',{href,class:cls},label),
    button:(label,callback,primary=false)=>node('button',{callback,class:primary?'button button-primary':'button button-secondary'},label),
    status:value=>node('span',{class:'status-label'},value),quotaNote:()=>null,
    href:(query='')=>'/contribute.html'+(query?'?'+query:''),mainPageHref:()=>'/',
    api:async()=>({tasks:[]}),act:async callback=>callback(),reportStarter:()=>node('section'),authHref:mode=>'/?view='+mode+'#contributor-access',
  };
}

test('The workspace navigation removes Contribute and Approach for visitors and all account roles',()=>{
  for(const role of [null,'reviewer','admin','maintainer']){
    const ctx=context(role);let links;
    ctx.document={querySelector:()=>({replaceChildren(...items){links=items;}})};
    vm.runInNewContext(navSource+'\nnav();',ctx);
    const labels=links.map(text);
    assert.deepEqual(labels.slice(0,2),['Home','Atlas']);
    assert.ok(labels.includes('Contributors'));
    assert.ok(!labels.includes('Contribute'),role||'visitor');
    assert.ok(!labels.includes('Approach'),role||'visitor');
    assert.ok(!labels.some(label=>/sign in|register/i.test(label)));
    if(role){assert.ok(labels.includes(role==='reviewer'?'My work':'Manage'));assert.ok(labels.includes('Account'));}
  }
});

test('Visitors see a small contribution entry with registration and sign-in, without an empty assignment queue',async()=>{
  const ctx=context();
  await vm.runInNewContext(homeSource+'\nhomePage();',ctx);
  const anchors=all(ctx.main,n=>n.tag==='a');
  assert.ok(anchors.some(n=>text(n)==='Register to contribute'));
  assert.ok(anchors.some(n=>text(n)==='Sign in to continue'));
  assert.ok(!text(ctx.main).includes('Available questions'));
});

test('Visitor contribution choices keep eligibility at the action and link general guidance to the FAQ',async()=>{
  const ctx=context();
  await vm.runInNewContext(homeSource+'\nhomePage();',ctx);
  assert.match(text(ctx.main),/academic or research-institution email/i);
  const anchors=all(ctx.main,n=>n.tag==='a');
  assert.ok(anchors.some(n=>n.attrs.href==='/#faq-contribute'));
  assert.ok(anchors.some(n=>n.attrs.href==='/contribute.html?view=scope'));
  const shell=await readFile(new URL('../site/contribute.html',import.meta.url),'utf8');
  assert.doesNotMatch(shell,/data-visitor-notice|frozen|Sign in again/);
  assert.match(shell,/href="\/#faq"/);
});

test('Signed-in reviewers can start an analysis and use the appropriate reviewer action',async()=>{
  for(const status of [null,'pending','approved']){
    const ctx=context('reviewer',status?{status}:null);
    await vm.runInNewContext(homeSource+'\nhomePage();',ctx);
    const tracks=all(ctx.main,n=>n.attrs?.class==='track-options')[0];
    const actions=all(tracks,n=>n.tag==='button'||n.tag==='a').map(text);
    assert.deepEqual(actions,['Open first-report form',status==='approved'?'See available questions':status==='pending'?'Browse the Atlas':'Apply for reviewer access']);
    assert.ok(!/register or sign in|You are welcome to explore|Back to main page/i.test(text(ctx.main)));
    if(status==='pending')assert.ok(text(ctx.main).includes('Your application has been submitted.'));
  }
});

test('Signed-in management keeps contribution actions and useful account status',async()=>{
  for(const role of ['admin','maintainer']){
    const ctx=context(role);
    await vm.runInNewContext(homeSource+'\nhomePage();',ctx);
    const tracks=all(ctx.main,n=>n.attrs?.class==='track-options')[0];
    assert.deepEqual(all(tracks,n=>n.tag==='button'||n.tag==='a').map(text),['Open first-report form','See available questions']);
    assert.ok(text(ctx.main).includes('Your management workspace is ready.'));
    assert.ok(!/register or sign in|You are welcome to explore|Back to main page/i.test(text(ctx.main)));
  }
});

test('An accessible private acknowledgement does not ask its signed-in contributor to sign in',async()=>{
  const ctx=context('reviewer');
  ctx.api=async()=>({name:'Synthetic Contributor',roles:['Analysis'],title:'Synthetic record',scope:'Fixture only',id:'fixture',revision:1,accepted:0,issuer:'ELVIA',status:'Accepted',public:false});
  ctx.fmt=()=>'<fixture date>';
  ctx.location={href:'http://127.0.0.1:8797/contribute.html?credit=fixture'};
  ctx.window={print(){}};ctx.copy=()=>{};
  await vm.runInNewContext(creditSource+"\ncreditPage('fixture');",ctx);
  assert.ok(text(ctx.main).includes('This record is private'));
  assert.ok(!/Sign in with the contributing account/i.test(text(ctx.main)));
});

test('Contribution entry surfaces direct author-revision routes with and without a selected case', async () => {
  const visitor = context();
  await vm.runInNewContext(homeSource + '\nhomePage();', visitor);
  assert.ok(all(visitor.main, n => n.tag === 'a').some(n => n.attrs.href === '/#author-contribution'));

  const member = context('reviewer');
  member.selectedCase = {caseId: 'fixture-paper', title: 'Synthetic title', caseUrl: '/atlas/cases/fixture-paper.html'};
  member.href = (query = '') => '/contribute.html?' + (query ? query + '&' : '') + 'case=fixture-paper';
  await vm.runInNewContext(homeSource + '\nhomePage();', member);
  const authorLink = all(member.main, n => n.tag === 'a').find(n => n.attrs.href === '/contribute.html?view=author-update&case=fixture-paper');
  assert.ok(authorLink, 'selected-case workspace should offer a direct author-revision link');
  assert.match(text(authorLink), /Submit an author revision/i);
});

test('Report starter prevents orphan external-arrow wrapping and moderation queue highlights changes against published edition', async () => {
  const starterCode = source.slice(source.indexOf('function reportStarter('), source.indexOf('function newPasswordHint('));
  const starterCtx = context();
  const starterNode = vm.runInNewContext(starterCode + '\nreportStarter();', starterCtx);
  const starterLink = all(starterNode, n => n.tag === 'a')[0];
  assert.ok(text(starterLink).includes('\u00a0↗'), 'arrow must be bound with a non-breaking space');

  const queueCode = source.slice(source.indexOf('async function authorUpdateQueue('), source.indexOf('async function adminPage('));
  const adminCtx = context('maintainer');
  adminCtx.field = (name, label, type = 'text', value = '') => {
    const input = node(type === 'textarea' ? 'textarea' : type === 'select' ? 'select' : 'input', {name, value});
    input.value = value; input.closest = () => ({});
    return node('div', {class: 'field'}, node('label', {}, label), input);
  };
  adminCtx.check = (name, label) => node('label', {}, node('input', {type: 'checkbox', name}), label);
  adminCtx.formData = () => ({});
  adminCtx.navigate = () => {};
  adminCtx.api = async () => ({
    names: [],
    pending: [
      {
        id: 'au_link', case_id: 'case-1', title: 'First Paper', author: 'A. Author',
        account_name: 'A. Author', email: 'a@example.edu', identity_status: 'verified',
        paper_url: 'https://example.org/p1', created: '2026-11-30T00:00:00Z',
        version: 'v3', url: 'https://arxiv.org/abs/2505.00000v3', statement: 'Same statement.',
        previous_assessment: 'No issue found',
        published: {edition: 1, version: 'v3', url: '', statement: 'Same statement.'},
      },
      {
        id: 'au_text', case_id: 'case-2', title: 'Second Paper', author: 'B. Author',
        account_name: 'B. Author', email: 'b@example.edu', identity_status: 'verified',
        paper_url: 'https://example.org/p2', created: '2026-11-30T01:00:00Z',
        version: 'v4', url: '', statement: 'Updated paragraph.',
        previous_assessment: 'Minor',
        published: {edition: 2, version: 'v3', url: '', statement: 'Original paragraph.'},
      },
    ],
  });
  Object.defineProperty(Object.prototype, 'elements', {
    configurable: true,
    get() { return new Proxy({}, {get: () => ({rows: 0, maxLength: 0, value: '', checked: false, setCustomValidity() {}, reportValidity() {}})}); },
  });
  try {
    await vm.runInNewContext(queueCode + '\nauthorUpdateQueue();', adminCtx);
  } finally {
    delete Object.prototype.elements;
  }
  const entries = all(adminCtx.main, n => n.tag === 'details' && String(n.attrs?.class || '').includes('author-queue-entry'));
  assert.equal(entries.length, 2, 'pending author items render as collapsible details cards');
  assert.equal(entries[0].attrs.open, true, 'first queue card opens by default');
  assert.ok(!entries[1].attrs.open, 'subsequent queue cards start collapsed');
  assert.match(text(entries[0]), /Statement unchanged from published edition 1/i);
  assert.match(text(entries[0]), /Added manuscript link/i);
  assert.match(text(entries[1]), /Original paragraph\./);
  assert.match(text(entries[1]), /Updated paragraph\./);
});
