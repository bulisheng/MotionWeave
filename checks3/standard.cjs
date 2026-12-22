// Standard SDK through an independent, network-disabled MotionWeave server process.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
const sdk=process.env.MW_SDK||path.resolve(__dirname,'..','node_modules','@modelcontextprotocol','sdk','dist','cjs');
const {Client}=require(path.join(sdk,'client','index.js'));
const {StdioClientTransport}=require(path.join(sdk,'client','stdio.js'));
const [kind,command,...args]=process.argv.slice(2);
async function main(){
 const client=new Client({name:'mw-creative-proof',version:'3.0'},{capabilities:{}});
 await client.connect(new StdioClientTransport({command,args,stderr:'pipe'}));
 const seen=new Set();
 async function call(name,params={},fail=false){
  const out=await client.callTool({name,arguments:params},undefined,{timeout:100000});
  assert.equal(!!out.isError,fail,name+' '+out.content[0].text.slice(0,130));
  seen.add(name);
  if(fail)return out.content[0].text;
  if(name==='mw_preview'){assert.equal(out.content[1].type,'image');assert(out.content[1].data.length>550)}
  return out.structuredContent
 }
 try{
  const registry=await client.listTools();
  const tools=new Map(registry.tools.map(d=>[d.name,d]));
  const s=await call('mw_status');
  assert.equal(s.cloudEnabled,false);
  assert.equal(tools.size,registry.tools.length);
  assert(tools.get('mw_roles').annotations.readOnlyHint);
  assert(!tools.has('mw_sign')&&!tools.has('mw_approve'));
  if(kind==='game'||kind==='game-block'||kind==='game-open'){
   assert.equal(tools.size,41);
   for(const key of ['mw_board_art','mw_board_patch','mw_repurpose','mw_actor_pose','mw_variant','mw_kickoff'])assert(!tools.has(key));
   const guide=await call('mw_design_guide');assert.equal(guide.cards.length,6);
   const jobs=await call('mw_roles');assert.equal(Object.keys(jobs.jobs).length,5);
   await call('mw_art_sample',{preset:'focus'},true);
   await call('mw_create',{kind:'board'},true);
   const w=await call('mw_art_sample',{preset:'town'});
   const hero=await call('mw_art_sample',{preset:'post'});
   const session=await call('mw_level_create',{world:w.id,actor:hero.id,clip:'alive',lift:34,size:132});
   if(kind==='game'){
    const start=await call('mw_game_start',{title:'Sea',subject:'A lamp',role:'scene'});
    assert.equal(start.kind,'map');
    const measurements=await call('mw_level_check',{id:session.id,samples:5});
    assert(measurements.ok&&measurements.samples.length===5);
    const image=await call('mw_preview',{id:session.id,position:.5});
    const bundle=await call('mw_export',{id:session.id,format:'both'});
    assert(fs.existsSync(image.path)&&fs.statSync(bundle.path).size>120000);
    const task=await call('mw_task_plan',{id:hero.id,base:1,role:'animator',scope:'keys',prompt:'抬头看路'});
    assert(task.instructions.gameReadability.includes('预备'));
    console.log("MCP_GAME_OK",tools.size,measurements.steps,measurements.minVisible,bundle.bytes);
    return
   }
   const message=await call('mw_focus',{id:session.id,action:'seek',position:.65});
   for(let i=0;i<120;i++){
    const ack=await call('mw_receipt',{uid:message.uid});
    if(ack.status!=='queued'){
      assert.equal(ack.status,kind==='game-open'?'applied':'unsaved');
      if(kind==='game-open'){
         const next=await call('mw_focus',{id:session.id,action:'seek',position:.42});
         let applied=false;
         for(let attempt=0;attempt<70;attempt++){
           const state=await call('mw_receipt',{uid:next.uid});
           if(state.status!=='queued'){assert.equal(state.status,'applied');applied=true;break}
           await new Promise(ok=>setTimeout(ok,200))
         }
         assert(applied)
      }
      console.log('GAME_RECEIPT',ack.status);return
    }
    await new Promise(resolve=>setTimeout(resolve,220))
   }
   throw Error('No desktop receipt')
  }
  if(kind==='live'||kind==='block'){
   const p=await call('mw_art_sample',{preset:'focus'});
   const message=await call('mw_focus',{id:p.id,action:'role',role:'interface',view:'app'});
   for(let n=0;n<160;n++){
    const ack=await call('mw_receipt',{uid:message.uid});
    if(ack.status==='queued'){await new Promise(ok=>setTimeout(ok,160));continue}
    assert.equal(ack.status,kind==='block'?'unsaved':'applied');
    console.log('SDK_ROLE_RECEIPT',ack.status);return
   }
   throw Error('No role receipt')
  }
  const roles=await call('mw_roles');assert.equal(Object.keys(roles.jobs).length,7);
  const source=await call('mw_art_sample',{preset:'post'});
  const detail=await call('mw_inspect',{id:source.id});
  assert.equal(detail.artLayers.length,9);
  const repair={role:'character',scope:'repair',prompt:'只在小信封上压一枚黄铜印章 8K',layerId:'letter',id:source.id,base:1,provider:'codex'};
  const plan=await call('mw_task_plan',repair);
  assert.deepEqual(plan.removed,['8K']);assert.equal(plan.instructions.repair.marks.length,5);
  assert(!JSON.stringify(plan).includes('upperBill'));
  assert.match(await call('mw_role_task',repair,true),/未授权/);
  await call('mw_role_task',{...repair,role:'review'},true);
  const d=await call('mw_brief',{preset:'post',changes:{locks:['palette'],notes:{animator:'勿改变右爪'}}});
  const edit=await call('mw_brief_update',{id:d.id,base:1,changes:{active:'keeper'}});
  assert.equal(edit.revision,2);
  await call('mw_brief_update',{id:d.id,base:2,changes:{colors:['#111111','#222222','#444444','#559922']}},true);
  await call('mw_brief_update',{id:d.id,base:1,changes:{title:'stale'}},true);
  const muhe=await call('mw_art_sample',{preset:'muhe'});
  const anchor={id:muhe.id,clip:'alive',joint:'wrenchArm',relative:'lamp'};
  const drift=await call('mw_contact',anchor);
  assert.equal(drift.maxOffset,0);
  await call('mw_pin_contact',{...anchor,base:1},true);
  const pinned=await call('mw_pin_contact',{...anchor,base:1,x:-105});
  assert.notEqual(pinned.id,muhe.id);
  assert.equal(pinned.clips.length,2);
  assert(pinned.after.maxOffset<pinned.before.maxOffset);
  const first=await call('mw_art_sample',{preset:'letter'});
  const work=await call('mw_apply_brief',{id:first.id,base:1,direction:d.id});
  assert.equal(work.revision,2);
  const brief=await call('mw_kickoff',{title:'新一期手记',subject:'木匠修船',product:'web',actorName:'木禾'});
  assert((await call('mw_review',{id:brief.id})).rows.some(row=>row.code==='blank'));
  const placed=await call('mw_actor_pose',{id:brief.id,base:1,actor:source.id,clip:'alive',position:.43});
  assert.notEqual(placed.id,brief.id);
  const cast=await call('mw_actor_library',{project:'渡口邮局',member:'lead'});
  assert(cast.assets.some(v=>v.id===source.id));
  const no=await call('mw_return',{id:placed.id,base:1,note:'sdk-internal-note-735'});
  assert.equal(no.stage,'revise');
  const job=await call('mw_task_plan',{id:placed.id,base:2,prompt:'只改标题',role:'interface',scope:'headline'});
  assert.equal(job.instructions.revision,'sdk-internal-note-735');
  const variation=await call('mw_variant',{id:placed.id,composition:'cover'});
  assert.notEqual(variation.id,placed.id);
  assert.equal((await call('mw_review',{id:variation.id})).status,'changed');
  const contrast=await call('mw_ground_variant',{id:source.id,ground:'dark'});
  assert(contrast.contrast.before>contrast.contrast.after);
  const poll=await call('mw_blind_pair',{id:source.id,other:contrast.id,task:'哪幅在夜色中仍看得清？',ground:'dark'});
  assert(fs.existsSync(poll.path));assert(!fs.readFileSync(poll.path,'utf8').includes('sdk-internal-note-735'));
  const actorZip=await call('mw_clean_export',{id:source.id});
  fs.copyFileSync(actorZip.path,path.join(s.workspace,'inbox','check.zip'));
  const rebuilt=await call('mw_import',{file:'check.zip',asRig:true});
  assert.equal(rebuilt.kind,'character');assert.equal(rebuilt.bones,10);
  assert.equal((await call('mw_spine_clips',{file:'check.zip'})).version,'4.2.22');
  const mesh=await call('mw_import',{file:'check.zip',clip:'alive',samples:32});
  assert.equal(mesh.kind,'surface');
  const testimage=await call('mw_preview',{id:source.id,clip:'alive',position:.5});
  fs.copyFileSync(testimage.path,path.join(s.workspace,'inbox','palette.png'));
  const extracted=await call('mw_reference_palette',{file:'palette.png'});
  assert.equal(extracted.colors.length,4);assert.equal(extracted.digest.length,64);
  const packet=await call('mw_art_handoff',{id:placed.id});
  const delivery=await call('mw_clean_export',{id:placed.id});
  assert(fs.statSync(packet.path).size>3000&&fs.statSync(delivery.path).size>3000);
  const items=await call('mw_list');assert(items.projects.length>=7);
  assert.equal(items.projects.find(k=>k.id===source.id).revision,1);
  const sdkVersion=JSON.parse(fs.readFileSync(path.resolve(sdk,'../../package.json'),'utf8')).version;
  console.log('SDK3_OK',JSON.stringify({sdk:sdkVersion,count:tools.size,paths:seen.size,roles:Object.keys(roles.jobs).length,approval:'disabled',cloud:s.cloudEnabled}));
 }finally{await client.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
