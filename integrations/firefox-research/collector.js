/* Selected, rendered link references only. No fetching or hidden page expansion. */
function ggCollectLinks(options) {
  "use strict";
  const opt=options||{}, mode=opt.mode||"VIEWPORT";
  if(!["VIEWPORT","SELECTION","REGION"].includes(mode)) throw new Error("Välj ett sidområde.");
  const nodeBudget=Math.min(5000,Math.max(1,Math.floor(Number(opt.nodeBudget)||5000)));
  const linkBudget=Math.min(512,Math.max(1,Math.floor(Number(opt.linkBudget)||256)));
  let root=document.body, range=null;
  if(mode==="SELECTION") {
    const selection=window.getSelection();
    if(!selection || selection.rangeCount!==1 || selection.isCollapsed) throw new Error("Markera sidområdet först.");
    range=selection.getRangeAt(0);root=range.commonAncestorContainer;
    if(root.nodeType!==1)root=root.parentElement;
  } else if(mode==="REGION") {
    if(typeof opt.selector!=="string" || !opt.selector.trim() || opt.selector.length>200)throw new Error("Ange ett avgränsat CSS-område.");
    root=document.querySelector(opt.selector);
    if(!root)throw new Error("Sidområdet hittades inte.");
  }
  if(!root)throw new Error("Sidan saknar ett läsbart område.");
  const links=[], elements=[], walker=document.createTreeWalker(root,NodeFilter.SHOW_ELEMENT);
  let examined=0,truncated=false,dynamic=false,current=root;
  while(current) {
    if(examined>=nodeBudget){truncated=true;break;}examined++;
    dynamic=dynamic || current.matches('[aria-busy="true"],[role="feed"],[aria-rowcount]');
    if(current.tagName==="A" && current.hasAttribute("href")) {
      const rect=current.getBoundingClientRect(), style=getComputedStyle(current);
      const visible=rect.width>0 && rect.height>0 && style.display!=="none" && style.visibility!=="hidden";
      const inViewport=rect.bottom>0 && rect.right>0 && rect.top<innerHeight && rect.left<innerWidth;
      if(visible && (mode!=="VIEWPORT" || inViewport) && (!range || range.intersectsNode(current))) {
        try {
          const url=new URL(current.getAttribute("href"),document.baseURI);
          if(["http:","https:"].includes(url.protocol)) {
            if(links.length>=linkBudget){truncated=true;break;}
            links.push({url:url.href,label:(current.innerText||current.textContent||"").trim().slice(0,240),read_status:"NOT_READ",image_status:"NOT_CAPTURED",error:null});
            elements.push(current);
          }
        }catch(_){}
      }
    }
    current=walker.nextNode();
  }
  // Only an outline is added; no text/background/focus/tabindex is changed.
  if(opt.mark===true) {
    let style=document.getElementById("gg-research-link-outline");
    if(!style){style=document.createElement("style");style.id="gg-research-link-outline";document.head.appendChild(style);}
    style.textContent="a[data-gg-research-link]{outline:1px dotted #b08d35;outline-offset:2px}";
    for(const element of elements)element.setAttribute("data-gg-research-link","");
  }
  return {schema:"gg.firefox.selected-links.v1",export_id:"",page:{url:location.href,title:document.title.slice(0,200),captured_at:new Date().toISOString()},
    coverage:{mode,region:mode==="REGION"?"Första CSS-träff: "+opt.selector:mode==="SELECTION"?root.tagName+"; markeringsgränser "+range.startOffset+"–"+range.endOffset:"Aktuellt visningsfönster",examined_nodes:examined,found_links:links.length,selected_links:links.length,node_budget:nodeBudget,link_budget:linkBudget,page_budget:1,
      scroll_window:[Math.max(0,Math.round(scrollX)),Math.max(0,Math.round(scrollY)),innerWidth,innerHeight,document.documentElement.scrollHeight],truncated,
      dynamic_list:dynamic,
      notes:["Endast aktuellt renderat sidområde. Ingen automatisk scroll, Visa mer, underlänk eller destination har lästs.","Listindikatorer gäller endast undersökta noder.",truncated?"Avkapad vid nod- eller länkbudget; återstående mängd är okänd.":"Inga budgetavbrott inom valt område; ej laddat sidmaterial är okänt."]},links};
}
if(typeof module!=="undefined")module.exports={ggCollectLinks};
