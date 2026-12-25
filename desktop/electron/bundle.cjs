'use strict';
const fs=require('node:fs');
const path=require('node:path');
const {createHash}=require('node:crypto');

const scheme='people-counter';
const home=scheme+'://desktop/';
const pages=[home,home+'?mode=booths'];
const files=new Map([
  [home,['web/index.html','text/html']],
  [pages[1],['web/index.html','text/html']],
  [home+'panel.css',['web/panel.css','text/css']],
  [home+'studio.js',['web/studio.js','text/javascript']],
  [home+'panel.js',['web/panel.js','text/javascript']]
]);

// Check the actual installed engine and dashboard, not just the shell version.
// Serve only these pinned, preloaded static bytes in the app's memory session.
function loadBundle(root,version){
  const config=JSON.parse(fs.readFileSync(path.join(root,'resources','app','package.json'),'utf8'));
  const assets=new Map();
  if(config.version!==version||config.desktopProtocol!==2)throw Error('Mismatched shell version');
  for(const name of ['entry.py','github_updates.py','app.py','dashboard.py','monitor.py','workers.py','devices.py','windows_devices.py','fleet.py',
                     'alignment.py','auto_align.py','walk_align.py','booth.py','projection.py','visits.py','spatial.py','housekeeping.py','venue.py','health.py','staff_review.py','show_staff.py','daily.py','event_report.py','event_archive.py','station_lab.py','web/studio.js','web/index.html','web/panel.css','web/panel.js']){
    const bytes=fs.readFileSync(path.join(root,'app',name));
    if(createHash('sha256').update(bytes).digest('hex')!==config.payload[name])throw Error('Mixed package files');
    if(name.startsWith('web/'))assets.set(name,bytes);
  }
  return request=>{
    const found=files.get(request.url);
    if(!found||request.method!=='GET')return new Response(null,{status:404});
    const [name,type]=found;
    return new Response(assets.get(name),{headers:{
      'Content-Type':type+'; charset=utf-8','Cache-Control':'no-store',
      'X-Content-Type-Options':'nosniff','Referrer-Policy':'no-referrer',
      'Content-Security-Policy':"default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self' blob:; connect-src 'none'; frame-ancestors 'none'; base-uri 'none'; form-action 'none'"
    }});
  };
}
module.exports={scheme,home,pages,loadBundle,allowed:url=>files.has(url)};
