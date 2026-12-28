'use strict';
// The backend's stdout is a private, length-prefixed stream. Never forward the
// child process, raw IPC channels or paths to a web page.
const fs = require('node:fs');
const {createHash} = require('node:crypto');

const GREETING=Buffer.from('PC_DESKTOP_2\n');
const MAX_REPLY=32*1024*1024;
const REPLY=0xffffffff;

// Incremental reads avoid repeatedly copying a multi-megabyte report. Both
// control replies and video share the same inherited, framed output stream.
function decoder(ready, show, reply) {
  let stage='hello', buffer=Buffer.alloc(GREETING.length), offset=0, current;
  function next(kind,size){
    stage=kind; buffer=Buffer.alloc(size);offset=0;
  }
  function complete(){
    if(stage==='hello'){
      if(!buffer.equals(GREETING))throw Error('Unexpected backend response');
      next('header',20);ready();return;
    }
    if(stage==='header'){
      const slot=buffer.readUInt32BE(),run=Number(buffer.readBigUInt64BE(4));
      const size=buffer.readUInt32BE(12),extra=buffer.readUInt32BE(16);
      if(slot===REPLY){
        if(!reply||run<1||run>0x7fffffff||!size||size>MAX_REPLY||extra)throw Error('Invalid control packet');
      }else if(slot>32||run<1||!Number.isSafeInteger(run)||size>2048*1024||extra>32768)
        throw Error('Invalid preview packet');
      current={slot,run,extra};
      next('body',size+extra);
      if(!buffer.length)complete();
      return;
    }
    const {slot,run,extra}=current,packet=buffer;
    next('header',20);
    if(slot===REPLY){
      const result=JSON.parse(packet.toString('utf8'));
      if(!Number.isInteger(result.status)||!result.data)throw Error('Invalid reply');
      reply(run,result);
      return;
    }
    const labels=extra?JSON.parse(packet.toString('utf8',0,extra)):[];
    if(!Array.isArray(labels)||labels.length>12)throw Error('Invalid labels');
    show({slot,run,labels,jpeg:Uint8Array.from(packet.subarray(extra))});
  }
  return chunk=>{
    let i=0;
    while(i<chunk.length){
      const n=chunk.copy(buffer,offset,i,i+Math.min(buffer.length-offset,chunk.length-i));
      i+=n;offset+=n;
      if(offset===buffer.length)complete();
    }
  };
}

const READ=/^\/(?:devices|state(?:\?[a-z0-9=&-]{1,1024})?)$/;
const WRITE=new Set(['/start','/stop','/start-selected','/profile-name','/quality','/alignment',
  '/report','/venue','/edit','/schedule','/link','/locations','/alerts','/problem-report','/quit']);
function channel(child,ready,show){
  let sequence=0;
  const calls=new Map();
  const decode=decoder(ready,show,(seq,result)=>{
    const call=calls.get(seq);
    if(call){calls.delete(seq);clearTimeout(call.timer);call.resolve(result);}
  });
  function send(mode,path,body=null,internal=false){
    if(!['booths','single'].includes(mode)||typeof path!=='string'||
       (body===null?!READ.test(path):(!(WRITE.has(path)||(internal&&path==='/prepare-update'))||
        typeof body!=='object'||Array.isArray(body))))return Promise.reject(Error('Invalid desktop request'));
    if(calls.size>=24||!child.stdin.writable||child.stdin.writableNeedDrain)
      return Promise.reject(Error('Counter is busy. Try again.'));
    const seq=sequence=sequence>=0x7fffffff?1:sequence+1;
    const line=JSON.stringify({seq,mode,path,body})+'\n';
    if(Buffer.byteLength(line)>16000)return Promise.reject(Error('Request too large'));
    return new Promise((resolve,reject)=>{
      const timer=setTimeout(()=>{
        calls.delete(seq);reject(Error('Local counter timed out. Check the camera connection.'));
      },path==='/devices'||path==='/start-selected'?30000:15000);
      calls.set(seq,{resolve,reject,timer});
      child.stdin.write(line,err=>{
        if(err){calls.delete(seq);clearTimeout(timer);reject(Error('The local counter closed.'));}
      });
    });
  }
  function close(){
    for(const call of calls.values()){
      clearTimeout(call.timer);
      call.reject(Error('The local counter closed.'));
    }
    calls.clear();
  }
  return {send,decode,close};
}

function gesture(data) {
  if(!Array.isArray(data))return false;
  const [slot,run,action,...args]=data;
  if(!Number.isInteger(slot)||slot<0||slot>32||!Number.isSafeInteger(run)||run<1)return false;
  if(action==='mouse')return args.length===4&&args.every(n=>Number.isFinite(n)&&n>=0&&n<=1);
  return action==='key'&&args.length===1&&[8,13,27,99,110,112,114,127].includes(args[0]);
}
function newer(name,current) {
  const match=/^PeopleCounter-((?:0|[1-9]\d{0,4})\.(?:0|[1-9]\d{0,4})\.(?:0|[1-9]\d{0,4}))-win-x64\.exe$/.exec(name);
  if(!match)throw Error('Choose a versioned People Counter Windows x64 installer.');
  const a=match[1].split('.').map(Number),b=current.split('.').map(Number);
  const index=a.findIndex((n,i)=>n!==b[i]);
  if(index<0||a[index]<b[index])throw Error('The installer must be newer than '+current+'.');
  return match[1];
}
async function verify(file,expected){
  if(typeof expected!=='string'||!/^[a-fA-F0-9]{64}$/.test(expected))throw Error('Enter the trusted 64-character SHA-256 checksum.');
  const hash=createHash('sha256');
  let header;
  for await(const part of fs.createReadStream(file)){
    if(!header)header=part.subarray(0,2).toString('hex');
    hash.update(part);
  }
  if(header!=='4d5a'||hash.digest('hex')!==expected.toLowerCase())throw Error('Installer check failed. No update was run.');
}
// One retry per explicit launch. Never relaunch on a deliberate stop,
// a failed cold start, an installation error or a busy database.
function recoverable({posted,closing,updating,code,retried}){
  return posted&&!closing&&!updating&&!retried&&![0,48,49].includes(code);
}
module.exports={decoder,channel,gesture,newer,verify,recoverable};
