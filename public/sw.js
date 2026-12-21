// BNT Pelota: actualizar la portada desde la red y conservar respaldo sin conexión.
const CACHE="bnt-pelota-shell-2026-12-20-v2";
self.addEventListener("install",event=>event.waitUntil(self.skipWaiting()));
self.addEventListener("activate",event=>event.waitUntil((async()=>{
 const keys=await caches.keys();
 await Promise.all(keys.filter(k=>k.startsWith("bnt-pelota-")&&k!==CACHE).map(k=>caches.delete(k)));
 await self.clients.claim();
})()));
self.addEventListener("fetch",event=>{
 const req=event.request,url=new URL(req.url);
 if(req.method!=="GET"||url.origin!==self.location.origin||url.pathname.startsWith("/api/"))return;
 if(req.mode==="navigate"&&url.pathname==="/"){
  event.respondWith((async()=>{
   try{
    const response=await fetch(req,{cache:"no-store"});
    if(response.ok){try{const cache=await caches.open(CACHE);await cache.put("/",response.clone());}catch(e){}}
    return response;
   }catch(e){return await caches.match("/")||Response.error();}
  })());
 }
});
