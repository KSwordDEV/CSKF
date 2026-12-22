const http = require('http');
const fs = require('fs');

const logPath = process.env.LOG || 'node_requests.jsonl';
const log = fs.createWriteStream(logPath, { flags: 'a' });
log.write(JSON.stringify({ event: 'env', node: process.version, llhttp: process.versions.llhttp, platform: process.platform }) + '\n');

const server = http.createServer((req, res) => {
  const chunks = [];
  req.on('data', (chunk) => chunks.push(chunk));
  req.on('end', () => {
    const body = Buffer.concat(chunks);
    log.write(JSON.stringify({
      event: 'request',
      method: req.method,
      url: req.url,
      httpVersion: req.httpVersion,
      headers: req.headers,
      bodyLen: body.length,
      bodyHex: body.toString('hex'),
    }) + '\n');
    res.writeHead(200, { 'Content-Type': 'text/plain' });
    res.end('OK ' + req.method + ' ' + req.url + '\n');
  });
});

server.on('clientError', (err, socket) => {
  log.write(JSON.stringify({ event: 'clientError', code: err.code, message: err.message }) + '\n');
  if (socket.writable) {
    socket.end('HTTP/1.1 400 Bad Request\r\nConnection: close\r\nContent-Length: 0\r\n\r\n');
  }
});

server.listen(18080, '127.0.0.1', () => {
  console.log('listening on 127.0.0.1:18080');
});
