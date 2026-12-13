"use strict";
let packet=null,lastChoice="",lastExport="",busy=false;
const $=id=>document.getElementById(id);
function notice(text){$("notice").textContent=text;}
$("collect").addEventListener("click",async()=>{
  if(busy)return;busy=true;$("collect").disabled=true;lastChoice="";lastExport="";
  $("export").disabled=true;packet=null;$("links").replaceChildren();
  try{
    const [tab]=await browser.tabs.query({active:true,currentWindow:true});
    const rows=await browser.scripting.executeScript({target:{tabId:tab.id},func:ggCollectLinks,args:[{mode:$("mode").value,selector:$("region").value,mark:$("mark").checked}]});
    if(rows.length!==1 || !rows[0].result)throw new Error("Ett enda valt sidområde krävs.");
    packet=rows[0].result;packet.export_id=crypto.randomUUID();
    for(const [index,row] of packet.links.entries()){
      const label=document.createElement("label"),check=document.createElement("input"),text=document.createElement("span");
      check.type="checkbox";check.checked=true;check.dataset.index=String(index);text.textContent=(row.label||row.url)+" — "+row.url;
      label.append(check,text);$("links").append(label);
    }
    notice(packet.links.length+" länkreferenser · "+packet.coverage.region+" · "+packet.coverage.examined_nodes+" noder · "+(packet.coverage.truncated?"AVKAPAD":"begränsat sidutdrag")+". Destinationer och bilder är olästa.");
    $("export").disabled=packet.links.length===0;
  }catch(error){notice(error.message||"Sidområdet kunde inte läsas.");}
  finally{busy=false;$("collect").disabled=false;}
});
$("export").addEventListener("click",async()=>{
  if(!packet||busy)return;busy=true;$("collect").disabled=true;$("export").disabled=true;
  try{
    const chosen=[...document.querySelectorAll("#links input:checked")].map(x=>packet.links[Number(x.dataset.index)]);
    if(!chosen.length)throw new Error("Välj minst en länk.");
    const choice=JSON.stringify(chosen);
    if(choice!==lastChoice){lastChoice=choice;lastExport=crypto.randomUUID();}
    const outgoing={...packet,export_id:lastExport,coverage:{...packet.coverage,selected_links:chosen.length},links:chosen};
    if(new TextEncoder().encode(JSON.stringify(outgoing)).length>256*1024)throw new Error("Urvalet är för stort. Välj färre länkar.");
    const result=await browser.runtime.sendNativeMessage("se.goldgoblins.research_export",outgoing);
    if(!["IMPORTED","ALREADY_IMPORTED"].includes(result.status))throw new Error(result.status==="INCOMPLETE"?"Länkkön finns men källjournalen kunde inte sparas. Kontrollera GG innan nytt försök.":"GG avvisade eller kunde inte spara materialet.");
    notice(result.status==="ALREADY_IMPORTED"?"Materialet är redan sparat. Befintligt köläge har inte ändrats.":"Sparat i GG RESEARCH:s källjournal. "+(result.queue_state==="PAUSED"?"Länkkön är pausad":"Befintlig köstatus: "+result.queue_state)+"; exporten startade ingen hämtning.");
  }catch(error){notice(error.message||"GG-värden saknas. Kör gg-firefox setup och installera värdmanifestet.");$("export").disabled=false;}
  finally{busy=false;$("collect").disabled=false;}
});
