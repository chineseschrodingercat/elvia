(() => {
  const labels={available:'Available for a contribution',in_progress:'Review in progress',awaiting_review:'Awaiting editorial review',awaiting_integration:'Accepted · awaiting integration'};
  let request;
  function catalog(){
    if(!request)request=fetch('/api/paper-availability',{credentials:'same-origin',cache:'no-store'}).then(async response=>{if(!response.ok)throw new Error('Availability unavailable');return (await response.json()).papers;});
    return request;
  }
  async function attach(node,caseId,compact=false){
    node.classList.add('paper-availability');
    if(compact)node.textContent='Checking contribution availability…';
    try{
      const result=(await catalog())[caseId];
      if(!result||!labels[result.status])throw new Error('No current availability');
      node.dataset.status=result.status;
      const message=document.createElement('p');message.textContent=compact?labels[result.status]:'Contribution availability: '+labels[result.status];message.setAttribute('role','status');
      if(compact){node.replaceChildren(message);return;}
      node.replaceChildren(message);
      const details=document.createElement('details');details.className='availability-details';
      const summary=document.createElement('summary');summary.textContent='Contribution details';
      const explanation=document.createElement('p');explanation.textContent=result.message;
      details.append(summary,explanation);
      if(result.available){
        const action=document.createElement('a');action.href='/contribute.html?'+new URLSearchParams({view:'compose',case:caseId});action.target='_blank';action.rel='noopener';action.className='paper-report-link';action.textContent='Submit a revision ↗';action.setAttribute('aria-label','Submit a revision (opens in a new tab)');
        const hint=document.createElement('p');hint.className='small';hint.textContent='Download the matching template and upload a PDF or LaTeX report. The form opens in a new tab; sign in or register to save your submission.';node.append(action);details.append(hint);
      }
      node.append(details);
    }catch{
      node.textContent='Availability could not be loaded. Open the contribution workspace to check before starting a report.';
      if(!compact){const retry=document.createElement('button');retry.type='button';retry.textContent='Check again';retry.addEventListener('click',()=>{request=null;attach(node,caseId);});node.append(retry);}
    }
  }
  function element(tag,text){
    const node=document.createElement(tag);
    node.textContent=text;
    return node;
  }
  function publishedUpdate(item){
    const entry=document.createElement('article');
    const date=new Date(item.decided).toLocaleDateString('en-US',{year:'numeric',month:'short',day:'numeric',timeZone:'UTC'});
    entry.append(element('strong',item.author),element('p',[item.version,date].filter(Boolean).join(' · ')),element('p',item.statement));
    if(item.url){
      const manuscript=element('a','View linked publication');
      manuscript.href=item.url;manuscript.rel='noopener noreferrer';entry.append(manuscript);
    }
    return entry;
  }
  async function showAuthorUpdates(node,caseId){
    const section=document.createElement('section');section.className='author-updates';section.id='author-updates';
    const compose=element('a','Submit an author update');
    compose.href='/contribute.html?'+new URLSearchParams({view:'author-update',case:caseId});
    section.append(compose);node.before(section);
    try{
      const response=await fetch('/api/author-updates/'+encodeURIComponent(caseId),{credentials:'omit',cache:'no-store'});
      if(!response.ok)throw new Error();
      const {updates}=await response.json();
      if(!updates.length)return;
      section.replaceChildren(element('h2','Author updates'),publishedUpdate(updates[0]));
      if(updates.length>1){
        const earlier=document.createElement('details');
        earlier.append(element('summary','Earlier author updates ('+(updates.length-1)+')'));
        for(const item of updates.slice(1))earlier.append(publishedUpdate(item));
        section.append(earlier);
      }
      section.append(compose);
    }catch{section.append(element('small','Author updates could not be loaded. Refresh to try again.'));}
  }
  window.ELVIA_PAPER_STATUS={attach,catalog};
  document.querySelectorAll('[data-paper-availability]').forEach(node=>{
    attach(node,node.dataset.paperAvailability);
    showAuthorUpdates(node,node.dataset.paperAvailability);
  });
})();
