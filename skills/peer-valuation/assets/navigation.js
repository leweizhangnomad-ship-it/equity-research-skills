const byId = id => document.getElementById(id);
const s = JSON.parse(byId('snapshot').textContent);
const trees = JSON.parse(byId('taxonomy').textContent);
const target = s.companies.find(row => row.id === s.target);
const selected = Object.keys(target.memberships);
let market = s.market;
const remember = {};
function el(tag,text,cls) {
  const node=document.createElement(tag);
  if(text) node.textContent=text;
  if(cls) node.className=cls;
  return node;
}
function label(n){return n.name.split(' · ')[0].replace(/[ⅠⅡⅢⅣ]+$/u,'');}
function draw(){
  const table=trees[market], nodes=table.nodes, kids=new Map(), paths=new Map();
  for(const [code,n] of Object.entries(nodes)){
    if(!kids.has(n.parent))kids.set(n.parent,[]);
    kids.get(n.parent).push(code);
    const path=[]; let cursor=code;
    while(cursor){path.unshift(cursor);cursor=nodes[cursor].parent;}
    paths.set(code,path);
  }
  const marked=market===s.market?selected:[];
  const roots=kids.get(null), needle=byId('search').value.trim().toLowerCase();
  const visible=new Set();
  for(const [code,path] of paths){
    if(kids.has(code))continue;
    if(!needle||path.some(id=>nodes[id].name.toLowerCase().includes(needle)||id===needle)){
      path.forEach(id=>visible.add(id));
    }
  }
  const rootChoices=roots.filter(id=>visible.has(id));
  const preferred=remember[market]||(marked.length?paths.get(marked[0])[0]:roots[0]);
  const root=rootChoices.includes(preferred)?preferred:rootChoices[0];
  const list=byId('tree-list'), panel=byId('branch');
  list.replaceChildren();panel.replaceChildren();
  document.querySelectorAll('[data-market]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.market===market));
  for(const id of rootChoices){
    const b=el('button',label(nodes[id]));b.type='button';b.setAttribute('aria-pressed',id===root);
    b.onclick=()=>{remember[market]=id;draw();list.querySelector('[aria-pressed="true"]')?.focus({preventScroll:true});};
    list.append(b);
  }
  const ref=byId('tree-ref');ref.replaceChildren(document.createTextNode(table.version+' · '));
  const source=el('a','分类标准与编号');source.href=table.directory;source.target='_blank';source.rel='noreferrer';ref.append(source);
  if(!root){panel.append(el('p','没有匹配的行业'));return;}
  panel.append(el('h3',label(nodes[root])),el('p',nodes[root].scope));
  const markedPath=new Set(marked.flatMap(c=>paths.get(c)));
  function branch(id){
    const n=nodes[id], children=kids.get(id);
    if(!children){
      const item=el('div',null,'leaf');
      if(marked.includes(id)){
        item.classList.add('target');const a=el('a','查看评分 →');a.href='#score-'+id;item.append(a);
      }
      item.append(el('strong',label(n)),el('small',n.scope));return item;
    }
    if(children.length===1 && label(nodes[children[0]])===label(n))return branch(children[0]);
    const part=el('details',null,'twig');part.open=Boolean(needle)||markedPath.has(id)||id===kids.get(root)[0];
    part.append(el('summary',label(n)));
    for(const child of children)if(visible.has(child))part.append(branch(child));
    return part;
  }
  for(const child of kids.get(root))if(visible.has(child))panel.append(branch(child));
}
function page(){
  const id=location.hash.slice(1), tree=id==='industries';
  byId('industries').hidden=!tree;byId('scores').hidden=tree;
  for(const [name,on] of [['tree-tab',tree],['score-tab',!tree]]){
    if(on)byId(name).setAttribute('aria-current','page');else byId(name).removeAttribute('aria-current');
  }
  if(tree)draw();
  if(id.startsWith('score-')&&byId(id))byId(id).scrollIntoView();else window.scrollTo(0,0);
}
byId('search').oninput=draw;
for(const b of document.querySelectorAll('[data-market]'))b.onclick=()=>{market=b.dataset.market;byId('search').value='';draw();};
window.addEventListener('beforeprint',draw);
window.addEventListener('hashchange',page);page();
