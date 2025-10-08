const http = require('http');
const fs = require('fs');
const path = require('path');
const port = process.env.PORT || 8080;
// preferisci frontend/public se presente (pronto per il deployment su VPS)
let root = path.resolve(__dirname);
const pub = path.join(root, 'frontend', 'public');
if (fs.existsSync(pub)) root = pub;

const mime = {
  '.html': 'text/html',
  '.js': 'application/javascript',
  '.css': 'text/css',
  '.json': 'application/json',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.svg': 'image/svg+xml',
  '.ico': 'image/x-icon'
};

const server = http.createServer((req,res)=>{
  let reqPath = decodeURIComponent(req.url.split('?')[0]);
  if(reqPath === '/') reqPath = '/index.html';
  const filePath = path.join(root, reqPath);
  if(!filePath.startsWith(root)) return res.writeHead(403).end('Forbidden');
  fs.stat(filePath, (err,stats)=>{
    if(err) return res.writeHead(404).end('Not found');
    if(stats.isDirectory()) return res.writeHead(302,{Location:reqPath + '/index.html'}).end();
    const ext = path.extname(filePath).toLowerCase();
    const type = mime[ext] || 'application/octet-stream';
    res.writeHead(200, {'Content-Type': type});
    fs.createReadStream(filePath).pipe(res);
  });
});

server.listen(port, ()=>console.log(`Server statico: http://localhost:${port}/`));
