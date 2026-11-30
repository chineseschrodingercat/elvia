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

function node(tag,attrs={},...children){return {tag,attrs,children:children.flat(Infinity).filter(child=>child!=null),append(...items){this.children.push(...items.flat(Infinity).filter(child=>child!=null));}};}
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
