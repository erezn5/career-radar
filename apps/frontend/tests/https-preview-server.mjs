import { readFileSync } from "node:fs";
import { createServer } from "node:https";
import next from "next";

const hostname = "127.0.0.1";
const port = 3112;
const app = next({ dev: false, hostname, port });
await app.prepare();
const handle = app.getRequestHandler();
createServer(
  {
    key: readFileSync(process.env.CAREERRADAR_TEST_TLS_KEY),
    cert: readFileSync(process.env.CAREERRADAR_TEST_TLS_CERT),
  },
  (request, response) => {
    // Hosted TLS terminates with this protocol passed to Next.js.
    request.headers["x-forwarded-proto"] = "https";
    void handle(request, response);
  },
).listen(port, hostname);
