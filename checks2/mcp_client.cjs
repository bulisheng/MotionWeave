// A real MCP SDK client that connects to an independent stdio process.
const path=require('node:path'),fs=require('node:fs'),assert=require('node:assert/strict');
const sdk=process.env.MW_SDK||path.resolve(__dirname,'..','node_modules','@modelcontextprotocol','sdk','dist','cjs');
const {Client}=require(path.join(sdk,'client','index.js'));
const {StdioClientTransport}=require(path.join(sdk,'client','stdio.js'));
const [command,...args]=process.argv.slice(2);
async function main(){
 const client=new Client({name:'mw-product-check',version:'1.0'},{capabilities:{}});
 const transport=new StdioClientTransport({command,args,stderr:'pipe'});
 await client.connect(transport);
 try{
  const info=await client.listTools();console.log('MCP_TOOLS',info.tools.length);
  assert(info.tools.length>=20);
  async function call(name,params={},fail=false){
   const out=await client.callTool({name,arguments:params});
   assert.equal(!!out.isError,fail,name+' '+out.content[0].text.slice(0,140));
   if(name==='mw_preview'&&!fail){assert.equal(out.content[1].type,'image');assert(out.content[1].data.length>500)}
   return out.structuredContent
  }
  const status=await call('mw_status');assert.equal(status.cloudEnabled,false);
  const sample=await call('mw_create',{kind:'map',preset:'night'});
  const id=sample.id,patch={id,base:1,operations:[{op:'paint',kind:'water',i:2,j:10}]};
  const altered=await call('mw_map_patch',patch);assert.equal(altered.revision,2);
  assert.equal((await call('mw_map_check',{id})).ok,false);
  await call('mw_map_patch',patch,true);
  await call('mw_map_patch',{id,base:2,operations:[{op:'paint',i:-1,j:0,kind:'grass'}]},true);
  const restored=await call('mw_restore',{id,base:2,revision:1});assert.equal(restored.revision,3);
  assert((await call('mw_map_check',{id})).ok);
  const derived=await call('mw_repurpose',{id,palette:'plum'});
  const b=await call('mw_board_patch',{id:derived.id,base:1,changes:{brand:'云隐',title1:'夜游古镇'}});
  const pic=await call('mw_preview',{id:b.id,view:'app'});assert(fs.existsSync(pic.path));
  const zip=await call('mw_export',{id,format:'both'});assert(fs.statSync(zip.path).size>50000);
  const actor=await call('mw_create',{kind:'character',preset:'milo'});
  const clip=await call('mw_animate',{id:actor.id,base:1,name:'greet',mode:'preset',move:'wave',times:2});
  await call('mw_key',{id:actor.id,base:2,clip:'greet',bone:'head',t:.5,r:12});
  assert((await call('mw_inspect',{id:actor.id})).clips.includes('greet'));
  await call('mw_import',{file:'../secret'},true);
  await call('mw_generate',{kind:'board',provider:'codex',prompt:'test'},true);
  await call('mw_create',{kind:'map',bad:true},true);
  const open=await call('mw_focus',{id:b.id,action:'layout',view:'app'});
  const receipt=await call('mw_receipt',{uid:open.uid});assert(['queued','applied'].includes(receipt.status));
  console.log('MCP_PASS',JSON.stringify({projects:(await call('mw_list')).projects.length,preview:pic.bytes,archive:zip.bytes,clip:clip.revision}));
 }finally{await client.close()}
}
main().catch(e=>{console.error(e);process.exitCode=1});
