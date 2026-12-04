// Local test runner for the multiplayer relay: node dev/mp-dev.mjs [port]
import server from '../api/mp.js';
const port = Number(process.argv[2] || 8790);
server.listen(port, '127.0.0.1', () => console.log(`multiplayer relay on ws://127.0.0.1:${port}/api/mp`));
